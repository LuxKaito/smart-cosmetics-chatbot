"""Guard tất định chống bịa quanh mỗi lượt gọi model: output rỗng / rác, câu trả lời bỏ lửng sau dấu ':', nêu sản phẩm-giá mà
lượt này chưa tool nào có dữ liệu, giờ trống không có trong tool, hỏi lại thay vì tìm, phủ nhận kết quả tool, giá vượt ngân sách,
tráo giá giữa hai sản phẩm, giá không khớp output tool. Gặp lỗi thì sinh lại kèm lời nhắc (tối đa 2 lần)."""
import logging
import re
from collections import Counter
from collections.abc import Callable

from langchain.agents.middleware import ModelRequest, ModelResponse, wrap_model_call
from langchain.messages import AIMessage, SystemMessage

from chatbot.agent.middleware._shared import (
    _any_tool_called_this_turn,
    _turn_tool_messages,
    money_amounts,
    parse_price_constraints,
    stage,
)

log = logging.getLogger(__name__)


def _looks_bad(msg) -> bool:
    if getattr(msg, "tool_calls", None):
        return False
    text = (msg.text if hasattr(msg, "text") else str(msg.content)) or ""
    if not text.strip():
        return True                                        # message rỗng
    if re.search(r'^\s*\{"type":\s*"function"|"function":\s*\{|<nil>|"parameters":\s*\{', text):
        return True                                        # model lộ JSON schema của tool thay vì gọi tool
    latin_vi = sum(1 for ch in text if ch.isascii() or "À" <= ch <= "ỹ")
    if latin_vi / max(1, len(text)) < 0.85 or "** ** **" in text:   # token rác (CJK, ký tự lạ) / lặp
        return True
    letters = [ch for ch in text if ch.isalpha()]
    vi = sum(1 for ch in letters if "À" <= ch <= "ỹ")
    # trợ lý trả lời tiếng Việt: < 2% chữ có dấu trên một đoạn dài = model lạc sang tiếng Anh / lộ "thinking"
    return len(letters) > 80 and vi / len(letters) < 0.02


regenerations: Counter[str] = Counter()         # số lần từng loại kiểm tra bắt model viết lại (bộ đánh giá đọc để báo cáo)

PRICE_CLAIM = re.compile(r"\d{1,3}(?:[.,]\d{3})+\s*(?:đ|₫|vnđ|vnd)", re.IGNORECASE)
def _norm_vi(s: str) -> str:
    import unicodedata
    s = s.replace("đ", "d").replace("Đ", "D")
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


PRODUCT_TOOLS = {"recommend_for_me", "filter_products", "suggest_complementary_products", "build_my_routine",
                 "search_products_semantic", "find_similar_products", "get_product_details", "get_my_purchases",
                 # tool đơn hàng cũng trả tên + giá sản phẩm -> câu trả lời về đơn hàng là CÓ căn cứ, guard không được ép gọi tool khác
                 "get_my_orders", "get_my_order_detail",
                 # routine đã lưu lúc soi da cũng là dữ liệu sản phẩm thật (tên + giá) lấy từ graph
                 "get_my_skin_profile"}
# Thông tin cửa hàng (phí ship, mức giảm của voucher): chỉ làm căn cứ cho ĐÚNG các số tiền tool đó trả về, không cho sản phẩm.
SHOP_INFO_TOOLS = {"get_shop_policies"}
GROUNDING_NUDGE = ("Lượt này bạn CHƯA gọi tool nào nhưng câu trả lời lại nêu tên/giá sản phẩm hoặc kết luận 'không có' — không được bịa. "
                   "Hãy gọi tool phù hợp (recommend_for_me / filter_products / suggest_complementary_products / build_my_routine / "
                   "search_products_semantic / get_product_details) rồi mới trả lời dựa trên kết quả tool.")


def _product_tool_called_this_turn(messages) -> bool:
    return any(getattr(m, "name", "") in PRODUCT_TOOLS for m in _turn_tool_messages(messages))


def _prices_from_shop_info(text: str, messages) -> bool:
    """Mọi số tiền trong câu trả lời đều có trong kết quả get_shop_policies của lượt (phí ship, ngưỡng freeship, voucher)."""
    if not any(getattr(m, "name", "") in SHOP_INFO_TOOLS for m in _turn_tool_messages(messages)):
        return False
    known = _tool_numbers_this_turn(messages)
    return all(int(re.sub(r"[.,]", "", re.match(r"[\d.,]+", x).group(0))) in known for x in PRICE_CLAIM.findall(text))


def _tool_text_this_turn(messages) -> str:
    return _norm_vi(" ".join(str(m.content) for m in _turn_tool_messages(messages)))


