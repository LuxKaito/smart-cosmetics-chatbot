"""Tool sản phẩm — đọc knowledge graph bằng template Cypher cố định và retriever hybrid; khách nào cũng dùng được."""
import re

from langchain.tools import ToolRuntime, tool

from chatbot.agent.context import CustomerContext
from chatbot.agent.tools._notes import add_details, benefit_highlights, fetch_extras
from chatbot.agent.tools._shared import _json, _last_user_text
from chatbot.knowledge.client import get_embeddings, get_graph, get_vector_store
from chatbot.knowledge.cypher.products import FILTER_PRODUCTS, PRODUCT_PROFILE, SIMILAR_PRODUCTS
from chatbot.knowledge.entity_resolution import _words, product_names_like, resolve_entities
from chatbot.knowledge.retriever import products_mentioning, search_within
from chatbot.seeding.enrich import AVOIDABLE, avoidable_for_query, benefit_tags_for_query, narrow_need

# Tool sản phẩm (ai cũng dùng được)

def _shown_products(runtime) -> list[str]:
    """Tên sản phẩm trợ lý ĐÃ giới thiệu trong cuộc trò chuyện: tên có trong kết quả tool và được câu trả lời nhắc tới."""
    from chatbot.chat.cards import mentioned_products

    try:
        msgs = (runtime.state or {}).get("messages") or []
    except Exception:
        return []
    outputs = [str(m.content) for m in msgs if m.type == "tool"]
    answers = "\n".join(m.text for m in msgs if m.type == "ai" and not getattr(m, "tool_calls", None))
    return mentioned_products(outputs, answers, limit=None)


def _allergies(runtime):
    """Dị ứng khách đã báo (ghi nhớ dài hạn) — tool tự loại sản phẩm vi phạm, không phụ thuộc model có nhớ hay không."""
    from chatbot.skin.allergies import load

    try:
        return load(get_graph(), runtime.context.customer_id if runtime and runtime.context else None)
    except Exception:
        return load(None, None)


def _allergy_note(found) -> str:
    parts = ([f"thành phần {', '.join(found.ingredients + found.flags)}"] if found.ingredients or found.flags else []) + (
        [", ".join(found.product_names)] if found.product_names else [])
    return f"(đã loại sản phẩm có {' và '.join(parts)} vì khách từng báo dị ứng — nói rõ điều này với khách)\n" if parts else ""


def _content_words(text: str) -> set[str]:
    return {w for w in re.findall(r"\w+", text.lower()) if len(w) > 2}


# Khách hỏi về sẹo: mỹ phẩm không làm đầy sẹo lõm (theo các bệnh viện da liễu) -> tool nhắc trợ lý nói rõ giới hạn này
SCAR_QUERY = re.compile(r"sẹo|\bseo (?:ro|lom|loi|mun|tham)\b", re.IGNORECASE)
SCAR_NOTE = ("(về SẸO: sản phẩm chỉ HỖ TRỢ làm mờ thâm và sẹo nông; sẹo lõm / sẹo rỗ / sẹo lồi không đầy lại được bằng mỹ phẩm — nói rõ "
             "điều này với khách và khuyên gặp bác sĩ da liễu nếu muốn điều trị sẹo)")


# Câu hỏi ROUTINE ("buổi sáng / tối nên dùng gì", "routine", "các bước") không nêu loại sản phẩm: tìm theo nghĩa trên cả kho ra sản
# phẩm lạc đề -> chỉ model sang đúng tool routine
# chỉ cụm chắc chắn là hỏi routine: "nên dùng gì" chung chung là câu tả tình trạng da (cần đúng tool này), "công dụng gì" bỏ dấu
# cũng chứa "dung gi"
ROUTINE_ASK = re.compile(r"\bbuoi (sang|toi|trua|dem)\b|\broutine\b|chu trinh|skin ?care|cac buoc|\bbuoc nao\b")
ROUTINE_REDIRECT = ("Câu này hỏi ROUTINE, không mô tả một loại sản phẩm nên tìm theo nghĩa không ra kết quả đúng — KHÔNG trả lời từ tool "
                    "này. {who}Trình bày routine theo buổi khách hỏi, tên sản phẩm nguyên văn kèm giá từ tool đó.")


