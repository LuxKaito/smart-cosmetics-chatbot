"""System prompt theo phiên: khách là ai (tên, đã có lịch sử mua?) / khách mới / khách vãng lai, ghi nhớ dài hạn,
ràng buộc giá vừa nêu — để LLM biết khi nào phải hỏi thêm và phải dùng đúng tham số nào."""
import json
import re
from functools import lru_cache

from langchain.agents.middleware import ModelRequest, dynamic_prompt

from chatbot.agent.middleware._shared import GUEST_BOOKING, _any_tool_called_this_turn, _norm, parse_price_constraints
from chatbot.agent.prompts import base_system_prompt
from chatbot.agent.tools.products import SCAR_QUERY
from chatbot.knowledge.client import get_graph
from chatbot.memory.queries import open_facts

# Câu "trống không": chỉ gồm từ đệm + (tuỳ chọn) tên một loại / ngành hàng — chưa có gì để lọc, nên hỏi lại khách trước.
# Mọi chi tiết khác (loại da, tình trạng, công dụng, mùi, độ tuổi, dung tích, giá, thương hiệu, hoàn cảnh dùng, câu hỏi về đơn /
# lịch / kết quả soi da...) đều làm câu KHÔNG còn trống -> để prompt quyết định gọi tool nào.
FILLER_PHRASES = re.compile(r"\b(goi y|tu van|gioi thieu|mot so|mot vai|bay gio|san pham|my pham|skin ?care|make ?up)\b")
FILLER_WORDS = {"cho", "toi", "minh", "em", "to", "ban", "shop", "ad", "voi", "vai", "may", "mon", "do", "mua", "muon", "can",
                "tim", "xem", "gi", "gio", "nhi", "co", "hay", "khong", "ko", "giup", "nhe", "nha", "a", "oi", "di", "thu", "cai"}


ORDINAL = re.compile(r"\b(cai|san pham|sp|loai|mon|chai|tuyp|hu|cay|lo|em)\s+(dau( tien)?|thu (nhat|hai|ba|tu|\d)|so \d|cuoi( cung)?)\b")


def ordinal_hint(text: str, messages) -> str:
    """Khách nhắc sản phẩm theo thứ tự ("cái đầu tiên giá bn"): nêu rõ danh sách ở câu trả lời GẦN NHẤT của trợ lý, vì model hay
    lấy nhầm danh sách của lượt trước nữa. Tên = đoạn in đậm từ 4 chữ, không phải nhãn ("Công dụng chính:") hay giá."""
    if not ORDINAL.search(_norm(text)):
        return ""
    last_ai = next((m for m in reversed(messages) if m.type == "ai" and not getattr(m, "tool_calls", None) and m.text), None)
    names = list(dict.fromkeys(b.strip() for b in re.findall(r"\*\*(.+?)\*\*", last_ai.text if last_ai else "")
                               if len(b.split()) >= 4 and not b.rstrip().endswith(":")))
    if not names:
        return ""
    return ("\nKHÁCH NHẮC SẢN PHẨM THEO THỨ TỰ: tính theo danh sách trong câu trả lời GẦN NHẤT của bạn (không phải các lượt trước đó): "
            + "; ".join(f"{i}. {n}" for i, n in enumerate(names, 1)))


@lru_cache(maxsize=1)
def _category_names() -> tuple[str, ...]:
    rows = get_graph().query("MATCH (c) WHERE c:Category OR c:CategoryGroup RETURN c.id AS name")
    return tuple(" ".join(re.findall(r"\w+", _norm(r["name"]))) for r in rows if r["name"])


@lru_cache(maxsize=1)
def _brand_names() -> dict[str, str]:
    rows = get_graph().query("MATCH (b:Brand) RETURN b.id AS name")
    return {" ".join(re.findall(r"\w+", _norm(r["name"]))): r["name"] for r in rows if r["name"] and len(r["name"]) >= 3}


def brands_in(text: str) -> list[str]:
    """Thương hiệu có trong kho mà khách nhắc tới, kể cả gõ thường / không dấu ("sua rua mat cerave" -> ["Cerave"])."""
    t = " " + " ".join(re.findall(r"\w+", _norm(text or ""))) + " "
    return [name for key, name in _brand_names().items() if f" {key} " in t]


def mentions_category(text: str) -> bool:
    """Câu nhắc một loại / ngành hàng có trong đồ thị (khớp phần đầu tên loại, tối thiểu 5 ký tự: "serum", "kem dưỡng", "sữa tắm")."""
    t = " " + " ".join(re.findall(r"\w+", _norm(text or ""))) + " "
    for name in _category_names():
        words = name.split()
        if any(len(head := " ".join(words[:k])) >= 5 and f" {head} " in t for k in range(1, len(words) + 1)):
            return True
    return False