def _tool_numbers_this_turn(messages) -> set[int]:
    """Mọi số tiền trong output tool của lượt: số trần ("sale_price": 159000) và số có dấu nghìn (phân loại "30ml — 144.000đ")."""
    return {int(re.sub(r"[.,]", "", x)) for m in _turn_tool_messages(messages)
            for x in re.findall(r"\d{1,3}(?:[.,]\d{3})+|\d{4,9}", str(m.content))}


NEGATIVE_CLAIM = re.compile(r"(chưa có thông tin|không có thông tin|không tìm thấy|chưa có sản phẩm|không có sản phẩm|"
                            r"hệ thống (hiện )?(chưa|không) có|hiện (tại )?(chưa|không) có)", re.IGNORECASE)
MISSING_ATTRIBUTE = re.compile(r"(hệ thống\s+)?(hiện\s+)?(tại\s+)?(chưa|không) (có|ghi nhận|cập nhật|lưu)\s+(sẵn\s+)?(thông tin|dữ liệu|ghi chú)",
                               re.IGNORECASE)
# Khẳng định shop CÓ hàng ("LuxBerry hiện có serum của Sulwhasoo") cũng phải có tool chống đỡ.
POSITIVE_STOCK_CLAIM = re.compile(r"(hiện|đang|luxberry|shop|bên mình|cửa hàng)\s*(đang\s*)?(có|bán|kinh doanh)\s*(sẵn\s*)?"
                                  r"(nhiều\s*|các\s*|một số\s*)?(sản phẩm|dòng|mẫu|loại|hàng)", re.IGNORECASE)
# "Chưa có" nhưng KHÔNG nói về hàng của shop: mời đăng nhập, chưa có lịch sử mua, hay hỏi lại nhu cầu — không cần tool, không ép tìm.
NOT_ABOUT_STOCK = re.compile(r"đăng nhập|chưa có lịch sử|chưa (từng )?mua|chưa có đơn|chưa ghi nhận (đơn|giao dịch|lịch sử)",
                             re.IGNORECASE)
CLARIFY_QUESTION = re.compile(r"(loại da|tình trạng da|ngân sách|khoảng giá|mức giá|nhu cầu)[^?\n]{0,80}\?", re.IGNORECASE)

PRODUCT_NAME_HINT = re.compile(r"\*\*[^*\n]{10,}\*\*|^\s*\d+\.\s+\*?\*?[A-ZÀ-Ỹ][^\n]{10,}", re.MULTILINE)
# Khung mẫu chưa điền ("Kem dưỡng tay [tên sản phẩm 1]", "[giá]"): model viết dàn ý thay vì tra dữ liệu
PLACEHOLDER = re.compile(r"\[\s*(tên|giá|sản phẩm|thương hiệu|link)\b[^\]\n]{0,40}\]", re.IGNORECASE)
PRODUCT_WORDS = re.compile(r"\b(khăn|kem|sữa|serum|dầu|son|nước|mặt nạ|gel|combo|toner|xịt|phấn|tinh chất|bộ|tẩy)\b", re.IGNORECASE)

def _ungrounded_product_claim(msg, request) -> bool:
    """Nêu giá / liệt kê sản phẩm, hoặc kết luận 'không có' — mà lượt này chưa có nguồn tool nào cho chúng.
    Tên sản phẩm có trong output của BẤT KỲ tool nào trong lượt (kể cả get_my_profile: món đã mua) = grounded."""
    if getattr(msg, "tool_calls", None):
        return False
    text = (msg.text if hasattr(msg, "text") else str(msg.content)) or ""
    if PLACEHOLDER.search(text):
        return True
    if not _product_tool_called_this_turn(request.messages):
        if PRICE_CLAIM.search(text) and not _prices_from_shop_info(text, request.messages):
            return True
        if POSITIVE_STOCK_CLAIM.search(text) and not CLARIFY_QUESTION.search(text):   # hỏi lại nhu cầu thì chưa cần tra
            return True
        names = [n.strip("* ").strip() for n in PRODUCT_NAME_HINT.findall(text)]
        # chỉ xét cụm trông như TÊN SẢN PHẨM thật (Title Case >= 3 từ viết hoa, hoặc có dung tích "50ml/30g");
        # câu hỏi làm rõ kiểu "**kem chống nắng cho da dầu**" là cụm chung, không phải bịa sản phẩm
        names = [n for n in names if PRODUCT_WORDS.search(n)
                 and (re.search(r"\d+\s*(ml|g|gr|gram)\b", n, re.IGNORECASE)
                      or sum(1 for w in n.split() if w[:1].isupper()) >= 3)]
        if names:
            pool = _tool_text_this_turn(request.messages)
            for n in names:
                key = _norm_vi(re.sub(r"^\d+\.\s*", "", n))[:25]
                if len(key) >= 12 and key not in pool:
                    return True                      # có tên sản phẩm không xuất hiện trong bất kỳ output tool nào
    if NOT_ABOUT_STOCK.search(text) or CLARIFY_QUESTION.search(text):
        return False
    return bool(NEGATIVE_CLAIM.search(text)) and not _any_tool_called_this_turn(request.messages)


