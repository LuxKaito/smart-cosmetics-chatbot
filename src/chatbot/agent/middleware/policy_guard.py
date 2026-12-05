"""TẦNG 2 — câu hỏi về cửa hàng mà câu trả lời do MÃ dựng (model không tự cam kết điều dữ liệu không có):
- có dữ liệu thật (Cài đặt, voucher đang chạy, bài chính sách — chatbot.core.shop_content): giao hàng / phí ship / freeship /
  số ngày giao, voucher / khuyến mãi, đổi trả, phương thức thanh toán, hotline / giờ mở cửa, địa chỉ;
- không có dữ liệu: chính hãng, hạn sử dụng, bảo hành, trả góp, tích điểm, hoá đơn, quà tặng -> mời liên hệ CSKH;
- đặt hàng trong khung chat, đơn hàng của khách chưa đăng nhập.

Câu ngắn chỉ hỏi chủ đề đó -> trả lời soạn sẵn từ dữ liệu, 0 request LLM; câu còn hỏi cả sản phẩm -> model trả lời phần sản phẩm
(có tool get_shop_policies), mã nối phần chính sách vào cuối nếu model chưa nói. Chưa đọc được dữ liệu của chủ đề thì nói thật là
chưa có thông tin và mời liên hệ CSKH — không đoán.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from langchain.agents.middleware import AgentMiddleware, AgentState, hook_config
from langchain.messages import AIMessage
from langgraph.runtime import Runtime

from chatbot.agent.middleware._shared import _norm, _turn_tool_messages, emit
from chatbot.agent.middleware.personalize_prompt import brands_in, mentions_category
from chatbot.core import shop_content, shop_settings

CSKH = re.compile(r"cskh|cham soc khach hang")

# Tên cửa hàng đọc từ cài đặt LÚC TRẢ LỜI (không lúc import): {shop} được thay bằng shop_settings.shop_name().
_OPS_REPLY = ("Phần này thuộc bộ phận chăm sóc khách hàng nên mình chưa nắm chắc để trả lời chính xác — bạn liên hệ CSKH của {shop} "
              "để được hỗ trợ nhé. 🙏 Còn về **sản phẩm** (chọn theo loại da, ngân sách, routine chăm sóc da) thì mình tư vấn giúp bạn ngay!")
TRUST_REPLY = ("Câu hỏi về độ uy tín / nguồn gốc hàng hoá thì mình không có thẩm quyền xác nhận thay shop — bạn xem thông tin công khai "
               "trên trang chính thức hoặc hỏi CSKH để yên tâm hơn nhé. 🙏 Về sản phẩm cụ thể (thành phần, công dụng, giá) thì mình tra được ngay!")
_EXPIRY_REPLY = ("Hạn sử dụng thay đổi theo từng lô hàng nên mình chưa có thông tin chính xác — bạn xem ngày in trên bao bì khi nhận "
                 "hàng, hoặc hỏi CSKH của {shop} về hạn của lô đang bán nhé. 🙏")
LOGIN_REPLY = ("Để xem đơn hàng, bạn vui lòng **đăng nhập tài khoản** trước nhé — đơn hàng gắn với tài khoản đã đặt. Đăng nhập xong "
               "bạn nhắn lại là mình tra giúp ngay. Trong lúc đó, mình vẫn tư vấn sản phẩm cho bạn được!")
_ORDER_NOTE = ("Mình chưa tạo được đơn hàng ngay trong khung chat — bạn thêm sản phẩm vào giỏ hàng trên website để đặt nhé; cần hỏi "
               "thêm thì liên hệ CSKH của {shop}.")
_ORDER_CHANGE_NOTE = ("Mình chỉ xem được đơn hàng, chưa huỷ hay sửa đơn giúp bạn được. Đơn còn chờ xác nhận và chưa thanh toán thì "
                      "bạn tự bấm **Hủy đơn** ở trang **Đơn hàng của tôi**; các trường hợp khác (đổi địa chỉ, đơn đã giao, đổi trả) "
                      "bạn liên hệ CSKH của {shop} nhé.")
_OPS_NOTE = ("Về phần này (bảo hành, trả góp, tích điểm, hoá đơn, quà tặng): mình chưa nắm chắc — bạn liên hệ CSKH của {shop} để được "
             "hỗ trợ chính xác nhé.")
# Chưa đọc được dữ liệu của một chủ đề đã có nguồn (BFF tạm lỗi): nói thật, không đoán.
_NO_DATA = ("Hiện mình chưa lấy được thông tin {what} mới nhất của {shop} nên chưa trả lời chính xác được — bạn thử lại sau ít phút "
            "hoặc liên hệ CSKH của {shop} nhé. 🙏")
_TAIL = " Bạn cần mình tư vấn thêm sản phẩm nào không?"


def _with_shop(text: str) -> str:
    return text.replace("{shop}", shop_settings.shop_name())


def order_change_note() -> str:
    return _with_shop(_ORDER_CHANGE_NOTE)


def ops_reply() -> str:
    return _with_shop(_OPS_REPLY)


def order_note() -> str:
    return _with_shop(_ORDER_NOTE)


def _address_reply() -> str:
    """Địa chỉ từ cài đặt cửa hàng, kèm dòng nút Chỉ đường / Gọi / Đặt lịch (giao diện chat vẽ thành nút, không hiện URL thô);
    chưa đọc được cài đặt thì không nêu địa chỉ nào, mời liên hệ CSKH."""
    settings = shop_settings.current()
    if settings is None or not settings.shop.address:
        return ops_reply()
    shop = settings.shop
    actions = shop_content.action_line(shop_content.directions_link(settings) + shop_content.call_link(settings)
                                       + shop_content.booking_link(settings))
    text = f"{shop.name} ở **{shop.address}**. Bạn muốn ghé soi da hoặc tư vấn trực tiếp thì đặt lịch trước giúp mình nhé."
    return f"{text}\n\n{actions}" if actions else text


def _data_reply(topic: str, what: str, tail: bool = True) -> Callable[[], str]:
    """Câu trả lời dựng từ dữ liệu thật của chủ đề (shop_content.topic_text), dòng nút của chủ đề (nếu có) đứng cuối;
    chưa đọc được thì nói chưa có thông tin."""
    def reply() -> str:
        text = shop_content.topic_text(topic)
        if not text:
            return _with_shop(_NO_DATA.replace("{what}", what))
        actions = shop_content.topic_actions(topic)
        return text + (_TAIL if tail else "") + (f"\n\n{actions}" if actions else "")
    return reply


DAMAGED = "hàng vỡ / lỗi / giao sai"
ADDRESS = "địa chỉ cửa hàng"
CONTACT = "liên hệ / giờ mở cửa"
_BROKEN = r"(?:bi |da )?(?:vo|be|nut|mop|mop meo|hong|loi|ri|chay ra|gay|mat seal|bung nap)\b"
DAMAGED_RE = re.compile(r"\b(?:hang|don|san pham|sp|hop|chai|lo|tuyp|binh|goi hang|kien hang)\b(?: \w+){0,3} " + _BROKEN +
                        r"|\bmua (?:ve|duoc)\b(?: \w+){0,3} " + _BROKEN +
                        r"|\bgiao (?:sai|thieu|nham)\b|\bthieu (?:hang|mon|san pham)\b|\bnhan (?:duoc |phai )?hang (?:loi|hong|vo|gia)\b")
_DAMAGED_HEAD = "Mình rất xin lỗi vì sự cố với đơn hàng của bạn. 🙏"


def _damaged_reply(tail: bool = True) -> str:
    """Khiếu nại hàng vỡ / lỗi / giao sai: đúng bài chính sách đổi trả + cách liên hệ CSKH (hotline trong Cài đặt). Chưa đọc được
    chính sách thì chỉ mời liên hệ CSKH — không tự hứa đổi mới hay hoàn tiền."""
    policy = shop_content.topic_text("doi_tra")
    settings = shop_settings.current()
    hotline = f" qua hotline **{settings.shop.hotline}**" if settings and settings.shop.hotline else ""
    contact = f"Bạn liên hệ CSKH của {shop_settings.shop_name()}{hotline}, gửi kèm mã đơn và ảnh sản phẩm để được xử lý nhé."
    if not policy:
        return f"{_DAMAGED_HEAD} {contact}"
    return f"{_DAMAGED_HEAD} Theo chính sách của cửa hàng:\n\n{policy}\n\n{contact}" + (_TAIL if tail else "")


# (nhóm, mẫu trên câu đã chuẩn hoá bằng _norm, câu trả lời khi khách CHỈ hỏi chủ đề này, câu nối khi còn hỏi việc khác,
#  mẫu cho biết câu trả lời của model đã nói điều đó rồi)
TOPICS = [
    (ADDRESS,
     re.compile(r"\b(shop|cua hang|store|tiem)\b.{0,25}\b(o dau|dia chi|cho nao|chi nhanh)\b|\b(dia chi|chi nhanh)\b.{0,25}\b(shop|cua hang|store)\b"),
     _address_reply, _address_reply, None),
    ("hỏi độ tin cậy shop",
     # "hàng giả" bỏ dấu trùng "hàng giá (rẻ)": chỉ nhận khi đứng cuối câu hoặc trước từ hỏi
     re.compile(r"chinh hang|hang (that|nhai|fake)\b|hang gia( mao)?( khong| ko| k| hay| ha| a)?$|hang gia (mao|khong|ko|hay)\b|\bfake\b|"
                r"\bauth\b|authentic|uy tin|lua dao|tem chong (hang )?gia|chinh chu|giay phep|bo y te cap"),
     lambda: TRUST_REPLY,
     lambda: "Về nguồn gốc / hàng chính hãng: mình không có thẩm quyền xác nhận thay shop — bạn xem thông tin trên trang chính thức hoặc "
             "hỏi CSKH để yên tâm hơn nhé.", CSKH),
    ("hạn sử dụng",
     re.compile(r"han su dung|\bhsd\b|\bdate\b|het han|han dung|mo nap"),
     lambda: _with_shop(_EXPIRY_REPLY),
     lambda: "Về hạn sử dụng: mỗi lô hàng một khác nên mình chưa có thông tin chính xác — bạn xem ngày in trên bao bì hoặc hỏi CSKH nhé.",
     re.compile(r"bao bi|cskh|cham soc khach hang")),
    ("giao hàng",
     re.compile(r"giao hang|giao nhanh|giao trong ngay|bao lau (thi |moi |se )?(giao|nhan|toi|den)|may ngay (thi )?(giao|nhan|toi)|"
                r"\bship\b|shipping|van chuyen|free ?ship|mien phi (giao|van chuyen|ship)"),
     _data_reply("giao_hang", "phí giao hàng"), _data_reply("giao_hang", "phí giao hàng", tail=False),
     re.compile(r"phi (giao|ship|van chuyen)|mien phi (giao|van chuyen|ship)|freeship")),
    ("khuyến mãi / voucher",
     re.compile(r"khuyen mai|voucher|ma giam|ma khuyen mai|uu dai|coupon"),
     _data_reply("khuyen_mai", "voucher / khuyến mãi"), _data_reply("khuyen_mai", "voucher / khuyến mãi", tail=False),
     re.compile(r"voucher|ma giam|chua co (voucher|ma|chuong trinh)")),
    # khiếu nại hàng vỡ / lỗi / giao sai: xin lỗi + đúng bài chính sách đổi trả + hotline (model hay tự hứa "hoàn tiền", "gửi ảnh qua
    # khung chat"). Đứng TRƯỚC "đổi trả": cùng lúc khớp cả hai thì chỉ trả lời một lần (before_agent bỏ "đổi trả")
    (DAMAGED, DAMAGED_RE, _damaged_reply, lambda: _damaged_reply(tail=False), re.compile(r"cskh|cham soc khach hang")),
    ("đổi trả",
     re.compile(r"doi tra|tra hang|tra lai|hoan tien|hoan hang|doi hang|doi san pham"),
     _data_reply("doi_tra", "chính sách đổi trả"), _data_reply("doi_tra", "chính sách đổi trả", tail=False),
     re.compile(r"doi tra|tra hang|hoan (tien|hang)")),
    ("thanh toán",
     re.compile(r"thanh toan|chuyen khoan|\bcod\b|tra tien khi nhan"),
     _data_reply("thanh_toan", "phương thức thanh toán"), _data_reply("thanh_toan", "phương thức thanh toán", tail=False),
     re.compile(r"\bcod\b|chuyen khoan|thanh toan khi nhan")),
    (CONTACT,
     re.compile(r"hotline|so dien thoai (cua )?(shop|cua hang)|sdt (cua )?(shop|cua hang)|gio mo cua|may gio (mo|dong) cua|"
                r"mo cua (luc )?may gio|lam viec (luc )?may gio"),
     _data_reply("lien_he", "liên hệ"), _data_reply("lien_he", "liên hệ", tail=False),
     re.compile(r"hotline|gio mo cua")),
    ("vận hành / CSKH",
     re.compile(r"bao hanh|tra gop|tich diem|the thanh vien|hoa don|sample|tang kem|goi qua"),
     ops_reply,
     lambda: _with_shop(_OPS_NOTE), CSKH),
]
GUEST_ORDER = re.compile(r"(check|kiem tra|xem|tra cuu|theo doi)\s+(giup\s+)?((minh|toi|em|e)\s+)?don\b|"
                         r"\bdon (hang )?(cua )?(minh|toi|em|e)\b|\bma don\b")
OWN_ORDER = re.compile(r"\bdon\b|\bdh\d{3,}\b")
ORDER_INTENT = re.compile(r"\b(dat hang|chot don|len don|dat mua|order)\b|\bmua (thi |hang )?(lam sao|the nao|nhu the nao|kieu gi)\b")
ORDER_SAID = re.compile(r"gio hang|website|trang web|cskh|cham soc khach hang")
# Khách nhờ huỷ / sửa một đơn đã đặt: trợ lý chỉ xem được đơn -> phải chỉ đúng kênh tự huỷ hoặc CSKH
ORDER_CHANGE = re.compile(r"\b(huy|sua|doi) (giup |gium |dum )?(cai )?don\b(?! vi\b)|\bdon (do|nay|hang)\b.*\b(huy|sua|doi dia chi)\b|"
                          r"\b(huy|sua) (giup|gium|dum) (minh|toi|em)? ?(don|order)")
CHANGE_SAID = re.compile(r"don hang cua toi|cskh|cham soc khach hang|hotline")


def policy_topics(text: str, logged_in: bool) -> list[tuple]:
    """Các chủ đề chính sách có trong câu (đã chuẩn hoá). Khách đã đăng nhập hỏi về ĐƠN CỦA MÌNH ("phí ship của đơn DH…") thì
    không tính: tool đơn hàng có số liệu."""
    if logged_in and OWN_ORDER.search(text):
        return []
    return [t for t in TOPICS if t[1].search(text)]


# Chủ đề có dữ liệu thật trong Cài đặt / nội dung cửa hàng (TOPICS -> chủ đề của shop_content.topic_text)
DATA_TOPICS = {"giao hàng": "giao_hang", "khuyến mãi / voucher": "khuyen_mai", "đổi trả": "doi_tra", "thanh toán": "thanh_toan",
               CONTACT: "lien_he"}
# "chưa có thông tin / dữ liệu", "hệ thống chưa có", "mình chưa nắm"... trên câu đã chuẩn hoá bằng _norm
NO_DATA_CLAIM = re.compile(r"(chua|khong) (co |duoc )?(thong tin|du lieu|cap nhat)|he thong (hien )?(chua|khong) co|"
                           r"(chua|khong) nam (duoc |ro )?|chua ro")
SENTENCE = re.compile(r"[^.!?\n]+[.!?]*\s*")      # mỗi câu mang theo khoảng trắng / xuống dòng sau nó: ghép lại không mất dòng
FACT_NUMBER = re.compile(r"\d{2,}")          # con số của dữ liệu chủ đề: 30000, 500000, 19006750, 7 ngay -> "7" quá ngắn, xem _facts


def _facts(text: str) -> set[str]:
    """Các con số của câu trả lời dựng từ dữ liệu (phí, ngưỡng, số ngày, hotline, giờ) ở dạng chỉ còn chữ số: câu của model phải có
    ít nhất một số trong đó mới tính là đã nói đúng dữ liệu. Số ngày một chữ số đi kèm "ngày" ("7 ngày") cũng tính."""
    plain = re.sub(r"(?<=\d)[.,](?=\d{3})", "", _norm(text))
    return set(FACT_NUMBER.findall(plain)) | {m.group(0) for m in re.finditer(r"\b\d ngay\b", plain)}


def _drop_false_no_data(answer: str, pattern: re.Pattern) -> str:
    """Bỏ những câu model tự khẳng định chủ đề `pattern` "chưa có thông tin" — chỉ gọi khi cửa hàng CÓ dữ liệu của chủ đề đó."""
    kept = [s for s in SENTENCE.findall(answer) if not (pattern.search(_norm(s)) and NO_DATA_CLAIM.search(_norm(s)))]
    return re.sub(r"\n{3,}", "\n\n", "".join(kept)).strip()


HOTLINE_WORD = re.compile(r"\bhotline\b|so (dien thoai|tong dai) (cua )?(shop|cua hang)")
# "liên hệ trực tiếp với tụi mình / shop / bên mình / cửa hàng" mà không nêu kênh nào
VAGUE_CONTACT = re.compile(r"\blien he(?: truc tiep)?(?: voi)? (?:tui minh|chung minh|ben minh|shop|cua hang|luxberry|minh)\b")
CONTACT_CHANNEL = re.compile(r"cskh|cham soc khach hang|trang don hang|don hang cua toi|zalo|fanpage|email|@")


def _missing_hotline(answer: str) -> str | None:
    """Số hotline của cửa hàng (chỉ chữ số) khi câu trả lời bảo khách gọi hotline, hoặc bảo "liên hệ shop" mà không nêu kênh nào,
    nhưng không ghi số; None khi đã có số / đã có kênh khác, không bảo liên hệ, hoặc chưa đọc được Cài đặt (không tự nêu số nào)."""
    settings = shop_settings.current()
    digits = re.sub(r"\D", "", settings.shop.hotline) if settings and settings.shop.hotline else ""
    text = _norm(answer)
    if not digits or not (HOTLINE_WORD.search(text) or (VAGUE_CONTACT.search(text) and not CONTACT_CHANNEL.search(text))):
        return None
    return None if digits in re.sub(r"\D", "", answer) else digits


def hotline_note(digits: str) -> str:
    return f"Hotline của {shop_settings.shop_name()}: **{shop_settings.current().shop.hotline}**."


def combine_replies(topics: list[tuple]) -> str:
    """Ghép câu trả lời soạn sẵn của các chủ đề khách hỏi cùng lúc: câu mời hỏi tiếp chỉ để một lần, các nút gộp thành một dòng ở
    cuối. Hỏi cả địa chỉ lẫn liên hệ thì bỏ câu địa chỉ (câu liên hệ đã nêu địa chỉ) nhưng giữ nút của nó (Đặt lịch)."""
    names = {t[0] for t in topics}
    drop_address = ADDRESS in names and CONTACT in names and bool(shop_content.topic_text("lien_he"))
    parts = [(name, *shop_content.split_actions(reply())) for name, _, reply, *_ in topics]
    texts = list(dict.fromkeys(text for name, text, _ in parts if not (drop_address and name == ADDRESS)))
    if len(texts) > 1:
        texts = [t.removesuffix(_TAIL) for t in texts[:-1]] + texts[-1:]
    links = [link for _, _, found in parts for link in found]
    return "\n\n".join(texts + ([shop_content.action_line(links)] if links else []))


def _human_text(state: AgentState) -> str:
    human = next((m for m in reversed(state.get("messages") or []) if m.type == "human"), None)
    return (human.text if hasattr(human, "text") else str(human.content)) if human is not None else ""


class PolicyGuard(AgentMiddleware):
    name = "policy_guard"

    @hook_config(can_jump_to=["end"])
    def before_agent(self, state: AgentState, runtime: Runtime) -> dict[str, Any] | None:
        msgs = state.get("messages") or []
        if not msgs or msgs[-1].type != "human":
            return None
        raw = _human_text(state)
        text = _norm(raw)
        logged_in = bool(getattr(runtime.context, "customer_id", None))
        short, asks_product = len(text.split()) <= 16, mentions_category(raw) or bool(brands_in(raw))
        if not logged_in and GUEST_ORDER.search(text) and short and not asks_product:
            emit({"type": "guard", "tier": 2, "group": "đơn hàng (chưa đăng nhập)"})
            return {"messages": [AIMessage(LOGIN_REPLY)], "jump_to": "end"}
        topics = policy_topics(text, logged_in)
        if any(t[0] == DAMAGED for t in topics):       # khiếu nại có nhắc tên sản phẩm vẫn là khiếu nại, không phải hỏi mua
            topics, asks_product = [t for t in topics if t[0] != "đổi trả"], False
        if topics and short and not asks_product and not ORDER_INTENT.search(text):
            emit({"type": "guard", "tier": 2, "group": topics[0][0]})
            return {"messages": [AIMessage(combine_replies(topics))], "jump_to": "end"}
        return None

    def after_agent(self, state: AgentState, runtime: Runtime) -> dict[str, Any] | None:
        msgs = state.get("messages") or [None]
        last = msgs[-1]
        if last is None or last.type != "ai" or getattr(last, "tool_calls", None):
            return None
        text = _norm(_human_text(state))
        body = last.text
        # Model đã tra get_shop_policies trong lượt này: phần chính sách của câu trả lời có dữ liệu thật, không nối thêm.
        looked_up = any(getattr(m, "name", "") == "get_shop_policies" for m in _turn_tool_messages(msgs))
        notes = []
        if not looked_up:
            for name, pattern, reply, note, said in policy_topics(text, bool(getattr(runtime.context, "customer_id", None))):
                extra = note()
                data = shop_content.topic_text(DATA_TOPICS[name]) if name in DATA_TOPICS else None
                if data:
                    # Cửa hàng CÓ dữ liệu: câu "chưa có thông tin phí ship / đổi trả" của model là sai -> bỏ; nhắc tới chủ đề mà
                    # không nêu con số nào của dữ liệu thì chưa tính là đã trả lời
                    body = _drop_false_no_data(body, pattern)
                    facts = _facts(data)
                    told = bool(facts & _facts(body)) if facts else bool(said and said.search(_norm(body)))
                else:
                    told = bool(said and said.search(_norm(body)))
                if reply() not in body and _norm(extra) not in _norm(body) and not told:
                    notes.append(extra)
        if ORDER_INTENT.search(text) and not ORDER_SAID.search(_norm(body)):
            notes.append(order_note())
        if ORDER_CHANGE.search(text) and not CHANGE_SAID.search(_norm(body)):
            notes.append(order_change_note())
        if (hotline := _missing_hotline(body)) and not any(hotline in re.sub(r"\D", "", n) for n in notes):
            notes.append(hotline_note(hotline))
        notes = list(dict.fromkeys(notes))
        if not notes and body == last.text:
            return None
        return {"messages": [AIMessage(content="\n\n".join([body.rstrip(), *notes]), id=last.id)]}   # cùng id: thay câu cũ


policy_guard = PolicyGuard()