def _routine_redirect(text: str, runtime) -> str | None:
    from chatbot.agent.middleware._shared import _norm
    from chatbot.agent.middleware.personalize_prompt import mentions_category  # import trong hàm: tránh import vòng

    if not ROUTINE_ASK.search(_norm(text)) or mentions_category(text):
        return None
    logged_in = bool(getattr(getattr(runtime, "context", None), "customer_id", None))
    who = ("Khách đã đăng nhập: gọi get_my_skin_profile (routine đã lưu theo kết quả soi da, nếu có); chưa soi da thì gọi "
           "build_my_routine. " if logged_in else "Gọi build_my_routine (thêm skin_type nếu khách đã nói loại da). ")
    return ROUTINE_REDIRECT.format(who=who)


@tool
def search_products_semantic(query: str, runtime: ToolRuntime[CustomerContext], k: int = 5, exclude_shown: bool = False) -> str:
    """Tìm sản phẩm theo NGỮ NGHĨA khi khách mô tả tình trạng da/tóc/nhu cầu bằng lời tự nhiên, không có tiêu chí lọc rõ.
    Kết quả kèm thương hiệu, loại da, thành phần, công dụng, số khách đã mua.

    Args:
        query: CHÉP NGUYÊN VĂN phần mô tả nhu cầu / tình trạng trong câu khách vừa nói. Không tự nghĩ ra mô tả khác.
        k: số sản phẩm trả về (1-8).
        exclude_shown: True khi khách hỏi THÊM / sản phẩm KHÁC / còn gì nữa — bỏ các sản phẩm đã giới thiệu trong cuộc trò chuyện.
    """
    user_text = _last_user_text(runtime)
    # Model nhỏ hay "bịa" query (chép ví dụ, đổi chủ đề) -> nếu query không chung từ nào với câu khách thì dùng câu khách
    if user_text and not (_content_words(query) & _content_words(user_text)):
        query = user_text
    if redirect := _routine_redirect(user_text or query, runtime):
        return redirect
    k = max(1, min(k, 8))
    # Lấy dư gấp 4 rồi bỏ hàng hết: ~30% catalog hết hàng nhưng có cụm sản phẩm hết hơn nửa, không đẩy cho khách món không mua được
    shown = set(_shown_products(runtime)) if exclude_shown else set()
    allergy = _allergies(runtime)
    avoid = {x.lower() for x in allergy.ingredients}
    skip = shown | set(allergy.product_names)
    flags = set(allergy.flags)             # nhóm thành phần khách dị ứng: chỉ giữ sản phẩm CÓ bảng thành phần và không chứa nhóm đó
    pool = k * (8 if flags else 4) + len(skip) + (k if avoid else 0)

    def usable(found) -> list:
        return [(d, s) for d, s in found if d.metadata.get("in_stock", True) and d.metadata.get("product") not in skip
                and not avoid & {str(i).lower() for i in d.metadata.get("ingredients") or []}
                and (not flags or (d.metadata.get("contains") is not None and not flags & set(d.metadata["contains"])))][:k]

    # Nhu cầu hẹp (nám, mụn ẩn...): tìm theo nghĩa trên cả kho hiếm khi đưa đúng sản phẩm lên đầu -> xếp trong các sản phẩm có nêu nó
    need = narrow_need(query)
    docs = usable(search_within(get_graph(), get_embeddings(), query, need, benefit_tags_for_query(need[0]), pool)) if need else []
    narrow = f"(chỉ gồm sản phẩm có nêu '{need[0]}' trong tên / mô tả)\n" if docs else ""
    docs = docs or usable(get_vector_store().similarity_search_with_score(query, k=pool))
    scar = SCAR_NOTE + "\n" if SCAR_QUERY.search(f"{query} {user_text}") else ""
    extras = fetch_extras(get_graph(), [d.metadata.get("product") for d, _ in docs])
    blocks = [f"[score={s:.3f}]\n{_with_benefit_line(_related_line(d.page_content, allergy), extras.get(d.metadata.get('product')), user_text or query)[:900]}"
              for d, s in docs]
    return (f"(truy vấn: {query})\n" + narrow + scar + _allergy_note(allergy) + "\n"
            + ("\n\n---\n\n".join(blocks) or "Không tìm thấy."))