def _denies_tool_results(msg, request) -> int:
    """Câu trả lời nói 'không có/chưa có' trong khi tool lượt này ĐÃ trả về sản phẩm -> số sản phẩm tool trả về. Câu vừa nói
    "chưa có loại ghi đúng pH 5.5" vừa giới thiệu sản phẩm của tool là trả lời trung thực, không phải phủ nhận."""
    from chatbot.chat.cards import mentioned_products

    if getattr(msg, "tool_calls", None):
        return 0
    text = (msg.text if hasattr(msg, "text") else str(msg.content)) or ""
    # "chưa có thông tin về xuất xứ / giấy phép" là thiếu một THUỘC TÍNH (prompt dặn nói vậy), không phải nói shop không có hàng
    if not NEGATIVE_CLAIM.search(MISSING_ATTRIBUTE.sub(" ", text)):
        return 0
    outputs = [str(m.content) for m in _turn_tool_messages(request.messages) if getattr(m, "name", "") in PRODUCT_TOOLS]
    if mentioned_products(outputs, text, limit=1):
        return 0
    return sum(len(re.findall(r'"product": "|Sản phẩm: ', o)) for o in outputs)


def _forced_tool_call(request) -> "AIMessage | None":
    """Model phớt lờ nhắc nhở -> tự ép một tool call có thật (tìm ngữ nghĩa theo nguyên văn câu khách)."""
    import uuid
    last_human = next((m for m in reversed(request.messages) if m.type == "human"), None)
    if last_human is None:
        return None
    text = last_human.text if hasattr(last_human, "text") else str(last_human.content)
    return AIMessage(content="", tool_calls=[{"name": "search_products_semantic", "args": {"query": text, "k": 5},
                                             "id": f"forced-{uuid.uuid4().hex[:8]}", "type": "tool_call"}])


PRICE_KEYS = ("sale_price", "original_price", "unit_price", "line_total")
# Chữ ngay trước số tiền cho thấy đó không phải giá của sản phẩm trên dòng ("80.000đ - 266.000đ": đầu cuối khoảng giá theo dung tích)
NOT_ITS_PRICE = re.compile(r"(tổng|tiết kiệm|giảm|dưới|trên|tầm|khoảng|chênh|ngân sách|tối đa|từ|hơn|so với|đến|đ\s*[-–])\s*[:~]?\s*$",
                           re.IGNORECASE)
BULLET = re.compile(r"\s*([-*+•]|\d+[.)])\s")


def _tool_product_prices(messages) -> dict[str, set[int]]:
    """{tên sản phẩm đã chuẩn hoá: các giá của nó} từ output tool của lượt: giá bán, giá gốc, giá từng phân loại, đơn giá / thành
    tiền trong đơn hàng. Hiểu cả JSON (filter_products, get_product_details...) lẫn văn bản "Sản phẩm: ..." của tìm ngữ nghĩa."""
    import json

    out: dict[str, set[int]] = {}

    def walk(node):
        if isinstance(node, dict):
            name = node.get("product") or node.get("product_name")
            if isinstance(name, str):
                prices = out.setdefault(_norm_vi(name), set())
                attrs = node.get("attributes") if isinstance(node.get("attributes"), dict) else {}
                for src in (node, attrs):
                    prices.update(int(src[k]) for k in PRICE_KEYS if isinstance(src.get(k), (int, float)))
                    for v in src.get("variants") or []:
                        prices.update(int(re.sub(r"[.,]", "", x)) for x in re.findall(r"\d{1,3}(?:[.,]\d{3})+", str(v)))
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    for m in _turn_tool_messages(messages):
        text = str(m.content)
        start = min((i for i in (text.find("["), text.find("{")) if i >= 0), default=-1)
        body = text[start:] if start >= 0 else ""          # bỏ dòng ghi chú của tool đứng trước JSON ("(đã nới ...)")
        for chunk in body.splitlines() if body.startswith("{") and "\n{" in body else [body or text]:
            try:
                walk(json.loads(chunk))
                continue
            except ValueError:
                pass
            for block in re.split(r"\n(?=\[score=)", chunk):           # văn bản của search_products_semantic
                head = re.search(r"Sản phẩm:\s*(.+)", block)
                if head:
                    out.setdefault(_norm_vi(head.group(1)), set()).update(
                        int(x) for x in re.findall(r"\d{4,9}", re.sub(r"(?<=\d)[.,](?=\d)", "", block.split("Sản phẩm:", 1)[1])))
    return out


