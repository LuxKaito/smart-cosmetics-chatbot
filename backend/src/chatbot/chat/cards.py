"""Thẻ sản phẩm đi kèm câu trả lời: ảnh, giá, đánh giá, tồn kho và từng phân loại (ảnh + giá riêng).

Chỉ sản phẩm thoả CẢ HAI điều kiện mới thành thẻ: (1) một tool của lượt này đã trả về nó, (2) câu trả lời có nhắc tới nó.
Nhờ vậy thẻ không bao giờ hiện sản phẩm mà trợ lý không nói tới, và không bao giờ hiện sản phẩm không có trong dữ liệu.

Nguồn: Neo4j (giá, đánh giá, lượt bán, còn hàng — đúng số trợ lý vừa đọc) + PostgreSQL qua pool của API (ảnh, link, biến thể).
"""
from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Iterable

MAX_CARDS = 8
_MIN_PARTIAL = 20                    # số ký tự tối thiểu của tên rút gọn / đoạn in đậm để coi là "có nhắc tới"

# Tool trả JSON (đôi khi có dòng ghi chú đứng trước nên không parse cả khối) hoặc văn bản "Sản phẩm: <tên>" (tìm kiếm ngữ nghĩa)
_JSON_NAME = re.compile(r'"(?:product|reference_product|product_name)"\s*:\s*("(?:[^"\\]|\\.)*")')
_TEXT_NAME = re.compile(r"^Sản phẩm:\s*(.+?)\s*$", re.MULTILINE)
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_TRAILING_NOTE = re.compile(r"\s*\([^)]*\)\s*$")          # "(Mẫu Mới)", "(30ml)" ở cuối tên

CARD_QUERY = """
MATCH (p:Product) WHERE p.id IN $names
OPTIONAL MATCH (p)-[:HAS_BRAND]->(b:Brand)
RETURN p.id AS name, p.product_id AS product_id, b.id AS brand, p.volume AS volume,
       p.sale_price AS price, p.original_price AS original_price, p.rating AS rating,
       coalesce(p.sold_count, 0) AS sold_count, coalesce(p.in_stock, true) AS in_stock
"""


def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).lower().split())


def candidate_names(tool_outputs: Iterable[str]) -> list[str]:
    """Tên sản phẩm xuất hiện trong kết quả các tool của lượt, giữ thứ tự, bỏ trùng."""
    names: dict[str, None] = {}
    for output in tool_outputs:
        text = str(output)
        for raw in _JSON_NAME.findall(text):
            try:
                names.setdefault(json.loads(raw).strip())
            except ValueError:
                continue
        for name in _TEXT_NAME.findall(text):
            names.setdefault(name.strip())
    return [n for n in names if n]


def mentioned_products(tool_outputs: Iterable[str], answer: str, limit: int | None = MAX_CARDS) -> list[str]:
    """Các tên trong `tool_outputs` mà câu trả lời có nhắc tới, theo thứ tự xuất hiện trong câu trả lời, tối đa `limit`.
    Trợ lý hay viết gọn tên ("... Cocoon An Giang Palmyra Palm Sugar Body Polish" không kèm "(Mẫu Mới)") nên ngoài tên đầy đủ
    còn chấp nhận tên bỏ ghi chú cuối, và đoạn in đậm đủ dài nằm trọn trong tên."""
    text = _norm(answer or "")
    if not text:
        return []
    bolds = [b for b in (_norm(x) for x in _BOLD.findall(answer)) if len(b) >= _MIN_PARTIAL]
    found: dict[str, int] = {}
    for name in candidate_names(tool_outputs):
        full = _norm(name)
        pos = text.find(full)
        if pos < 0:
            short = _norm(_TRAILING_NOTE.sub("", name))
            pos = text.find(short) if short != full and len(short) >= _MIN_PARTIAL else -1
        if pos < 0:
            pos = next((text.find(b) for b in bolds if b in full), -1)
        if pos >= 0:
            found[name] = pos
    return sorted(found, key=found.get)[:limit]


def product_cards(graph, pool, names: list[str]) -> dict[str, dict]:
    """{tên: thẻ} cho các tên có thật trong đồ thị. Hai truy vấn PostgreSQL cho cả lô (ảnh / link, biến thể)."""
    if not names:
        return {}
    rows = graph.query(CARD_QUERY, params={"names": list(names)})
    ids = [r["product_id"] for r in rows if r.get("product_id")]
    media, variants = {}, {}
    if ids:
        with pool.connection() as conn:
            for r in conn.execute("SELECT product_id, image_url, product_url FROM products WHERE product_id = ANY(%s)", (ids,)).fetchall():
                media[r["product_id"]] = r
            for v in conn.execute(
                    "SELECT product_id, variant_title, sale_price, original_price, available, image_url, image_is_fallback "
                    "FROM product_variants "
                    "WHERE product_id = ANY(%s) ORDER BY product_id, variant_id", (ids,)).fetchall():
                variants.setdefault(v["product_id"], []).append({
                    "title": v["variant_title"], "price": v["sale_price"], "original_price": v["original_price"],
                    "available": bool(v["available"]), "image_url": v["image_url"], "own_image": not v["image_is_fallback"]})
    cards = {}
    for r in rows:
        pid = r.get("product_id")
        extra = media.get(pid) or {}
        options = variants.get(pid) or []
        main = extra.get("image_url")
        # Ảnh chính của shop thường có khung khuyến mãi (dải sticker); ảnh riêng của phân loại là ảnh sản phẩm sạch
        # -> ưu tiên, lấy phân loại còn hàng trước.
        own = [v for v in options if v.pop("own_image") and v["image_url"] and v["image_url"] != main]
        clean = next((v["image_url"] for v in own if v["available"]), own[0]["image_url"] if own else None)
        cards[r["name"]] = {
            "product_id": pid, "name": r["name"], "brand": r.get("brand"), "volume": r.get("volume"),
            "price": r.get("price"), "original_price": r.get("original_price"), "rating": r.get("rating"),
            "sold_count": r.get("sold_count") or 0, "in_stock": bool(r.get("in_stock")),
            "image_url": clean or main, "product_url": extra.get("product_url"),
            "variants": options if len(options) > 1 else [],        # một biến thể = chính sản phẩm, không cần chọn
        }
    return cards


def product_cards_by_id(graph, pool, product_ids: list[str]) -> dict[str, dict]:
    """{mã sản phẩm: thẻ} — như `product_cards` nhưng tra theo mã (tìm bằng ảnh trả mã, không trả tên)."""
    if not product_ids:
        return {}
    rows = graph.query("MATCH (p:Product) WHERE p.product_id IN $ids RETURN p.id AS name", params={"ids": list(product_ids)})
    cards = product_cards(graph, pool, [r["name"] for r in rows])
    return {card["product_id"]: card for card in cards.values()}