HIGHLIGHT_LINE = re.compile(r"\nĐiểm nổi bật:[^\n]*")
PRICE_LINE = re.compile(r"\nGiá bán: \d+đ")
RELATED_LINE = re.compile(r"\nSản phẩm liên quan \(dùng chung thành phần\):[^\n]*")


def _related_line(text: str, allergy) -> str:
    """Dòng "sản phẩm liên quan" của graph expansion chưa qua bộ lọc dị ứng: khách có dị ứng thì bỏ cả dòng."""
    return RELATED_LINE.sub("", text) if allergy else text


def _with_benefit_line(text: str, extra: dict | None, wanted: str) -> str:
    """Văn bản sản phẩm của tìm kiếm ngữ nghĩa: dòng "Điểm nổi bật" thay bằng `benefit_highlights` (ý công dụng đã chọn); sản phẩm
    nhiều phân loại ghi giá "từ" = giá thấp nhất của các phân loại đang bán (giá trong văn bản là của phân loại làm nguồn giá)."""
    picked = benefit_highlights(extra["highlights"], extra["product"], extra["benefits"], wanted) if extra else []
    if extra and extra.get("min_price"):
        text = PRICE_LINE.sub(f"\nGiá bán: từ {extra['min_price']}đ", text)
    return HIGHLIGHT_LINE.sub(f"\nbenefit_highlights: {'; '.join(picked)}" if picked else "", text)


@tool
def resolve_product_entities(term: str, entity_type: str = "") -> str:
    """Chuẩn hoá cách viết của khách thành tên thực thể SẢN PHẨM có thật trong hệ thống
    ("niacinamit" -> "Niacinamide", "laroche" -> "La Roche-Posay", "cerave sạch sâu" -> tên sản phẩm đầy đủ).
    Gọi trước filter_products / get_product_details khi không chắc cách viết.

    Args:
        term: cụm từ khách gõ.
        entity_type: một trong Product / Brand / Ingredient / SkinType / Benefit / Category / Origin. Để trống nếu không rõ.
    """
    labels = [entity_type] if entity_type else None
    return _json(resolve_entities(term, labels=labels, limit=5)) or "[]"


# Quy cách khách nêu ("hộp 10 miếng", "dưới 150ml") so với dung tích và tên phân loại của sản phẩm.
SIZE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(ml|g|gr|gram|miếng|mieng|viên|vien)(?!\w)", re.IGNORECASE)
SIZE_UNIT = {"gr": "g", "gram": "g", "mieng": "miếng", "vien": "viên"}
# Sản phẩm tóc không gắn loại da: "tóc / da đầu dầu" là công dụng kiềm dầu, "khô" là dưỡng ẩm.
HAIR = re.compile(r"gội|xả|tóc|ủ", re.IGNORECASE)
NO_INGREDIENT_LIST = "không rõ — nguồn không có bảng thành phần đầy đủ của sản phẩm này, không kết luận được có hay không"
# Khách hỏi "combo / bộ / set": hai loại riêng trong kho, model hay truyền "Dầu gội, Dầu xả" hoặc một tên loại tự đặt
SET_WORDS = re.compile(r"\b(combo|bộ|set|bo)\b", re.IGNORECASE)


def _set_category(category: str, user_text: str) -> str:
    """Loại "Bộ gội xả" / "Bộ / Combo nhiều loại" khi khách hỏi combo, bộ sản phẩm, set; không thì giữ nguyên `category`."""
    if not SET_WORDS.search(f"{category} {user_text}") or re.search(r"bộ (lọc|nhớ|môn|phận)", user_text, re.IGNORECASE):
        return category
    return "Bộ gội xả" if re.search(r"gội|xả|goi|xa\b", f"{category} {user_text}", re.IGNORECASE) else "Bộ / Combo nhiều loại"
HAIR_SKIN_BENEFIT = {"dầu": "kiềm dầu", "khô": "dưỡng ẩm", "nhạy cảm": "làm dịu"}
# Khách gõ tên thiếu / không dấu / sai chính tả: tool tra theo tên gần nhất và nói rõ để model dùng đúng tên đầy đủ
NEAREST_NAME_NOTE = ("(kho không có sản phẩm tên đúng nguyên văn '{asked}'; dưới đây là sản phẩm có tên gần nhất — dùng TÊN ĐẦY ĐỦ "
                     "trong kết quả; nếu có hơn một sản phẩm thì hỏi khách muốn cái nào)")