def _swapped_prices(msg, request) -> list[str]:
    """Dòng nêu MỘT sản phẩm (đúng tên đầy đủ trong output tool) kèm một giá KHÔNG phải của nó nhưng là giá của sản phẩm khác trong
    output tool -> tráo giá giữa hai sản phẩm (vd. ghi giá của sản phẩm đứng cạnh). Dòng con (gạch đầu dòng / thụt lề, vd.
    "- Giá bán: ...") thuộc sản phẩm của dòng trên. Dòng có 2 sản phẩm / dòng tổng tiền bỏ qua."""
    if getattr(msg, "tool_calls", None):
        return []
    prices = _tool_product_prices(request.messages)
    if len(prices) < 2:
        return []
    out = []
    current, depth, head_is_bullet = None, 0, False
    for line in ((msg.text if hasattr(msg, "text") else str(msg.content)) or "").splitlines():
        n = _norm_vi(line)
        names = [p for p in prices if p and len(p) >= 15 and p in n]
        names = [p for p in names if not any(p != q and p in q for q in names)]     # tên ngắn nằm trong tên dài -> một sản phẩm
        indent, bullet = len(line) - len(line.lstrip()), bool(BULLET.match(line))
        if names:
            current, depth, head_is_bullet = (names[0] if len(names) == 1 else None), indent, bullet
        elif line.strip() and not (indent > depth or (bullet and not head_is_bullet)):
            current = None      # gạch đầu dòng ngang cấp (sản phẩm khác, có thể viết gọn tên) / đoạn văn thường
        if current is None:
            continue
        own = prices[current]
        mine = set(current.split())
        for m in PRICE_NUMBER.finditer(line):
            value = int(re.sub(r"[.,]", "", m.group(1)))
            if NOT_ITS_PRICE.search(line[:m.start()]) or not own or value in own:
                continue
            owners = [k for k, v in prices.items() if k != current and value in v]
            # sản phẩm có giá đó cũng được nhắc trên dòng (dù viết gọn, vd. "hoặc Jomi Cotton Pads (27.000đ)") -> không phải tráo giá
            if owners and not any(w in n.split() for k in owners for w in set(k.split()) - mine if len(w) >= 4):
                out.append(f"{m.group(1)}đ")
    return out


# Câu hỏi lại nhu cầu (dấu "?" có thể ở xa: "cho mình biết thêm tình trạng da ... (ví dụ: ...)?")
ASKS_NEEDS = re.compile(r"(cho mình (biết|xin|hỏi)|hỏi thêm|chia sẻ thêm|loại da|tình trạng da|ngân sách|khoảng giá|mức giá|phân khúc)",
                        re.IGNORECASE)
# Khách tả tình trạng của chính mình ("da mặt dễ ửng đỏ", "người hay có mùi mồ hôi", "lỗ chân lông to quá"): đủ để tìm ngay
DESCRIBES_CONDITION = re.compile(r"\b(da|mặt|môi|tóc|người|cơ thể|nách|lỗ chân lông)\b[^.?!]*\b(hay|dễ|bị|dạo này|quá|rất|toàn)\b",
                                 re.IGNORECASE)
# Câu về thuốc / mang thai: ưu tiên khuyên hỏi bác sĩ, không ép tìm sản phẩm
MEDICAL = re.compile(r"thuốc|kê đơn|mang thai|có bầu|bầu bí|cho con bú|isotretinoin|tretinoin|corticoid", re.IGNORECASE)
# Hỏi CÁCH DÙNG một món khách đang có ("quên cách dùng serum"): hỏi lại "serum nào" là đúng, không phải đi tìm sản phẩm mới
HOW_TO_USE = re.compile(r"dùng (thế nào|như thế nào|ra sao|sao)|cách (dùng|sử dụng|thoa|bôi)|hướng dẫn", re.IGNORECASE)
ASK_BACK_NUDGE = ("Khách đã nêu loại sản phẩm kèm tiêu chí / nhu cầu nên KHÔNG hỏi lại trước. Hãy gọi tool tìm (filter_products hoặc "
                  "search_products_semantic) theo đúng câu khách, gợi ý 4 sản phẩm, rồi mới hỏi thêm (loại da, ngân sách) nếu cần.")
