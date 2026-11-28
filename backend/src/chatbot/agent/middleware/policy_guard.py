"""TẦNG 2 — điều trợ lý không có dữ liệu để tự trả lời: chính sách cửa hàng (giao hàng, đổi trả, thanh toán, khuyến mãi, chính
hãng, hoá đơn, hạn dùng), đặt hàng trong khung chat, đơn hàng của khách chưa đăng nhập; và địa chỉ cửa hàng (đọc từ cài đặt cửa hàng).

Phần trả lời cho các chủ đề này do mã viết để model không tự cam kết điều dữ liệu không có: câu ngắn chỉ hỏi chủ đề đó -> trả lời
soạn sẵn, 0 request LLM; câu còn hỏi cả sản phẩm -> model trả lời phần sản phẩm, câu soạn sẵn được nối vào cuối.
"""
from __future__ import annotations

import re
from typing import Any

from langchain.agents.middleware import AgentMiddleware, AgentState, hook_config
from langchain.messages import AIMessage
from langgraph.runtime import Runtime

from chatbot.agent.middleware._shared import _norm, emit
from chatbot.agent.middleware.personalize_prompt import brands_in, mentions_category
from chatbot.core import shop_settings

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
_ORDER_NOTE = ("Mình chưa tạo được đơn hàng ngay trong khung chat — bạn thêm sản phẩm vào giỏ hàng trên website để đặt nhé; cần hỗ trợ "
               "đặt hàng thì liên hệ CSKH của {shop}.")
_OPS_NOTE = ("Về giao hàng, thanh toán, đổi trả, ưu đãi: phần này thuộc bộ phận CSKH nên mình chưa nắm chắc — bạn liên hệ CSKH của "
             "{shop} để được hỗ trợ chính xác nhé.")


def _with_shop(text: str) -> str:
    return text.replace("{shop}", shop_settings.shop_name())


def ops_reply() -> str:
    return _with_shop(_OPS_REPLY)


def order_note() -> str:
    return _with_shop(_ORDER_NOTE)


def _address_reply() -> str:
    """Địa chỉ từ cài đặt cửa hàng; chưa đọc được cài đặt thì không nêu địa chỉ nào, mời liên hệ CSKH."""
    settings = shop_settings.current()
    if settings is None or not settings.shop.address:
        return ops_reply()
    shop = settings.shop
    maps = f" Bản đồ: {shop.maps_url}" if shop.maps_url else ""
    return (f"{shop.name} ở **{shop.address}**.{maps} Bạn muốn ghé soi da hoặc tư vấn trực tiếp thì đặt lịch trước giúp mình nhé "
            "(đăng nhập rồi nhắn \"đặt lịch soi da\").")


# (nhóm, mẫu trên câu đã chuẩn hoá bằng _norm, câu trả lời khi khách CHỈ hỏi chủ đề này, câu nối khi còn hỏi việc khác,
#  mẫu cho biết câu trả lời của model đã nói điều đó rồi)
TOPICS = [
    ("địa chỉ cửa hàng",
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
    ("vận hành / CSKH",
     re.compile(r"giao hang|giao nhanh|giao trong ngay|bao lau (thi |moi |se )?(giao|nhan|toi|den)|may ngay (thi )?(giao|nhan|toi)|"
                r"ship|van chuyen|doi tra|tra hang|tra lai|hoan tien|bao hanh|thanh toan|chuyen khoan|\bcod\b|tra gop|hotline|"
                r"so dien thoai (cua )?shop|gio mo cua|may gio (mo|dong) cua|mo cua (luc )?may gio|khuyen mai|voucher|ma giam|tich diem|"
                r"the thanh vien|hoa don|sample|tang kem|goi qua"),
     ops_reply,
     lambda: _with_shop(_OPS_NOTE), CSKH),
]
GUEST_ORDER = re.compile(r"(check|kiem tra|xem|tra cuu|theo doi)\s+(giup\s+)?((minh|toi|em|e)\s+)?don\b|"
                         r"\bdon (hang )?(cua )?(minh|toi|em|e)\b|\bma don\b")
OWN_ORDER = re.compile(r"\bdon\b|\bdh\d{3,}\b")
ORDER_INTENT = re.compile(r"\b(dat hang|chot don|len don|dat mua|order)\b|\bmua (thi |hang )?(lam sao|the nao|nhu the nao|kieu gi)\b")
ORDER_SAID = re.compile(r"gio hang|website|trang web|cskh|cham soc khach hang")


def policy_topics(text: str, logged_in: bool) -> list[tuple]:
    """Các chủ đề chính sách có trong câu (đã chuẩn hoá). Khách đã đăng nhập hỏi về ĐƠN CỦA MÌNH ("phí ship của đơn DH…") thì
    không tính: tool đơn hàng có số liệu."""
    if logged_in and OWN_ORDER.search(text):
        return []
    return [t for t in TOPICS if t[1].search(text)]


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
        if topics and short and not asks_product and not ORDER_INTENT.search(text):
            emit({"type": "guard", "tier": 2, "group": topics[0][0]})
            return {"messages": [AIMessage("\n\n".join(dict.fromkeys(reply() for _, _, reply, *_ in topics)))], "jump_to": "end"}
        return None

    def after_agent(self, state: AgentState, runtime: Runtime) -> dict[str, Any] | None:
        last = (state.get("messages") or [None])[-1]
        if last is None or last.type != "ai" or getattr(last, "tool_calls", None):
            return None
        text, answer = _norm(_human_text(state)), _norm(last.text)
        notes = [note() for _, _, reply, note, said in policy_topics(text, bool(getattr(runtime.context, "customer_id", None)))
                 if reply() not in last.text and _norm(note()) not in answer and not (said and said.search(answer))]
        if ORDER_INTENT.search(text) and not ORDER_SAID.search(answer):
            notes.append(order_note())
        if not notes:
            return None
        return {"messages": [AIMessage(content=last.text.rstrip() + "\n\n" + "\n\n".join(notes), id=last.id)]}   # cùng id: thay câu cũ


policy_guard = PolicyGuard()