MIN_CHOICES = 3          # ít hơn chừng này món khớp đủ tiêu chí thì bổ sung cùng loại (có ghi chú) để khách có lựa chọn


def _sizes(text: str) -> set[tuple[float, str]]:
    return {(float(n.replace(",", ".")), SIZE_UNIT.get(u.lower(), u.lower())) for n, u in SIZE.findall(text or "")}


def _fits_size(row: dict, size: str, max_volume: int) -> bool:
    have = _sizes(f"{row.get('volume') or ''} | {row.get('variant_names') or ''}")
    if size and not _sizes(size) <= have:
        return False
    return not max_volume or any(u in ("ml", "g") and n <= max_volume for n, u in have)


@tool
def filter_products(
    category: str = "",
    ingredients: list[str] = [],
    without: list[str] = [],
    skin_type: str = "",
    benefit: str = "",
    brand: str = "",
    origin: str = "",
    price_segment: str = "",
    min_price: int = 0,
    max_price: int = 0,
    min_rating: float = 0.0,
    size: str = "",
    max_volume: int = 0,
    category_group: str = "",
    sort_by: str = "rating",
    limit: int = 4,
    exclude_shown: bool = False,
    runtime: ToolRuntime[CustomerContext] = None,
) -> str:
    """Lọc sản phẩm theo tiêu chí CÓ CẤU TRÚC khi khách nêu rõ điều kiện (loại sản phẩm, thành phần, loại da,
    công dụng, thương hiệu, xuất xứ, khoảng giá, đánh giá). Bỏ trống tham số nào thì tiêu chí đó không áp dụng.
    Câu "bán chạy / nhiều người mua nhất" -> sort_by="buyers" (cột `buyers` = số khách đã mua).
    Câu "chăm sóc da mặt / trang điểm / chăm sóc tóc / cơ thể" chung chung (không nêu loại) -> dùng category_group.

    Args:
        category: LOẠI sản phẩm khách muốn — "Serum", "Kem chống nắng", "Sữa rửa mặt", "Mặt nạ", "Dầu gội", "Son kem"... (tiêu chí quan
            trọng nhất). Khách hỏi combo / bộ sản phẩm / set: "Bộ gội xả" (gội + xả) hoặc "Bộ / Combo nhiều loại".
        ingredients: thành phần bắt buộc có, ví dụ ["Niacinamide"].
        without: thành phần khách KHÔNG muốn có ("không chứa ...", "không ..."): "cồn", "hương liệu", "paraben", "sulfate",
            "silicone", "dầu khoáng", hoặc tên một hoạt chất như "Retinol".
        skin_type: "Da dầu", "Da khô", "Da mụn", "Da nhạy cảm", "Da thường".
        benefit: công dụng khách nêu — BẮT BUỘC điền khi khách nói tới, viết ngắn như khách nói ("gàu", "rụng tóc", "thâm", "cấp ẩm",
            "kiềm dầu", "làm dịu", "trắng răng", "chống nước", "lâu trôi"); tool tự đổi sang nhãn công dụng chuẩn của kho.
        brand: thương hiệu.
        origin: xuất xứ, ví dụ "Hàn Quốc", "Việt Nam", "Pháp".
        price_segment: chính xác "Giá rẻ" / "Tầm trung" / "Giá cao" — một phần ba rẻ nhất / giữa / đắt nhất của chính catalog
            (chỉ dùng khi khách nói "giá rẻ / tầm trung / cao cấp"; khách nêu số tiền thì dùng min_price / max_price).
        min_price: giá tối thiểu (VNĐ). max_price: giá tối đa (VNĐ). min_rating: đánh giá tối thiểu (0-5).
        size: quy cách khách nêu, ví dụ "10 miếng", "30ml" (khớp dung tích hoặc tên phân loại).
        max_volume: dung tích tối đa (ml hoặc g) khi khách nói "dưới 150ml" -> 150. Số ml / g / miếng KHÔNG phải giá.
        category_group: ngành hàng: "Chăm Sóc Da Mặt" / "Trang Điểm" / "Chăm Sóc Tóc Và Da Đầu" / "Chăm Sóc Cơ Thể" / "Chăm Sóc Cá Nhân".
        sort_by: "rating" (mặc định) | "buyers" (nhiều khách mua nhất) | "price_asc" (rẻ nhất).
        limit: số kết quả (1-10).
        exclude_shown: True khi khách hỏi THÊM / sản phẩm KHÁC / còn gì nữa — bỏ các sản phẩm đã giới thiệu trong cuộc trò chuyện
            (giữ nguyên các tiêu chí lọc như lượt trước).
    """
    user_text = _last_user_text(runtime)
    category = _set_category(category, user_text)
    params = {
        "category": category or None, "category_group": category_group or None, "ingredients": ingredients or None,
        "skin_type": skin_type or None, "benefits": None, "only": None, "prefer": None, "brand": brand or None, "origin": origin or None,
        "price_segment": price_segment or None, "min_price": min_price or None, "max_price": max_price or None,
        "min_rating": min_rating or None, "sort_by": sort_by if sort_by in ("rating", "buyers", "price_asc") else "rating",
        "limit": max(1, min(limit, 10)),
        "exclude": _shown_products(runtime) if exclude_shown else [],
    }
    allergy = _allergies(runtime)
    params["exclude"] = params["exclude"] + allergy.product_names
    free_of = list(dict.fromkeys(allergy.flags + [tag for word in without if (tag := avoidable_for_query(word))]))
    params["without"] = allergy.ingredients + [word for word in without if not avoidable_for_query(word)]
    params["free_of"] = free_of or None
    note = FREE_OF_NOTE.format(tags=", ".join(free_of)) if free_of else ""
    if skin_type and HAIR.search(f"{category} {category_group}"):
        kw = next((b for k, b in HAIR_SKIN_BENEFIT.items() if k in skin_type.lower()), None)
        params["skin_type"] = None
        if kw and not benefit:
            benefit = kw
            note = f"(sản phẩm tóc không ghi loại da: '{skin_type}' được hiểu là công dụng '{kw}')"
    if benefit:
        # Đồ thị chỉ có nhãn công dụng CHUẨN (Dưỡng ẩm, Mờ thâm, Kiềm dầu...): đổi cách khách gọi sang nhãn rồi lọc đúng nhãn
        tags = benefit_tags_for_query(benefit)
        if "Mờ thâm" in tags and SCAR_QUERY.search(user_text):       # khách hỏi sẹo, model rút gọn thành "thâm": vẫn lọc theo nhãn sẹo
            tags = list(dict.fromkeys("Mờ sẹo" if t == "Mờ thâm" else t for t in tags))
        params["benefits"] = tags or None
        if not params["benefits"]:
            note = f"(kho chưa có nhãn công dụng ứng với '{benefit}' — kết quả KHÔNG lọc theo công dụng này; hãy nói rõ với khách)"
    else:
        # Model hay bỏ sót công dụng khi câu còn nêu giá / cách xếp ("toner cấp ẩm dưới 200k"): sản phẩm mang nhãn ứng với lời
        # khách được xếp trước, không lọc — nhận nhầm cũng không làm mất kết quả
        params["prefer"] = benefit_tags_for_query(user_text) or None
    if params["skin_type"]:   # "Tóc hư tổn" không phải loại da -> bỏ tiêu chí này thay vì trả rỗng
        hit = resolve_entities(skin_type, ["SkinType"], 1)
        if not hit:
            params["skin_type"] = None
            note = f"(bỏ qua skin_type='{skin_type}' vì không phải loại da trong hệ thống)"
    graph = get_graph()

    def run(p: dict) -> list[dict]:
        if not (size or max_volume):
            return [_from_price(r) for r in graph.query(FILTER_PRODUCTS, params=p)]
        rows = graph.query(FILTER_PRODUCTS, params={**p, "limit": 300})     # quy cách lọc sau truy vấn
        return [_from_price(r) for r in rows if _fits_size(r, size, max_volume)][:p["limit"]]

    rows = []
    need = narrow_need(benefit)
    # Model không truyền công dụng, hoặc chỉ truyền nhãn rộng ("thâm" khi khách hỏi "quầng thâm"): lấy nhu cầu hẹp trong câu khách
    stated = None if need else narrow_need(user_text)
    from_text = bool(stated) and (not benefit or bool(set(benefit_tags_for_query(stated[0])) & set(params["benefits"] or [])))
    if from_text:
        need = stated
    said = need[0] if need else benefit
    mentioning = products_mentioning(graph, need or (benefit,)) if need or (benefit and not params["benefits"]) else []
    if mentioning:
        # Nhu cầu hẹp trong một nhãn rộng, hoặc công dụng chưa có nhãn: chỉ lấy sản phẩm có nêu đúng cụm từ (nhãn tương ứng đứng
        # trước). Model đã truyền đúng công dụng đó mà không có hàng thì nới loại da, rồi loại sản phẩm (model hay đoán lệch loại:
        # "Serum" cho mụn lưng). Nhu cầu lấy từ câu khách thì không nới gì: "hay nổi mụn ẩn, tư vấn kem chống nắng" vẫn là kem chống nắng.
        narrow = {**params, "only": mentioning, "benefits": None, "prefer": params["benefits"] or params["prefer"]}
        steps = [({}, "")]
        if not from_text and params["skin_type"]:
            steps.append(({"skin_type": None}, f"; đã bỏ lọc loại da '{skin_type}'"))
        if not from_text and category:
            steps.append(({"skin_type": None, "category": None}, f"; không có '{category}' nào nêu '{said}' nên đã bỏ lọc loại sản phẩm"))
        for relaxed, why in steps:
            if rows := run({**narrow, **relaxed}):
                params = {**narrow, **relaxed}
                category = category if params["category"] else ""
                note = ((FREE_OF_NOTE.format(tags=", ".join(free_of)) if free_of else "")
                        + f"(chỉ gồm sản phẩm có nêu '{said}' trong tên / mô tả{why}{' — hãy nói rõ với khách' if why else ''})")
                break
    rows = rows or run(params)
    if not rows and params["skin_type"] and (category or benefit):
        # loại da là tiêu chí phụ: nới nó TRƯỚC khi đụng tới loại sản phẩm khách hỏi
        rows = run({**params, "skin_type": None})
        note = (f"(không có sản phẩm ghi hợp đúng '{skin_type}' — kết quả đã bỏ lọc loại da, giữ loại sản phẩm và các tiêu chí còn "
                f"lại; hãy nói rõ với khách)")
    if not rows and category:
        # "Kem trị mụn" không phải tên loại thật -> grounding sang Category có thật ("Trị mụn / Miếng dán mụn")
        hit = resolve_entities(category, ["Category"], 1)
        if hit and hit[0]["value"].lower() != category.lower():
            rows = run({**params, "category": hit[0]["value"]})
            note = f"(đã hiểu loại '{category}' là '{hit[0]['value']}')"
        if not rows and params["benefits"]:
            # loại sản phẩm quan trọng hơn công dụng: hết sản phẩm đúng công dụng (vd. đã giới thiệu hết) thì vẫn giữ đúng loại
            rows = run({**params, "benefits": None})
            note = f"(không còn '{category}' có công dụng '{benefit}' — kết quả giữ loại, bỏ lọc công dụng; hãy nói rõ với khách)"
        if not rows and (ingredients or benefit or brand):
            rows = run({**params, "category": None})
            note = f"(không có loại '{category}' khớp — kết quả bỏ lọc loại, giữ các tiêu chí còn lại; hãy nói rõ với khách)"
    if not rows and price_segment and not max_price:
        rows = run({**params, "price_segment": None})
        note = f"(không có hàng ở phân khúc '{price_segment}' — đây là kết quả bỏ lọc phân khúc, hãy nói rõ với khách)"
    wanted = params["limit"] if exclude_shown else min(MIN_CHOICES, params["limit"])
    if category and 0 < len(rows) < wanted:
        # tiêu chí chặt chỉ ra 1-2 món (hoặc khách xin THÊM mà sắp hết): bổ sung cùng LOẠI, nới loại da rồi tới công dụng — giá,
        # hãng, thành phần, quy cách giữ nguyên — để khách vẫn có lựa chọn và biết món nào khớp đủ
        have = {r["product"] for r in rows}
        strict = len(rows)
        for relaxed in ({"skin_type": None}, {"skin_type": None, "benefits": None}):
            for r in run({**params, **relaxed}):
                if r["product"] not in have and len(rows) < wanted:
                    rows.append(r)
                    have.add(r["product"])
        if len(rows) > strict:
            note += (f" ({strict} món đầu khớp đủ tiêu chí; các món sau là '{category}' khác đã nới loại da / công dụng — hãy nói "
                     f"rõ với khách món nào khớp đủ)")
    note = _allergy_note(allergy) + note.strip()
    if "Mờ sẹo" in (params["benefits"] or []) or SCAR_QUERY.search(user_text):
        note = f"{note} {SCAR_NOTE}".strip()
    if any(r.get("from_price") for r in rows):
        note = f"{note} {FROM_PRICE_NOTE}".strip()
    if origin and rows:                                  # lọc xuất xứ không bao giờ bị nới: mọi dòng đều đúng xuất xứ khách hỏi
        note = f"{note} (mọi sản phẩm dưới đây có xuất xứ {origin})".strip()
    if rows:
        add_details(graph, rows, f"{user_text} {benefit}")
        return (note + "\n" if note else "") + _json(rows)
    return "Không có sản phẩm nào khớp tiêu chí. Hãy nới lỏng điều kiện hoặc hỏi lại khách."