DANGLING_NUDGE = ("Câu trả lời dừng ở dấu ':' như sắp liệt kê / gửi thêm thông tin nhưng phía sau không có gì. Nếu cần sản phẩm hay dữ "
                  "liệu, hãy GỌI TOOL phù hợp (filter_products / search_products_semantic / get_product_details) rồi trình bày đầy đủ "
                  "từ kết quả; nếu không cần thì bỏ câu dẫn đó.")


def _dangling_list(msg) -> bool:
    """Câu trả lời cuối kết thúc bằng câu dẫn "...các sản phẩm sau nha:" mà không có gì phía sau (model dừng sớm, chưa gọi tool)."""
    if getattr(msg, "tool_calls", None):
        return False
    text = ((msg.text if hasattr(msg, "text") else str(msg.content)) or "").rstrip()
    return bool(text) and text.endswith((":", "："))


# Khách xin chọn sản phẩm ("nên dùng ... gì / nào", "loại nào", "tone nào", "gợi ý") -> phải tìm, không chỉ khuyên chung
WANTS_PICKS = re.compile(r"nên (dùng|mua|chọn)\b.*\b(gì|nào)|\b(loại|dòng|tone|màu|mã màu|sản phẩm|sp) nào\b|gợi ý|recommend",
                         re.IGNORECASE)


def _asks_back_instead_of_search(msg, request) -> bool:
    """Chưa gọi tool, câu trả lời hỏi lại nhu cầu hoặc kết thúc bằng một câu hỏi, trong khi câu khách đã có loại sản phẩm + chi
    tiết (không trống không) hoặc đã tả rõ tình trạng của mình."""
    from chatbot.agent.middleware.personalize_prompt import is_bare_ask, is_self_report, mentions_category

    if getattr(msg, "tool_calls", None) or _any_tool_called_this_turn(request.messages):
        return False
    text = (msg.text if hasattr(msg, "text") else str(msg.content)) or ""
    last_human = next((m for m in reversed(request.messages) if m.type == "human"), None)
    question = (last_human.text if hasattr(last_human, "text") else str(last_human.content)) if last_human is not None else ""
    asks = ("?" in text and ASKS_NEEDS.search(text)) or text.rstrip().endswith("?")
    if not (asks or WANTS_PICKS.search(question)) or PRICE_CLAIM.search(text):
        return False
    return (bool(question) and not MEDICAL.search(question) and not HOW_TO_USE.search(question) and not is_self_report(question)
            and (mentions_category(question) or bool(DESCRIBES_CONDITION.search(question))) and not is_bare_ask(question))


# Câu hỏi tìm chung chung ("nên dùng serum gì") mà tool trả nhiều sản phẩm, câu trả lời chỉ nêu 1 -> khách thiếu lựa chọn.
SEARCH_TOOLS = {"filter_products", "search_products_semantic", "recommend_for_me"}
ONE_WANTED = re.compile(r"nhất|một (sản phẩm|loại|món|cái)|\b1 (sản phẩm|loại|món|cái)\b|chọn giúp|nào tốt hơn|hay là", re.IGNORECASE)
DOCTOR = re.compile(r"bác sĩ|da liễu", re.IGNORECASE)
FEW_NUDGE = ("Tool đã trả nhiều sản phẩm hợp tiêu chí nhưng câu trả lời giới thiệu chưa tới 2 sản phẩm. Hãy gợi ý 2-4 sản phẩm từ "
             "kết quả tool, mỗi sản phẩm một dòng tên đầy đủ in đậm đúng như tool trả về, để khách có lựa chọn; sản phẩm nào không "
             "hợp tiêu chí thì bỏ qua.")


