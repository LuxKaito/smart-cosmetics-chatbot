"""Tool cá nhân hoá — đọc `customer_id` từ context của phiên đăng nhập (`ToolRuntime[CustomerContext]`).

LLM không thấy tham số `runtime` trong schema nên không có cách nào truyền mã khách khác. Khách vãng lai nhận thông báo
"cần đăng nhập"; khách mới (đã đăng nhập nhưng chưa mua) nhận `has_history=false` + gợi ý hỏi thêm nhu cầu.
"""
from datetime import datetime, timedelta

from langchain.tools import ToolRuntime, tool

from chatbot.agent.context import CustomerContext
from chatbot.agent.tools._notes import add_details, fetch_extras, use_from_price
from chatbot.agent.tools._shared import NO_HISTORY, NOT_LOGGED_IN, _cid, _json, _last_user_text
from chatbot.core.config import get_settings
from chatbot.knowledge.client import get_graph
from chatbot.knowledge.cypher.personal import (
    ANCHOR_BY_NAME,
    ANCHOR_RECENT,
    COMPLEMENTARY_PRODUCTS,
    MY_PROFILE,
    MY_PURCHASES,
    RECOMMEND_FOR_ME,
    ROUTINE_FOR_ME,
)
from chatbot.knowledge.cypher.products import FILTER_PRODUCTS
from chatbot.knowledge.cypher.skin import LATEST_SKIN_TYPE
from chatbot.knowledge.entity_resolution import resolve_entities

# Tool cá nhân hoá (đọc customer_id từ runtime context)

def _with_details(graph, runtime, rows: list[dict], payload: dict, *skin_types: str) -> str:
    """Kết quả gợi ý (`payload` chứa `rows`) kèm `benefit_highlights` của từng sản phẩm."""
    add_details(graph, rows, _last_user_text(runtime))
    return _json(payload)


@tool
def get_my_profile(runtime: ToolRuntime[CustomerContext]) -> str:
    """Hồ sơ mua sắm CỦA KHÁCH ĐANG ĐĂNG NHẬP: hạng thành viên, số sản phẩm đã mua, loại da SUY RA từ lịch sử,
    loại sản phẩm & thương hiệu hay mua (xếp từ hay mua nhất), món hay mua lại, 8 món mua gần nhất. Gọi đầu tiên khi khách hỏi
    "tôi thường mua gì", "da tôi loại gì", hoặc trước khi gợi ý cá nhân hoá.
    """
    cid = _cid(runtime)
    if not cid:
        return NOT_LOGGED_IN
    rows = get_graph().query(MY_PROFILE, params={"customer_id": cid})
    if not rows:
        return NOT_LOGGED_IN
    prof = rows[0]
    if not prof.get("purchased_products"):
        return _json({"customer_id": cid, "name": prof.get("name"), "has_history": False, "note": NO_HISTORY})
    prof["has_history"] = True
    return _json(prof)


@tool
def get_my_purchases(runtime: ToolRuntime[CustomerContext], keyword: str = "", days: int = 0, limit: int = 10) -> str:
    """Danh sách sản phẩm KHÁCH ĐANG ĐĂNG NHẬP đã mua (đơn hoàn thành), mới nhất trước; lọc theo từ khoá
    (tên sản phẩm / loại / thương hiệu) và theo khoảng thời gian. Dùng cho "tôi đã mua X chưa", "tôi mua dầu xả nào rồi",
    "mua gần đây", "3 tháng qua tôi mua gì".

    Args:
        keyword: từ khoá lọc, ví dụ "dầu xả", "Cocoon", "serum". Để trống = tất cả.
        days: chỉ lấy món có lần mua gần nhất trong N ngày qua, khi khách nêu khoảng thời gian:
            "tuần này / 7 ngày" -> 7, "tháng này / 1 tháng" -> 30, "3 tháng" -> 90, "năm nay / 1 năm" -> 365. 0 = mọi lúc.
        limit: số dòng (1-20).
    """
    cid = _cid(runtime)
    if not cid:
        return NOT_LOGGED_IN
    since = (datetime.now(get_settings().booking.tz).date() - timedelta(days=days)) if days > 0 else None
    rows = get_graph().query(MY_PURCHASES, params={"customer_id": cid, "keyword": keyword or None,
                                                   "since": since.isoformat() if since else None, "limit": max(1, min(limit, 20))})
    window = f" từ ngày {since:%d/%m/%Y} tới nay" if since else ""
    if rows:
        return _json({"tu_ngay": f"{since:%d/%m/%Y}", "san_pham": rows}) if since else _json(rows)
    return ("Bạn chưa mua sản phẩm nào" + (f" khớp '{keyword}'" if keyword else "") + window + " (tính các đơn đã hoàn thành).")