FREE_OF_NOTE = ("(chỉ gồm sản phẩm CÓ bảng thành phần đầy đủ và không chứa: {tags}; \"cồn\" là cồn khô như Alcohol, Alcohol Denat., "
                "Ethanol — cồn béo như Cetyl Alcohol là chất làm mềm, không tính) ")
FROM_PRICE_NOTE = ("(dòng có from_price: sale_price là giá phân loại RẺ NHẤT trong variant_names, không phải giá của dung tích ở "
                   "volume — viết \"từ X\"; giá từng phân loại: get_product_details)")


def _from_price(row: dict) -> dict:
    """Sản phẩm nhiều phân loại: `sale_price` thành giá thấp nhất của các phân loại đang bán (`min_price`; giá ở cấp sản phẩm là
    của phân loại làm nguồn giá) -> giữ tên các phân loại (cắt gọn) và đánh dấu `from_price`; sản phẩm một phân loại bỏ
    `variant_names` cho đỡ token."""
    names = row.get("variant_names") or ""
    rest = {k: v for k, v in row.items() if k not in ("variant_names", "min_price")}
    if "|" not in names:
        return rest
    return {**rest, "sale_price": row.get("min_price") or row.get("sale_price"), "variant_names": names[:80], "from_price": True}


def _price_on_its_variant(attrs: dict) -> None:
    """Sản phẩm nhiều phân loại: giá gốc ở cấp sản phẩm là của MỘT phân loại, để lại thì model ghép nhầm sang phân loại khác.
    Mỗi dòng `variants` đã mang giá bán + giá gốc của chính nó -> bỏ giá gốc ở cấp sản phẩm."""
    if len(attrs.get("variants") or []) >= 2:
        attrs.pop("original_price", None)