def _too_few_suggestions(msg, request) -> bool:
    from chatbot.chat.cards import mentioned_products

    if getattr(msg, "tool_calls", None):
        return False
    outputs = _turn_tool_messages(request.messages)
    names = {m.name for m in outputs}
    if not names or not names <= SEARCH_TOOLS:          # đã tra chi tiết / tool cá nhân -> có thể khách hỏi đúng một món
        return False
    last_human = next((m for m in reversed(request.messages) if m.type == "human"), None)
    question = (last_human.text if hasattr(last_human, "text") else str(last_human.content)) if last_human is not None else ""
    if not question or ONE_WANTED.search(question):
        return False
    texts = [str(m.content) for m in outputs]
    found = len({n for n in _tool_product_prices(request.messages) if len(n) >= 15})
    if not found or mentioned_products(texts, question, limit=1):
        return False                                    # tool không ra gì / khách hỏi về đúng một sản phẩm có tên trong câu
    answer = (msg.text if hasattr(msg, "text") else str(msg.content)) or ""
    if DOCTOR.search(answer):                           # khuyên gặp bác sĩ (mụn viêm kéo dài...) thì không ép gợi ý thêm
        return False
    # gạch đầu dòng cấp ngoài cùng có tên in đậm = một sản phẩm được liệt kê (tên viết gọn mentioned_products có thể không nhận ra);
    # nhãn in đậm kết thúc bằng dấu hai chấm ("**Cushion (Phấn nước):**", "**Vì sao phù hợp:**") không phải tên sản phẩm
    listed = sum(bool(line[:1] in "-*+•" and BULLET.match(line) and re.search(r"\*\*[^*]{15,}(?<!:)\*\*(?!\s*:)", line))
                 for line in answer.splitlines())
    named = len(mentioned_products(texts, answer, limit=None))
    # không nêu sản phẩm nào dù tool đã tìm ra; hoặc chỉ nêu 1 khi tool có từ 3 lựa chọn
    return listed < 2 and (named == 0 or (named == 1 and found >= 3))


# Nêu khung giờ trống ("09:00 - 10:00 còn trống") thì phải có kết quả tra lịch của lượt này.
# Cam kết / chính sách của cửa hàng mà trợ lý không có dữ liệu (khớp trên câu trả lời đã bỏ dấu). Model nhỏ hay tự nói "cam kết 100 %
# chính hãng", "giao trong 2-5 ngày", "có xuất hoá đơn đỏ", "cửa hàng chỉ bán trực tuyến".
INVENTED_POLICY = re.compile(
    r"(cam ket|dam bao|chac chan) (\w+ ){0,6}(chinh hang|hang that)|100 (phan tram )?(san pham |hang )?chinh hang|chinh hang 100|"
    r"deu la hang chinh hang|(ho tro|co the|duoc) xuat hoa don|giao (hang )?(nhanh )?trong (ngay|vong \d|\d)|"
    r"(giao|nhan hang|van chuyen|ship) (\w+ ){0,8}\d+ (den |toi )?\d+ ngay|\d+ (den |toi )?\d+ ngay lam viec|"
    r"mien phi (van chuyen|giao hang|ship)|freeship (cho|toan|don|tu)|doi tra (trong|mien phi)|hoan tien (trong|100)|"
    r"(ho tro|chap nhan) (thanh toan khi nhan|cod|tra gop)|cua hang (my pham )?truc tuyen|"
    r"(hoan toan|chi) (ban |phuc vu )?(hang )?(truc tuyen|online)")
# Nhiều sản phẩm gộp một dòng, tên viết gọn bằng chữ nghiêng kèm giá: "*Laurier Fresh&Free* (từ 48.000đ), *Laurier 1mm* (38.000đ)"
ITALIC_NAME_PRICE = re.compile(r"(?<![*\w])\*(?![\s*])[^*\n:]{4,60}(?<!\s)\*(?!\*)\s*\(?(?:từ |giá )?\d{1,3}[.,]\d{3}")
SHORT_NAMES_NUDGE = ("Câu trả lời gộp nhiều sản phẩm vào một dòng và viết gọn tên bằng chữ nghiêng. Viết lại: mỗi sản phẩm một gạch đầu "
                     "dòng riêng, in đậm NGUYÊN VĂN tên đầy đủ như tool trả về, kèm giá của đúng sản phẩm đó; không dùng chữ nghiêng.")


def _grouped_short_names(msg) -> bool:
    return not getattr(msg, "tool_calls", None) and any(len(ITALIC_NAME_PRICE.findall(line)) >= 2 for line in (msg.text or "").splitlines())


NOT_PROMISED = re.compile(r"(khong|chua) (the |co |duoc )?(\w+ )?$")       # "mình không thể cam kết ..." không phải cam kết
# Giao hàng, đổi trả, thanh toán, freeship: get_shop_policies trả dữ liệu thật của cửa hàng; model diễn đạt lại ("giao trong 1–2
# ngày" thay cho "giao khoảng 1–2 ngày") nên không so từng chữ khi lượt này đã gọi tool đó. Cam kết chính hãng, hoá đơn vẫn bị bắt.
SHOP_DATA_CLAIM = re.compile(r"giao|nhan hang|van chuyen|ship|ngay|mien phi|freeship|doi tra|hoan tien|thanh toan|cod")
POLICY_NUDGE = ("Bạn vừa tự nêu chính sách / cam kết của cửa hàng («{said}») trong khi dữ liệu của bạn KHÔNG có thông tin đó. Viết lại câu "
                "trả lời: bỏ hẳn nội dung đó; với giao hàng, đổi trả, thanh toán, voucher thì gọi get_shop_policies và nói đúng kết quả; "
                "với phần khác (chính hãng, hoá đơn), nói rằng bạn chưa nắm và mời khách liên hệ CSKH. Các phần khác giữ nguyên.")