@tool
def recommend_for_me(runtime: ToolRuntime[CustomerContext], category: str = "", brand: str = "", favorite_brand: bool = False,
                     max_price: int = 0, limit: int = 4) -> str:
    """GỢI Ý CÁ NHÂN HOÁ cho khách đang đăng nhập dựa trên lịch sử mua: (1) khách có gu giống cũng mua,
    (2) cùng loại / thương hiệu khách đã mua. Tự loại trừ mọi món khách đã mua. Dùng cho "gợi ý sản phẩm tiếp theo",
    "có gì mới hợp gu tôi", "không trùng đồ đã mua", "sản phẩm khác của thương hiệu tôi hay mua".
    Kết quả kèm `ho_so_cua_toi` (loại da suy ra, loại & thương hiệu hay mua — mỗi danh sách xếp từ HAY MUA NHẤT, phần tử đầu là
    thứ khách mua nhiều nhất) nên KHÔNG cần gọi get_my_profile trước.
    Khách chưa có lịch sử -> trả về hướng dẫn hỏi thêm nhu cầu.

    Args:
        category: LOẠI SẢN PHẨM KHÁCH ĐANG HỎI, ví dụ khách hỏi dầu gội -> "Dầu gội", mặt nạ -> "Mặt nạ", nước hoa -> "Nước hoa".
            KHÔNG điền loại khách hay mua trong hồ sơ. Để trống = mọi loại.
        brand: giới hạn thương hiệu khách NÊU TÊN. Để trống = mọi thương hiệu.
        favorite_brand: True khi khách hỏi sản phẩm khác của "thương hiệu tôi hay mua nhất / hãng tôi thích" mà KHÔNG nêu tên hãng;
            tool tự lấy thương hiệu đứng đầu hồ sơ và chỉ gợi ý sản phẩm của hãng đó (trả kèm `thuong_hieu_hay_mua_nhat`).
        max_price: giá tối đa VNĐ (0 = không giới hạn).
        limit: số gợi ý (1-8).
    """
    cid = _cid(runtime)
    if not cid:
        return NOT_LOGGED_IN
    graph = get_graph()
    # Hồ sơ suy ra đi KÈM kết quả để tool tự đủ, model khỏi gọi thêm get_my_profile (tốn một vòng LLM).
    # Chỉ lấy 3 trường dẫn xuất, không kèm danh sách đã mua.
    prof = graph.query(MY_PROFILE, params={"customer_id": cid})
    ctx = {k: prof[0][k] for k in ("inferred_skin_types", "favorite_categories", "favorite_brands")} if prof else {}
    top_brand = ""
    if favorite_brand and not brand and ctx.get("favorite_brands"):
        top_brand = brand = ctx["favorite_brands"][0]
    rows = graph.query(RECOMMEND_FOR_ME, params={"customer_id": cid, "category": category or None, "brand": brand or None,
                                                 "max_price": max_price or None, "limit": max(1, min(limit, 8))})
    if rows:
        payload = {"ho_so_cua_toi": ctx, **({"thuong_hieu_hay_mua_nhat": top_brand} if top_brand else {}), "goi_y": rows}
        return _with_details(graph, runtime, rows, payload, *ctx.get("inferred_skin_types", []))
    has = graph.query("MATCH (c:Customer {id: $cid})-[:PURCHASED]->() RETURN count(*) AS n", params={"cid": cid})[0]["n"]
    if not has:
        return NO_HISTORY
    return ("Lịch sử mua chưa đủ để gợi ý theo tiêu chí này. Hãy dùng filter_products với tiêu chí khách nêu"
            + (f" (category='{category}')" if category else "") + ".")