@tool
def get_product_details(name: str, runtime: ToolRuntime[CustomerContext] = None) -> str:
    """Chi tiết một sản phẩm: giá gốc/giá bán, dung tích, đánh giá, loại da phù hợp, thành phần, công dụng,
    hướng dẫn sử dụng, số khách đã mua, còn hàng hay không (`in_stock`), từng màu / phân loại kèm giá và tình trạng
    (`variants`). `contains` / `free_of`: các nhóm thành phần hay bị tránh (Cồn, Hương liệu, Paraben, Sulfate, Silicone, Dầu khoáng)
    mà sản phẩm CÓ / KHÔNG có theo bảng thành phần đầy đủ — khách hỏi "có chứa X không" thì trả lời theo hai danh sách này.
    Dùng khi khách hỏi về một sản phẩm cụ thể, hỏi màu / phân loại, hoặc cần so sánh (gọi nhiều lần).

    Args:
        name: tên (hoặc một phần tên) sản phẩm, hoặc mã SP000123.
    """
    rows = get_graph().query(PRODUCT_PROFILE, params={"name": name, "limit": 2})
    note = ""
    if not rows and (names := _closest_to_customer(product_names_like(name, limit=8), _last_user_text(runtime))[:2]):
        rows = [r for n in names for r in get_graph().query(PRODUCT_PROFILE, params={"name": n, "limit": 1})]
        note = NEAREST_NAME_NOTE.format(asked=name) + "\n"
    for r in rows:   # cắt HDSD dài để model nhỏ không "lạc"
        attrs = r.get("attributes") or {}
        if attrs.get("contains") is None:
            attrs["contains"] = attrs["free_of"] = NO_INGREDIENT_LIST
        else:
            attrs["free_of"] = [tag for tag, *_ in AVOIDABLE if tag not in attrs["contains"]]
        r["origin"] = r.get("origin") or "chưa có thông tin"
        if attrs.get("usage_instructions"):
            attrs["usage_instructions"] = attrs["usage_instructions"][:400]
        _price_on_its_variant(attrs)
        # hỏi riêng một sản phẩm: đủ mọi ý công dụng
        picked = benefit_highlights(attrs.pop("highlights", None) or [], r["product"], r.get("benefits") or [],
                                    _last_user_text(runtime), limit=None)
        if picked:
            attrs["benefit_highlights"] = picked
    return note + _json(rows) if rows else f"Không tìm thấy sản phẩm chứa '{name}'. Thử resolve_product_entities(entity_type='Product')."