# Khách chỉ KỂ về mình (dị ứng, loại da, sở thích) mà không hỏi, không nêu loại sản phẩm, không tả vấn đề cần xử lý
# ("tôi bị dị ứng cồn, da dầu"): không tự chọn loại sản phẩm để gợi ý, ghi nhận rồi hỏi khách cần gì.
SELF_FACT = re.compile(r"\bdi ung\b|\bda (minh |toi |em |cua (minh|toi|em) )?(la )?(da )?(dau|kho|hon hop|thuong|nhay cam)\b|"
                       r"\b(thich|khong thich|ghet|chi dung|hay dung) (mui|ket cau|chat|hang|thuong hieu|do)\b")
ASKING = re.compile(r"\b(tim|goi y|tu van|mua|nen|can|muon|giup|recommend|loai nao|cai nao|gi|nao|bao nhieu|khong nhi|co khong)\b")
# Vấn đề cần xử lý: câu như vậy là nhu cầu, tìm ngay theo quy tắc cũ
SKIN_PROBLEM = re.compile(r"\b(mun|tham|nam|tan nhang|lo chan long|bong troc|ngua|man do|ung do|do rat|sung|rung|gau|lao hoa|nep nhan|"
                          r"chay xe|sam|mui mo hoi|nut ne|kho rap|bet dinh|nhon qua|bong dau)\b")


def is_self_report(text: str) -> bool:
    """"Tôi bị dị ứng cồn, da dầu", "Da mình là da khô" -> True; "Da dầu hay nổi mụn", "Da dầu nên dùng serum gì?",
    "Tôi dị ứng cồn, tìm kem chống nắng" -> False."""
    t = _norm(text or "")
    if "?" in t or not SELF_FACT.search(t) or ASKING.search(t) or SKIN_PROBLEM.search(t):
        return False
    return not mentions_category(text)


def is_bare_ask(text: str) -> bool:
    """"Gợi ý cho mình vài sản phẩm", "Gợi ý kem dưỡng cho tôi", "Son dưỡng môi" -> True;
    "Sữa tắm thơm lâu", "Kem dưỡng cho người 40 tuổi", "Da dễ ửng đỏ" -> False."""
    words = re.findall(r"\w+", FILLER_PHRASES.sub(" ", _norm(text or "")))
    rest = " ".join(w for w in words if w not in FILLER_WORDS)
    return not rest or any(f" {rest} " in f" {name} " for name in _category_names())