@tool
def suggest_complementary_products(runtime: ToolRuntime[CustomerContext], product_name: str = "", category: str = "",
                                   max_price: int = 0, limit: int = 4) -> str:
    """Sản phẩm DÙNG KÈM / BƯỚC TIẾP THEO cho một sản phẩm: (1) khách mua sản phẩm đó thường mua kèm gì,
    (2) sản phẩm ở bước routine khác, cùng loại da / cùng thương hiệu. Dùng cho "đang dùng A nên thêm gì",
    "serum này kết hợp kem dưỡng nào", "mua kèm với X". Để trống product_name = lấy các món khách đăng nhập mua gần đây làm mốc.

    Args:
        product_name: tên (một phần) HOẶC LOẠI sản phẩm khách đang dùng ("kem chống nắng", "dầu gội") — tool ưu tiên tìm trong lịch sử mua
            của khách rồi mới tới catalog. Chỉ để trống khi khách nói chung chung "đồ tôi đang dùng".
        category: giới hạn loại cần gợi ý, ví dụ "Kem dưỡng", "Tẩy trang", "Mặt nạ". Để trống = mọi loại.
        max_price: giá tối đa VNĐ (0 = không giới hạn).
        limit: số gợi ý (1-8).
    """
    cid = _cid(runtime)
    graph = get_graph()
    anchors: list[str] = []
    if product_name:
        # 1) ưu tiên sản phẩm KHÁCH ĐÃ MUA khớp tên ("dầu gội tôi mua" -> đúng chai dầu gội của khách)
        if cid:
            anchors = [r["product"] for r in graph.query(MY_PURCHASES, params={"customer_id": cid, "keyword": product_name, "since": None, "limit": 3})]
        # 2) rồi mới tìm toàn catalog theo tên, 3) cuối cùng fuzzy full-text
        if not anchors:
            anchors = [r["product"] for r in graph.query(ANCHOR_BY_NAME, params={"name": product_name})]
        if not anchors:
            hit = resolve_entities(product_name, ["Product"], 1)
            anchors = [hit[0]["value"]] if hit else []
        if not anchors:
            return f"Không tìm thấy sản phẩm '{product_name}' trong hệ thống."
    elif cid:
        anchors = [r["product"] for r in graph.query(ANCHOR_RECENT, params={"customer_id": cid})]
        if not anchors:
            return NO_HISTORY
    else:
        return "Cần tên sản phẩm khách đang dùng (hoặc khách đăng nhập để lấy lịch sử)."
    rows = graph.query(COMPLEMENTARY_PRODUCTS, params={"customer_id": cid, "anchors": anchors, "category": category or None,
                                                       "max_price": max_price or None, "limit": max(1, min(limit, 8))})
    if rows:
        return _with_details(graph, runtime, rows, {"based_on": anchors, "suggestions": rows})
    if category:
        # Khách nêu rõ LOẠI cần mua kèm nhưng đồ thị chưa có dữ liệu mua kèm loại đó
        # -> fallback: sản phẩm cùng loại được đánh giá cao, ưu tiên cùng thương hiệu với sản phẩm neo (vẫn là dữ liệu thật)
        anchor_brands = [r["b"] for r in graph.query(
            "MATCH (a:Product)-[:HAS_BRAND]->(b:Brand) WHERE a.id IN $anchors RETURN DISTINCT b.id AS b", params={"anchors": anchors})]
        fb = []
        hit = resolve_entities(category, ["Category"], 1)      # loại viết sai ("Kem dưỡng tóc") -> loại có thật
        cats = [category] + ([hit[0]["value"]] if hit and hit[0]["value"].lower() != category.lower() else [])
        for cat, brand in [(c, b) for c in cats for b in anchor_brands + [None]]:
            fb = graph.query(FILTER_PRODUCTS, params={
                "category": cat, "category_group": None, "ingredients": None, "skin_type": None, "benefits": None, "only": None, "prefer": None, "free_of": None,
                "brand": brand,
                "origin": None, "price_segment": None, "min_price": None, "max_price": max_price or None, "min_rating": 4.8,
                "sort_by": "rating", "limit": max(1, min(limit, 8)), "exclude": [], "without": []})
            if fb:
                for r in fb:
                    r["reasons"] = [("cùng thương hiệu với sản phẩm bạn đang dùng" if brand else "chưa có dữ liệu mua kèm — gợi ý sản phẩm cùng loại được đánh giá cao")]
                break
        if fb:
            return _with_details(graph, runtime, fb, {"based_on": anchors, "suggestions": fb,
                                                      "note": f"không có dữ liệu mua kèm loại '{category}' — gợi ý theo loại"})
        if hit and hit[0]["value"].lower() != category.lower():
            rows = graph.query(COMPLEMENTARY_PRODUCTS, params={"customer_id": cid, "anchors": anchors, "category": hit[0]["value"],
                                                               "max_price": None, "limit": max(1, min(limit, 8))})
            if rows:
                return _with_details(graph, runtime, rows, {"based_on": anchors, "suggestions": rows,
                                                            "note": f"đã hiểu loại '{category}' là '{hit[0]['value']}'"})
    if max_price and not category:   # chỉ lọc giá quá chặt -> thử lại không lọc giá
        rows = graph.query(COMPLEMENTARY_PRODUCTS, params={"customer_id": cid, "anchors": anchors, "category": None,
                                                           "max_price": None, "limit": max(1, min(limit, 8))})
        if rows:
            return _with_details(graph, runtime, rows, {"based_on": anchors, "suggestions": rows,
                                                        "note": "không có sản phẩm dùng kèm trong mức giá — đây là gợi ý không lọc giá"})
    return _json({"based_on": anchors, "suggestions": [],
                  "note": "Chưa có gợi ý dùng kèm phù hợp — hãy gọi filter_products với category khách cần."})