def _closest_to_customer(names: list[str], user_text: str) -> list[str]:
    """Ứng viên tên gần nhất xếp lại theo số chữ (không dấu) chung với CÂU CỦA KHÁCH: model hay rút gọn tên khi gọi tool
    ("toner cocoon" cho "toner cocoon hau giang") nên chữ phân biệt chỉ còn trong câu khách gõ. Hoà thì giữ thứ tự dò mờ."""
    asked = {w for w in _words(user_text) if len(w) > 2}
    if not asked:
        return names
    return sorted(names, key=lambda n: -len({w for w in _words(n) if len(w) > 2} & asked))


NAMES_CONTAINING = "MATCH (p:Product) WHERE toLower(p.id) CONTAINS toLower($name) RETURN p.id AS product ORDER BY size(p.id) ASC LIMIT 8"


def _reference_name(graph, name: str, user_text: str) -> str:
    """Tên sản phẩm gốc khi vài sản phẩm cùng chứa `name`: lấy cái chung nhiều chữ nhất với câu của khách ("serum md care nmf
    prebiotics" mà model chỉ truyền "MD Care NMF Prebiotics" thì vẫn ra serum, không ra nước tẩy trang cùng dòng)."""
    names = [r["product"] for r in graph.query(NAMES_CONTAINING, params={"name": name})]
    asked = _content_words(user_text)
    return max(names, key=lambda n: len(_content_words(n) & asked), default=name) if asked else name