@dynamic_prompt
def personalize_prompt(request: ModelRequest) -> str:
    ctx = request.runtime.context
    cid = getattr(ctx, "customer_id", None) if ctx else None
    has_history = False
    if not cid:
        who = ("NGỮ CẢNH PHIÊN: khách vãng lai CHƯA ĐĂNG NHẬP — không có lịch sử mua; tư vấn theo câu hỏi, hỏi thêm nhu cầu nếu thiếu tiêu chí. "
               "Khách hỏi về lịch sử mua, đơn hàng hay gợi ý riêng cho mình thì nói rõ là khách CHƯA ĐĂNG NHẬP và mời đăng nhập; "
               "không nói \"tài khoản của bạn chưa có lịch sử\" vì khách chưa có tài khoản nào trong phiên này.")
    else:
        from chatbot.knowledge import customer_sync

        customer_sync.ensure_customer(cid)                          # đơn / hạng mới bên cửa hàng: cập nhật node trước khi đọc
        row = get_graph().query("""MATCH (c:Customer {id: $cid}) OPTIONAL MATCH (c)-[:HAS_TIER]->(t)
                             RETURN c.name AS name, t.id AS tier, size([(c)-[:PURCHASED]->() | 1]) AS n""", params={"cid": cid})
        if row and row[0]["n"]:
            r = row[0]
            has_history = True
            who = (f"NGỮ CẢNH PHIÊN: khách đã đăng nhập — {r['name']} (mã {cid}), ĐÃ có lịch sử mua. "
                   f"Mọi số liệu về khách (hạng, chi tiêu, số đơn, số sản phẩm, đã mua gì) PHẢI lấy từ tool get_my_profile / get_my_purchases — "
                   f"không được trả lời từ ngữ cảnh này.")
        elif row:
            who = f"NGỮ CẢNH PHIÊN: khách đã đăng nhập — {row[0]['name']} (mã {cid}) nhưng là KHÁCH MỚI, chưa có lịch sử mua: hỏi nhu cầu trước khi gợi ý."
        else:
            who = f"NGỮ CẢNH PHIÊN: mã khách {cid} không có trong hệ thống — coi như khách vãng lai."
    mem_note = ""
    if facts := open_facts(cid):
        mem_note = ("\nGHI NHỚ VỀ KHÁCH (khách tự chia sẻ ở các phiên trước, còn hiệu lực — đã đủ, KHÔNG cần gọi recall_user_facts; "
                    "tôn trọng tuyệt đối, dị ứng thì loại mọi sản phẩm có thành phần đó và nói rõ \"vì bạn từng chia sẻ...\"):\n"
                    + "\n".join(f"- {f}" for f in facts))
    hint = ""
    last_human = next((m for m in reversed(request.messages) if m.type == "human"), None)
    if last_human is not None:
        ht = last_human.text if hasattr(last_human, "text") else str(last_human.content)
        pc = parse_price_constraints(ht)
        if pc:
            hint = "\nRÀNG BUỘC GIÁ KHÁCH VỪA NÊU (hệ thống đã phân tích — dùng ĐÚNG các tham số này khi gọi tool): " + json.dumps(pc, ensure_ascii=False)
        if brands := brands_in(ht):
            hint += (f"\nTHƯƠNG HIỆU CÓ TRONG KHO MÀ KHÁCH NHẮC TỚI: {', '.join(brands)} — nếu khách muốn tìm theo hãng thì truyền "
                     f"brand đúng tên này; chỉ nói shop không có hãng đó khi tool lọc theo brand trả rỗng.")
        if SCAR_QUERY.search(ht):
            hint += ("\nKHÁCH HỎI VỀ SẸO: kho có nhãn công dụng \"Mờ sẹo\" — tìm bằng filter_products(benefit=\"mờ sẹo\"), không "
                     "dùng tìm kiếm ngữ nghĩa.")
        if not cid and GUEST_BOOKING.search(_norm(ht)):
            hint += ("\nKHÁCH VÃNG LAI ĐANG HỎI VỀ LỊCH TƯ VẤN: hệ thống sẽ TỰ NỐI hướng dẫn đăng nhập để đặt lịch vào cuối câu trả lời. "
                     "Bạn KHÔNG trả lời phần lịch hẹn (không xin ngày giờ, không nói có hay không có dịch vụ); chỉ trả lời phần còn lại "
                     "của câu hỏi.")
        from chatbot.agent.middleware.policy_guard import ORDER_INTENT, policy_topics  # policy_guard dùng lại bộ dò loại ở file này

        asked = [name for name, *_ in policy_topics(_norm(ht), bool(cid))] + (["đặt hàng trong khung chat"] if ORDER_INTENT.search(_norm(ht)) else [])
        if asked:
            hint += (f"\nCÂU CÓ PHẦN HỎI VỀ {', '.join(asked).upper()}: dữ liệu của bạn KHÔNG có các thông tin này; hệ thống sẽ TỰ NỐI câu "
                     "trả lời cho phần đó vào cuối. Bạn KHÔNG trả lời phần đó (không cam kết, không nêu số ngày / phí / ưu đãi / địa chỉ, "
                     "không nói đã đặt hàng); chỉ trả lời phần còn lại của câu hỏi.")
        if is_self_report(ht) and not _any_tool_called_this_turn(request.messages):
            hint += ("\nKHÁCH CHỈ KỂ VỀ MÌNH (dị ứng / loại da / sở thích), CHƯA HỎI GÌ và chưa nêu loại sản phẩm. KHÔNG gọi tool, KHÔNG "
                     "tự chọn một loại sản phẩm để gợi ý. Ghi nhận ngắn điều khách kể"
                     + (" (nói mình sẽ lưu ý điều này khi tư vấn cho bạn)" if cid else "")
                     + ", rồi hỏi MỘT câu: bạn đang cần tìm loại sản phẩm nào (ví dụ sữa rửa mặt, kem dưỡng, kem chống nắng).")
        hint += ordinal_hint(ht, request.messages)
        first_turn = sum(1 for m in request.messages if m.type == "human") == 1
        if not has_history and first_turn and is_bare_ask(ht) and not _any_tool_called_this_turn(request.messages):
            hint += ("\nCÂU HỎI NÀY CHƯA CÓ TIÊU CHÍ (chỉ nêu chung chung hoặc chỉ nêu loại sản phẩm) và khách không có lịch sử mua. "
                     "KHÔNG gọi tool ở lượt này. Hãy hỏi lại khách 2 câu ngắn (ví dụ: loại da hoặc tình trạng da / nhu cầu; khoảng giá "
                     "mong muốn) rồi dừng.")
    return base_system_prompt() + "\n\n" + who + mem_note + hint