def _invented_policy(msg, request) -> str | None:
    """Cụm cam kết về chính sách cửa hàng trong câu trả lời cuối mà lời nhắc hệ thống và kết quả tool của lượt này không có."""
    if getattr(msg, "tool_calls", None):
        return None
    answer = _norm_vi(msg.text)
    known = _norm_vi((request.system_message.text if request.system_message else "") + " " + _tool_text_this_turn(request.messages))
    shop_data = any(getattr(m, "name", "") == "get_shop_policies" for m in _turn_tool_messages(request.messages))
    for m in INVENTED_POLICY.finditer(answer):
        if shop_data and SHOP_DATA_CLAIM.search(m.group(0)):
            continue
        if m.group(0) not in known and not NOT_PROMISED.search(answer[max(0, m.start() - 24):m.start()]):
            return m.group(0)
    return None


SLOT_TIME = re.compile(r"\b\d{1,2}\s*[:h]\s*\d{2}\b")
SLOT_WORDS = re.compile(r"trống|khung giờ|còn chỗ|còn lịch", re.IGNORECASE)
SLOT_TOOLS = {"find_consultation_slots", "list_my_consultations", "book_consultation", "reschedule_consultation"}
SLOT_NUDGE = ("Câu trả lời nêu khung giờ trống nhưng lượt này CHƯA tra lịch. Không được tự đặt ra giờ: hãy gọi find_consultation_slots "
              "rồi chỉ nêu đúng các giờ tool trả về.")


def _ungrounded_slots(msg, request) -> bool:
    if getattr(msg, "tool_calls", None):
        return False
    text = (msg.text if hasattr(msg, "text") else str(msg.content)) or ""
    return (bool(SLOT_TIME.search(text) and SLOT_WORDS.search(text))
            and not any(getattr(m, "name", "") in SLOT_TOOLS for m in _turn_tool_messages(request.messages)))


PRICE_NUMBER = re.compile(r"(\d{1,3}(?:[.,]\d{3})+)\s*(?:đ|₫|vnđ|vnd)", re.IGNORECASE)

def _over_budget(msg, request) -> list[str]:
    """Khách nói 'dưới X' mà câu trả lời nêu sản phẩm giá > X."""
    if getattr(msg, "tool_calls", None):
        return []
    last_human = next((m for m in reversed(request.messages) if m.type == "human"), None)
    if last_human is None:
        return []
    mx = parse_price_constraints(last_human.text if hasattr(last_human, "text") else str(last_human.content)).get("max_price")
    if not mx:
        return []
    text = (msg.text if hasattr(msg, "text") else str(msg.content)) or ""
    claimed = {int(re.sub(r"[.,]", "", p)) for p in PRICE_NUMBER.findall(text)}
    return [f"{p:,}".replace(",", ".") + "đ" for p in sorted(claimed) if p > mx]


def _wrong_prices(msg, request) -> list[str]:
    """Giá nêu trong câu trả lời phải xuất hiện y nguyên trong output tool của lượt này (chống đọc sai 21000 -> 210.000đ)."""
    if getattr(msg, "tool_calls", None):
        return []
    text = (msg.text if hasattr(msg, "text") else str(msg.content)) or ""
    # ngưỡng ("dưới 150.000đ", "tiết kiệm 20.000đ") không phải giá của một sản phẩm -> không đối chiếu với output tool
    claimed = {int(re.sub(r"[.,]", "", m.group(1))) for m in PRICE_NUMBER.finditer(text)
               if not NOT_ITS_PRICE.search(text[max(0, m.start() - 25):m.start()])}
    if not claimed:
        return []
    known = _tool_numbers_this_turn(request.messages)
    if not known:
        return []
    # số tiền khách tự nêu ở BẤT KỲ lượt nào của hội thoại ("dưới 300k" rồi hỏi tiếp "còn loại nào khác") -> không phải bịa
    for m in request.messages:
        if m.type == "human":
            ht = m.text if hasattr(m, "text") else str(m.content)
            known |= {int(x) for x in re.findall(r"\d{4,9}", re.sub(r"(?<=\d)[.,](?=\d)", "", ht))}
            known |= money_amounts(ht) | (set(parse_price_constraints(ht).values()) - {None})
    return [f"{p:,}".replace(",", ".") + "đ" for p in sorted(claimed - known)]