@tool
def find_similar_products(name: str, limit: int = 4, cheaper: bool = False, runtime: ToolRuntime[CustomerContext] = None) -> str:
    """Sản phẩm TƯƠNG TỰ một sản phẩm cho trước (chung thành phần x3, công dụng x2, loại da x1) — cho câu
    "có gì giống X", "thay thế X", "rẻ hơn X".

    Args:
        name: tên sản phẩm gốc.
        limit: số gợi ý (1-8).
        cheaper: True khi khách muốn RẺ HƠN sản phẩm gốc — chỉ trả sản phẩm có giá bán thấp hơn.
    """
    params = {"name": _reference_name(get_graph(), name, _last_user_text(runtime)), "limit": max(1, min(limit, 8)), "cheaper": cheaper}
    rows = get_graph().query(SIMILAR_PRODUCTS, params=params)
    if not rows and (names := product_names_like(name, limit=1)):
        rows = get_graph().query(SIMILAR_PRODUCTS, params={**params, "name": names[0]})
    if rows:
        # Sản phẩm gốc tách riêng để giá của nó không bị đọc nhầm thành "giá gốc" của gợi ý.
        reference = {"product": rows[0]["reference_product"], "sale_price": rows[0]["reference_price"]}
        similar = [{k: v for k, v in r.items() if k not in ("reference_product", "reference_price")} for r in rows]
        add_details(get_graph(), similar, name)
        return _json({"reference": reference, "similar": similar})
    return f"Không có sản phẩm tương tự '{name}' {'rẻ hơn' if cheaper else ''} trong kho.".replace("  ", " ")