STEP_KEYWORDS = [  # từ khách hay dùng -> số bước trong RoutineStep
    (1, ["tẩy trang", "micellar", "dầu tẩy trang"]),
    (2, ["sữa rửa mặt", "rửa mặt", "gel rửa mặt", "làm sạch"]),
    (3, ["tẩy tế bào chết", "tẩy da chết", "exfoliat"]),
    (4, ["toner", "nước hoa hồng", "nước cân bằng", "lotion", "xịt khoáng"]),
    (5, ["serum", "tinh chất", "ampoule", "đặc trị", "chấm mụn"]),
    (6, ["kem dưỡng", "dưỡng ẩm", "kem mắt", "moisturizer"]),
    (7, ["chống nắng", "sunscreen", "spf"]),
    (8, ["mặt nạ", "mask"]),
]

def _step_number(text: str) -> int | None:
    low = (text or "").lower()
    for n, kws in STEP_KEYWORDS:
        if any(k in low for k in kws):
            return n
    return None


@tool
def build_my_routine(runtime: ToolRuntime[CustomerContext], skin_type: str = "", max_price_per_item: int = 0, after_step: str = "") -> str:
    """ROUTINE chăm sóc da mặt theo 8 bước (1 tẩy trang → 2 làm sạch → 3 tẩy tế bào chết → 4 cân bằng/toner → 5 đặc trị/serum
    → 6 dưỡng ẩm → 7 chống nắng → 8 mặt nạ). Mỗi bước: món khách đã có (nếu đăng nhập) + 2 gợi ý theo loại da (tham số, hoặc suy ra
    từ lịch sử, hoặc mọi loại da), ưu tiên thương hiệu khách hay mua. Dùng cho "tư vấn routine", "routine tôi thiếu bước nào",
    "bước tiếp theo sau toner/serum".

    Args:
        skin_type: "Da dầu" / "Da khô" / "Da mụn" / "Da nhạy cảm" / "Da thường". Để trống = lấy từ lần SOI DA gần nhất
            (≤ 60 ngày), không có thì suy ra từ lịch sử mua.
        max_price_per_item: giá tối đa mỗi món VNĐ (0 = không giới hạn).
        after_step: bước khách VỪA dùng xong, ví dụ "toner", "serum", "sữa rửa mặt" -> tool chỉ trả về CÁC BƯỚC SAU đó và nói rõ bước kế tiếp.
    """
    cid = _cid(runtime)
    st = None
    if skin_type:
        hit = resolve_entities(skin_type, ["SkinType"], 1)
        st = hit[0]["value"] if hit else None
    source = "khách nêu" if st else None
    if st is None and cid:
        soi = get_graph().query(LATEST_SKIN_TYPE, params={"customer_id": cid})
        if soi:
            st, source = soi[0]["skin_type"], f"lần soi da ngày {soi[0]['date']}"
    graph = get_graph()
    rows = graph.query(ROUTINE_FOR_ME, params={"customer_id": cid, "skin_type": st, "max_price": max_price_per_item or None})
    suggestions = [s for r in rows for s in r.get("suggestions") or []]
    use_from_price(suggestions, fetch_extras(graph, [s["product"] for s in suggestions if s.get("product")]))
    out = {"logged_in": bool(cid), "skin_type_used": rows[0]["skin_type_used"] if rows else None,
           "skin_type_source": source or "lịch sử mua / mặc định"}
    n = _step_number(after_step) if after_step else None
    if n is not None:
        nxt = [r for r in rows if r["step"] > n]
        out.update({"current_step": next((r["routine_step"] for r in rows if r["step"] == n), after_step),
                    "next_step": nxt[0]["routine_step"] if nxt else None,
                    "note": f"Khách vừa dùng bước {n} -> BƯỚC TIẾP THEO là bước {n + 1}: {nxt[0]['routine_step'] if nxt else '(hết routine)'}. Chỉ gợi ý các bước sau đây theo thứ tự.",
                    "steps": nxt})
    else:
        out["steps"] = rows
    return _json(out)