@wrap_model_call
def grounding_guard(request: ModelRequest, handler: Callable[[ModelRequest], ModelResponse]) -> ModelResponse:
    """Lớp bảo vệ tất định quanh mỗi lượt gọi model (tối đa 2 lần sinh lại):
    (1) rỗng / token rác / lộ schema tool / lạc tiếng Anh      -> gọi lại nguyên prompt
    (2) nêu sản phẩm-giá hoặc kết luận 'không có' mà chưa tool nào có dữ liệu -> nhắc gọi tool; vẫn bịa -> ÉP tool call;
        nêu khung giờ trống mà chưa tra lịch -> nhắc gọi find_consultation_slots
    (3) nói 'không có' dù tool có N sản phẩm / giá vượt ngân sách / giá của sản phẩm khác / giá không khớp output tool -> yêu cầu sửa
    (4) câu đã có tiêu chí mà chỉ hỏi lại, chưa tìm -> nhắc tìm và gợi ý trước; vẫn chỉ hỏi lại -> ÉP tool call
    (5) tự cam kết chính sách cửa hàng (chính hãng 100 %, số ngày giao, hoá đơn...) mà dữ liệu không có -> yêu cầu bỏ, mời hỏi CSKH
    (6) gộp nhiều sản phẩm trên một dòng với tên viết gọn -> yêu cầu mỗi sản phẩm một dòng, tên đầy đủ"""
    def _problem(last):
        if _looks_bad(last):
            return "bad", None
        if _dangling_list(last):
            return "dangling", DANGLING_NUDGE
        if _ungrounded_product_claim(last, request):
            return "ungrounded", GROUNDING_NUDGE
        if _ungrounded_slots(last, request):
            return "ungrounded_slots", SLOT_NUDGE
        if _asks_back_instead_of_search(last, request):
            return "asks_back", ASK_BACK_NUDGE
        if _too_few_suggestions(last, request):
            return "too_few", FEW_NUDGE
        if (said := _invented_policy(last, request)):
            return "invented_policy", POLICY_NUDGE.format(said=said)
        if _grouped_short_names(last):
            return "short_names", SHORT_NAMES_NUDGE
        if (n := _denies_tool_results(last, request)):
            return "denies", (f"Tool trong lượt này ĐÃ trả về {n} sản phẩm. Không được nói 'không có'. Hãy trình bày các sản phẩm đó "
                              f"(tên đầy đủ, giá sale_price, lý do hợp), nếu chúng không khớp hoàn toàn tiêu chí thì nói rõ điểm khác.")
        if (over := _over_budget(last, request)):
            return "over", (f"Khách đặt giới hạn giá nhưng câu trả lời nêu sản phẩm giá {', '.join(over)} VƯỢT giới hạn. "
                            f"Hãy gọi lại tool với max_price đúng bằng giới hạn khách nói (không dùng price_segment) và chỉ nêu sản phẩm trong ngân sách; "
                            f"nếu không có thì nói rõ là không có.")
        if (swapped := _swapped_prices(last, request)):
            return "swapped_price", (f"Các mức giá {', '.join(swapped)} trong câu trả lời là giá của MỘT SẢN PHẨM KHÁC trong kết quả tool, "
                                     f"không phải của sản phẩm đứng cùng dòng. Hãy viết lại, ghi đúng giá của từng sản phẩm theo kết "
                                     f"quả tool.")
        if (wrong := _wrong_prices(last, request)):
            return "wrong_price", (f"Các mức giá {', '.join(wrong)} KHÔNG có trong dữ liệu tool trả về. Hãy viết lại câu trả lời, "
                                   f"chép chính xác giá từ kết quả tool — sale_price của sản phẩm hoặc giá của đúng phân loại "
                                   f"(ví dụ 21000 -> 21.000đ), không làm tròn hay suy đoán.")
        return None, None

    with stage("model"):
        response = handler(request)
    for attempt in (1, 2):
        last = response.result[-1] if response.result else None
        kind, nudge = _problem(last) if last is not None else (None, None)
        if kind is None:
            return response
        log.info(f"🛡️  {kind} — sinh lại lần {attempt}")
        regenerations[kind] += 1
        with stage("guard_rewrite"):
            response = handler(request if kind == "bad" else request.override(messages=[*request.messages, SystemMessage(nudge)]))
    last = response.result[-1] if response.result else None
    if (last is not None and (_ungrounded_product_claim(last, request) or _asks_back_instead_of_search(last, request))
            and (forced := _forced_tool_call(request)) is not None):
        log.info("🛡️  Model vẫn không gọi tool sau 2 lần nhắc — ép gọi search_products_semantic")
        return ModelResponse(result=[forced])
    return response
