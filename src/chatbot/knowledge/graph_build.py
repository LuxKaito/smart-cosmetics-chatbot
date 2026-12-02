"""PostgreSQL -> Neo4j: dựng knowledge graph (sản phẩm, khách hàng, đơn hàng), các quan hệ dẫn xuất, `Product.text`, index và
embedding.

Mỗi dòng của `products` / `customers` / `orders` thành một `GraphDocument` (Node + Relationship của LangChain) qua
`product_to_graph_document`, `customer_to_graph_document`, `order_to_graph_document`. Neo4j `MERGE` theo `(nhãn, id)` nên node
dùng chung tự nối lại; node Customer / Product trong đơn hàng chỉ là mỏ neo không mang thuộc tính, nên thứ tự nạp là
products -> customers -> orders.
"""
from __future__ import annotations

import logging
import os
import re
import unicodedata
from datetime import date, datetime

import pandas as pd
import psycopg
from langchain_neo4j import Neo4jGraph
from langchain_neo4j.graphs.graph_document import GraphDocument, Node, Relationship
from psycopg import sql
from psycopg.rows import dict_row

from chatbot.core.config import get_settings

log = logging.getLogger(__name__)

# Hàm làm sạch giá trị
MISSING_VALUES = {"", "nan", "none", "đang cập nhật"}


def clean_text(value):
    """Chuẩn hoá chuỗi; trả về None nếu thiếu dữ liệu.

    NFC không phải để cho đẹp: chuỗi ở dạng tổ hợp ("Sáp" = S + a + U+0301) hiện lên
    màn hình y hệt chuỗi thường nhưng khác byte, nên node tạo ra không khớp khi truy
    vấn bằng tên gõ bình thường — và không có exception nào báo.
    """
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return None
    text = re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(value))).strip()
    if text.lower() in MISSING_VALUES:
        return None
    return text


def split_ingredients(value):
    """Tách thành phần theo dấu phẩy, nhưng KHÔNG tách phẩy nằm trong ngoặc.
    Ví dụ: '3 loại Ceramides (1, 3, 6-II), Hyaluronic Acid' -> 2 thành phần."""
    text = clean_text(value)
    if not text:
        return []
    parts = re.split(r",\s*(?![^()]*\))", text)
    return [p for p in (clean_text(x) for x in parts) if p]


def split_skin_types(value):
    """Tách loại da theo dấu phẩy, bỏ trùng (dấu "/" nằm TRONG tên loại: "Da dầu/Hỗn hợp dầu")."""
    text = clean_text(value)
    if not text:
        return []
    out = []
    for part in (clean_text(x) for x in text.split(",")):
        if part and part not in out:
            out.append(part)
    return out


def split_benefits(value):
    """Tách theo dấu chấm phẩy: cột `benefits` (nhãn chuẩn -> nút Benefit) và cột `highlights` (điểm nổi bật -> thuộc tính)."""
    text = clean_text(value)
    if not text:
        return []
    return [p for p in (clean_text(x) for x in text.split(";")) if p]


def to_date(value):
    """Neo4j chỉ cần Date: driver ánh xạ `datetime.date` thành kiểu Date thật, nên Cypher lọc được bằng
    `o.order_date >= date('2026-06-01')` hay `o.order_date.month`."""
    if value is None or (not isinstance(value, (datetime, date)) and pd.isna(value)):
        return None
    if isinstance(value, pd.Timestamp):
        value = value.to_pydatetime()
    return value.date() if isinstance(value, datetime) else value


# Phân khúc giá tính theo CHÍNH catalog lúc dựng đồ thị (không viết cứng mức tiền): một phần ba sản phẩm rẻ nhất là "Giá rẻ",
# một phần ba đắt nhất là "Giá cao". Ngưỡng = phân vị 33 % và 66 % của giá bán (sale_price > 0) của mọi sản phẩm được dựng.
PRICE_SEGMENT_NAMES = ("Giá rẻ", "Tầm trung", "Giá cao")
PRICE_QUANTILES = (1 / 3, 2 / 3)
PriceBounds = tuple[float, float]           # (P33, P66): giá < P33 -> Giá rẻ, P33 <= giá < P66 -> Tầm trung, còn lại -> Giá cao

# Ngưỡng lưu lên chính node PriceSegment (`lower_bound` / `upper_bound`), để sync-kg (chatbot.knowledge.incremental) xếp sản
# phẩm mới đúng theo ngưỡng của lần build-kg gần nhất.
SAVE_PRICE_BOUNDS = """
UNWIND $segments AS s
MERGE (ps:PriceSegment {id: s.id})
SET ps.lower_bound = s.lower, ps.upper_bound = s.upper
"""
READ_PRICE_BOUNDS = """
MATCH (ps:PriceSegment) WHERE ps.id IN $names AND (ps.lower_bound IS NOT NULL OR ps.upper_bound IS NOT NULL)
RETURN ps.id AS id, ps.lower_bound AS lower, ps.upper_bound AS upper
"""


def price_bounds(prices) -> PriceBounds | None:
    """(P33, P66) của các giá bán hợp lệ (> 0); None khi catalog không có giá nào (khi đó sản phẩm không có phân khúc)."""
    values = pd.Series([float(p) for p in prices if p is not None and not pd.isna(p) and float(p) > 0], dtype="float64")
    if values.empty:
        return None
    low, high = (float(values.quantile(q)) for q in PRICE_QUANTILES)
    return low, high


def classify_price_segment(price, bounds: PriceBounds | None):
    """Tên phân khúc của một mức giá bán theo ngưỡng `bounds` của catalog; None khi không có giá hoặc không có ngưỡng."""
    if bounds is None or price is None or pd.isna(price) or float(price) <= 0:
        return None
    price = float(price)
    if price < bounds[0]:
        return PRICE_SEGMENT_NAMES[0]
    if price < bounds[1]:
        return PRICE_SEGMENT_NAMES[1]
    return PRICE_SEGMENT_NAMES[2]


def segment_rows(bounds: PriceBounds) -> list[dict]:
    """Tham số của SAVE_PRICE_BOUNDS: khoảng [lower, upper) của từng phân khúc (None = không giới hạn)."""
    return [{"id": PRICE_SEGMENT_NAMES[0], "lower": None, "upper": bounds[0]},
            {"id": PRICE_SEGMENT_NAMES[1], "lower": bounds[0], "upper": bounds[1]},
            {"id": PRICE_SEGMENT_NAMES[2], "lower": bounds[1], "upper": None}]


def bounds_from_segments(rows: list[dict]) -> PriceBounds | None:
    """Các dòng đọc từ node PriceSegment (READ_PRICE_BOUNDS) -> (P33, P66); thiếu thì None."""
    by_id = {r["id"]: r for r in rows}
    cheap, mid = by_id.get(PRICE_SEGMENT_NAMES[0]), by_id.get(PRICE_SEGMENT_NAMES[1])
    if not cheap or not mid or cheap.get("upper") is None or mid.get("upper") is None:
        return None
    return float(cheap["upper"]), float(mid["upper"])


def variant_label(v: dict) -> str:
    """'88ml: 144.000đ (giá gốc 180.000đ), còn hàng' — một phân loại kèm giá bán, giá gốc CỦA CHÍNH phân loại đó (nếu cao hơn) và
    tình trạng, để agent trả lời "màu X còn không, giá bao nhiêu" mà không ghép giá gốc của phân loại khác."""
    def vnd(x) -> str:
        return f"{int(x):,}đ".replace(",", ".")
    price = vnd(v["sale_price"]) if v.get("sale_price") else "chưa có giá"
    if v.get("sale_price") and v.get("original_price") and v["original_price"] > v["sale_price"]:
        price += f" (giá gốc {vnd(v['original_price'])})"
    return f"{v['variant_title']}: {price}, {'còn hàng' if v.get('available') else 'tạm hết'}"


# Đọc dữ liệu từ PostgreSQL
PRODUCT_FIELDS = ["product_id", "product_name_vn", "product_name_en", "benefits", "highlights", "volume", "brand", "origin",
                  "skin_type", "original_price", "sale_price", "rating", "main_ingredients", "usage_instructions",
                  "category", "category_group", "stock_quantity", "sold_count", "variant_names", "product_url", "contains", "full_ingredients"]
# Dữ liệu liên hệ của khách (email, số điện thoại, địa chỉ, ngày sinh, địa chỉ giao hàng của đơn) KHÔNG rời PostgreSQL:
# đồ thị chỉ cần các cột dưới đây.
CUSTOMER_FIELDS = ["customer_id", "full_name", "gender", "city", "joined_at", "membership_tier", "total_spent", "order_count",
                   "last_order_date"]


def _columns(names: list[str]) -> sql.Composed:
    """Danh sách cột cho mệnh đề SELECT, ghép bằng `psycopg.sql` (tên cột là định danh, không phải chuỗi tự ghép)."""
    return sql.SQL(", ").join(map(sql.Identifier, names))


def read_products(cur: psycopg.Cursor, product_ids: list[str] | None = None, fields: list[str] = PRODUCT_FIELDS) -> list[dict]:
    """Các dòng `products` (cột `fields`) theo thứ tự product_id; dòng có > 1 phân loại kèm `variants[]` (nhãn của
    `variant_label`). `product_ids=None` = cả bảng (build-kg); có danh sách thì chỉ đọc đúng các mã đó (sync-kg)."""
    where = sql.SQL(" WHERE product_id = ANY(%(ids)s)") if product_ids is not None else sql.SQL("")
    params = {"ids": list(product_ids)} if product_ids is not None else None
    cur.execute(sql.SQL("SELECT {} FROM products{} ORDER BY product_id").format(_columns(fields), where), params)
    products = cur.fetchall()
    variants_by_product: dict[str, list[str]] = {}
    prices_by_product: dict[str, list[tuple[int, bool]]] = {}
    try:
        cur.execute(sql.SQL("SELECT product_id, variant_title, sale_price, original_price, available FROM product_variants{} "
                            "ORDER BY product_id, variant_id").format(where), params)
        for v in cur.fetchall():
            variants_by_product.setdefault(v["product_id"], []).append(variant_label(v))
            if v.get("sale_price"):
                prices_by_product.setdefault(v["product_id"], []).append((int(v["sale_price"]), bool(v.get("available"))))
    except psycopg.errors.UndefinedTable:              # DB chưa chạy migration 0006
        cur.connection.rollback()
    for p in products:
        if len(variants_by_product.get(p["product_id"], [])) > 1:
            p["variants"] = variants_by_product[p["product_id"]]
            if price := min_variant_price(prices_by_product.get(p["product_id"], [])):
                p["min_price"] = price
    return products


def min_variant_price(prices: list[tuple[int, bool]]) -> int | None:
    """Giá "từ" của sản phẩm nhiều phân loại: giá thấp nhất của các phân loại đang bán (hết cả thì xét mọi phân loại).
    `products.sale_price` là giá của phân loại làm nguồn giá, không nhất thiết là phân loại rẻ nhất."""
    selling = [price for price, available in prices if available] or [price for price, _ in prices]
    return min(selling) if selling else None


def read_source(database_url: str | None = None) -> tuple[list[dict], list[dict], list[dict]]:
    """(products, customers, orders); mỗi đơn kèm `items[]` ghép từ bảng order_items."""
    url = database_url or get_settings().postgres_uri
    with psycopg.connect(url, row_factory=dict_row) as pg, pg.cursor() as cur:
        products = read_products(cur)
        cur.execute(sql.SQL("SELECT {} FROM customers ORDER BY customer_id").format(_columns(CUSTOMER_FIELDS)))
        customers = cur.fetchall()
        cur.execute("SELECT * FROM orders ORDER BY order_id")
        orders = cur.fetchall()
        cur.execute("SELECT order_id, product_id, quantity, unit_price, line_total FROM order_items ORDER BY order_id, id")
        items_by_order: dict[str, list[dict]] = {}
        for it in cur.fetchall():
            items_by_order.setdefault(it["order_id"], []).append(it)
    for o in orders:
        o["items"] = items_by_order.get(o["order_id"], [])
    return products, customers, orders


# Bảng ghi -> GraphDocument
# Mọi thuộc tính mà `product_to_graph_document` có thể gắn lên node Product, và mọi loại cạnh đi ra từ Product mà nó tạo.
# Cập nhật từng sản phẩm (knowledge/incremental.py) dựa vào hai danh sách này để xoá thuộc tính / cạnh không còn trong dữ liệu
# nguồn: thêm thuộc tính hay loại cạnh mới ở hàm dưới thì PHẢI thêm vào đây (tests/unit/test_kg_incremental.py kiểm tra).
PRODUCT_PROPERTY_KEYS = ("product_id", "name_en", "volume", "original_price", "sale_price", "min_price", "rating",
                         "usage_instructions", "in_stock", "sold_count", "variant_names", "product_url", "variants", "highlights",
                         "contains")
PRODUCT_ATTRIBUTE_RELS = ("HAS_BRAND", "HAS_ORIGIN", "SUITABLE_FOR", "IN_PRICE_SEGMENT", "HAS_CATEGORY", "IN_GROUP",
                          "CONTAINS_INGREDIENT", "HAS_BENEFIT")


def product_to_graph_document(row, bounds: PriceBounds | None = None) -> GraphDocument:
    """Chuyển 1 dòng `products` thành 1 GraphDocument."""
    nodes, relationships = [], []

    product_name = clean_text(row["product_name_vn"])

    # Node Product (kèm thuộc tính)
    properties = {"product_id": row["product_id"]}
    if clean_text(row["product_name_en"]):
        properties["name_en"] = clean_text(row["product_name_en"])
    if clean_text(row["volume"]):
        properties["volume"] = clean_text(row["volume"])
    if pd.notna(row["original_price"]):
        properties["original_price"] = int(row["original_price"])
    if pd.notna(row["sale_price"]):
        properties["sale_price"] = int(row["sale_price"])
    if pd.notna(row["rating"]):
        properties["rating"] = float(row["rating"])
    if clean_text(row["usage_instructions"]):
        properties["usage_instructions"] = clean_text(row["usage_instructions"])
    # Dữ liệu cửa hàng (chỉ có khi nguồn có cột): còn hàng, lượng đã bán thật, các biến thể (màu / dung tích), link
    if row.get("stock_quantity") is not None and pd.notna(row["stock_quantity"]):
        properties["in_stock"] = int(row["stock_quantity"]) > 0
    if row.get("sold_count") is not None and pd.notna(row["sold_count"]):
        properties["sold_count"] = int(row["sold_count"])
    for key in ("variant_names", "product_url"):
        if clean_text(row.get(key)):
            properties[key] = clean_text(row[key])
    if row.get("variants"):
        properties["variants"] = list(row["variants"])
    if row.get("min_price"):
        properties["min_price"] = int(row["min_price"])
    if split_benefits(row.get("highlights")):
        properties["highlights"] = split_benefits(row["highlights"])
    if clean_text(row.get("full_ingredients")):         # có bảng thành phần đầy đủ: [] = không chứa nhóm thành phần hay bị tránh nào
        properties["contains"] = split_benefits(row.get("contains"))

    product = Node(id=product_name, type="Product", properties=properties)
    nodes.append(product)

    # Brand + Origin
    brand = clean_text(row["brand"])
    origin = clean_text(row["origin"])
    brand_node = Node(id=brand, type="Brand") if brand else None
    origin_node = Node(id=origin, type="Origin") if origin else None

    if brand_node:
        nodes.append(brand_node)
        relationships.append(Relationship(source=product, target=brand_node, type="HAS_BRAND"))
    if origin_node:
        nodes.append(origin_node)
        relationships.append(Relationship(source=product, target=origin_node, type="HAS_ORIGIN"))
    # (Brand)-[:ORIGINATES_FROM]->(Origin) — MERGE nên mỗi thương hiệu chỉ giữ 1 cạnh
    if brand_node and origin_node:
        relationships.append(Relationship(source=brand_node, target=origin_node, type="ORIGINATES_FROM"))

    # SkinType: một sản phẩm có thể hợp nhiều loại da ("Da dầu/Hỗn hợp dầu, Da mụn") -> mỗi loại một cạnh
    for skin_type in split_skin_types(row["skin_type"]):
        skin_type_node = Node(id=skin_type, type="SkinType")
        nodes.append(skin_type_node)
        relationships.append(Relationship(source=product, target=skin_type_node, type="SUITABLE_FOR"))

    # PriceSegment
    price_segment = classify_price_segment(row["sale_price"], bounds)
    if price_segment:
        segment_node = Node(id=price_segment, type="PriceSegment")
        nodes.append(segment_node)
        relationships.append(Relationship(source=product, target=segment_node, type="IN_PRICE_SEGMENT"))

    # Category + CategoryGroup
    category = clean_text(row.get("category"))
    if category:
        category_node = Node(id=category, type="Category")
        nodes.append(category_node)
        relationships.append(Relationship(source=product, target=category_node, type="HAS_CATEGORY"))

    category_group = clean_text(row.get("category_group"))
    if category_group:
        group_node = Node(id=category_group, type="CategoryGroup")
        nodes.append(group_node)
        relationships.append(Relationship(source=product, target=group_node, type="IN_GROUP"))

    # Ingredient
    for ingredient in split_ingredients(row["main_ingredients"]):
        ingredient_node = Node(id=ingredient, type="Ingredient")
        nodes.append(ingredient_node)
        relationships.append(Relationship(source=product, target=ingredient_node, type="CONTAINS_INGREDIENT"))

    # Benefit: nhãn chuẩn dùng chung giữa các sản phẩm (từ vựng ở seeding/enrich.py)
    for benefit in split_benefits(row["benefits"]):
        benefit_node = Node(id=benefit, type="Benefit")
        nodes.append(benefit_node)
        relationships.append(Relationship(source=product, target=benefit_node, type="HAS_BENEFIT"))

    return GraphDocument(nodes=nodes, relationships=relationships)


def customer_to_graph_document(c: dict) -> GraphDocument:
    """Chuyển 1 dòng `customers` thành 1 GraphDocument. Node Customer không mang dữ liệu liên hệ (email, số điện thoại,
    địa chỉ, ngày sinh), kể cả khi dòng đưa vào có các cột đó."""
    nodes, relationships = [], []

    properties = {
        "name": clean_text(c["full_name"]),
        "gender": c.get("gender"),
        "joined_at": to_date(c.get("joined_at")),
        "total_spent": int(c.get("total_spent") or 0),
        "order_count": int(c.get("order_count") or 0),
        "last_order_date": to_date(c.get("last_order_date")),
    }
    properties = {k: v for k, v in properties.items() if v is not None}
    customer = Node(id=c["customer_id"], type="Customer", properties=properties)
    nodes.append(customer)

    city = clean_text(c.get("city"))
    if city:
        city_node = Node(id=city, type="City")
        nodes.append(city_node)
        relationships.append(Relationship(source=customer, target=city_node, type="LIVES_IN"))

    tier = clean_text(c.get("membership_tier"))
    if tier:
        tier_node = Node(id=tier, type="MembershipTier")
        nodes.append(tier_node)
        relationships.append(Relationship(source=customer, target=tier_node, type="HAS_TIER"))

    return GraphDocument(nodes=nodes, relationships=relationships)


def order_to_graph_document(o: dict, product_name_by_id: dict[str, str]) -> GraphDocument:
    """Chuyển 1 dòng `orders` (kèm items[]) thành 1 GraphDocument.

    Đơn hàng tham chiếu sản phẩm qua product_id; Product.id trong đồ thị là TÊN -> cần bảng ánh xạ `product_name_by_id`."""
    nodes, relationships = [], []

    properties = {
        "order_date": to_date(o.get("order_date")),
        "status": o.get("status"),
        "channel": o.get("channel"),
        "payment_method": o.get("payment_method"),
        "subtotal": int(o.get("subtotal") or 0),
        "discount": int(o.get("discount") or 0),
        "voucher_code": o.get("voucher_code"),
        "shipping_fee": int(o.get("shipping_fee") or 0),
        "total": int(o.get("total") or 0),
        "item_count": int(o.get("item_count") or 0),
    }
    properties = {k: v for k, v in properties.items() if v is not None}
    order = Node(id=o["order_id"], type="Order", properties=properties)
    nodes.append(order)

    # Customer chỉ tham chiếu theo id (thuộc tính đã nạp ở customer_to_graph_document)
    customer = Node(id=o["customer_id"], type="Customer")
    nodes.append(customer)
    relationships.append(Relationship(source=customer, target=order, type="PLACED"))

    for item in o.get("items", []):
        product_name = product_name_by_id.get(item["product_id"])
        if not product_name:
            raise KeyError(f"{o['order_id']}: product_id {item['product_id']} không có trong bảng products")
        product = Node(id=product_name, type="Product")
        nodes.append(product)
        relationships.append(Relationship(
            source=order, target=product, type="CONTAINS",
            properties={
                "quantity": int(item["quantity"]),
                "unit_price": int(item["unit_price"]),
                "line_total": int(item["line_total"]),
            },
        ))

    return GraphDocument(nodes=nodes, relationships=relationships)


# Nạp vào Neo4j
# Ràng buộc duy nhất cho TỪNG nhãn — vừa chống trùng, vừa tạo index để MERGE chạy nhanh
NODE_LABELS = ["Product", "Brand", "Origin", "SkinType", "Ingredient", "Benefit", "PriceSegment", "Category",
               "CategoryGroup", "Customer", "City", "MembershipTier", "Order"]
BATCH_SIZE = 200

# Quan hệ dẫn xuất (Customer)-[:PURCHASED]->(Product): gộp từ các đơn HOÀN THÀNH.
# Đây là "shortcut" để gợi ý theo khách-mua-cùng đi 2 bước thay vì 4 bước qua Order.
PURCHASED_QUERY = """
    MATCH (c:Customer)-[:PLACED]->(o:Order)-[r:CONTAINS]->(p:Product)
    WHERE o.status = 'Hoàn thành'
    WITH c, p,
         count(o)          AS times,
         sum(r.quantity)   AS quantity,
         sum(r.line_total) AS total_spent,
         min(o.order_date) AS first_purchased,
         max(o.order_date) AS last_purchased
    MERGE (c)-[pu:PURCHASED]->(p)
    SET pu.times = times, pu.quantity = quantity, pu.total_spent = total_spent,
        pu.first_purchased = first_purchased, pu.last_purchased = last_purchased
    RETURN count(pu) AS purchased_edges, sum(CASE WHEN times > 1 THEN 1 ELSE 0 END) AS repeat_purchases
"""

# BOUGHT_TOGETHER: hai sản phẩm xuất hiện chung trong một đơn hoàn thành — nền cho gợi ý "mua kèm"
# (co-purchase kinh điển của Neo4j); tạo CẢ HAI chiều để traversal một bước.
BOUGHT_TOGETHER_QUERY = """
    MATCH (o:Order {status: 'Hoàn thành'})-[:CONTAINS]->(a:Product), (o)-[:CONTAINS]->(b:Product)
    WHERE a <> b
    WITH a, b, count(DISTINCT o) AS n
    MERGE (a)-[r:BOUGHT_TOGETHER]->(b)
    SET r.orders = n
    RETURN count(r) AS edges, max(n) AS max_orders
"""

# RoutineStep: thứ tự các bước trong routine chăm sóc da mặt, gắn vào Category — bảng ánh xạ thủ công
# (kiến thức miền, không suy ra được từ dữ liệu).
ROUTINE_STEPS = [
    (1, "Tẩy trang",            ["Tẩy trang"]),
    (2, "Làm sạch",             ["Sữa rửa mặt"]),
    (3, "Tẩy tế bào chết",      ["Tẩy tế bào chết da mặt", "Tẩy tế bào chết cơ thể"]),
    (4, "Cân bằng da",          ["Toner / Nước cân bằng", "Lotion / Nước dưỡng", "Xịt khoáng"]),
    (5, "Đặc trị",              ["Serum / Tinh chất", "Trị mụn / Miếng dán mụn"]),
    (6, "Dưỡng ẩm",             ["Kem dưỡng da mặt", "Kem mắt", "Dầu dưỡng da"]),
    (7, "Chống nắng",           ["Kem chống nắng"]),
    (8, "Mặt nạ (1-2 lần/tuần)", ["Mặt nạ"]),
]
ROUTINE_STEP_QUERY = """
    UNWIND $steps AS s
    MERGE (st:RoutineStep {id: s.name}) SET st.step = s.step
    WITH st, s
    UNWIND s.categories AS cname
    MATCH (c:Category {id: cname})
    MERGE (c)-[:ROUTINE_STEP]->(st)
    RETURN count(DISTINCT st) AS steps, count(DISTINCT c) AS categories
"""

# Chốt chặn: đồ thị phải khớp PostgreSQL và đúng cấu trúc. Sai ở đây thì nổ ngay thay vì âm thầm trả kết quả sai.
INTEGRITY_QUERY = """
    MATCH (p:Product)
    OPTIONAL MATCH (p)-[:IN_GROUP]->(g)
    OPTIONAL MATCH (p)-[:HAS_CATEGORY]->(c)
    WITH count(p) AS sp,
         sum(CASE WHEN p.product_id IS NULL THEN 1 ELSE 0 END) AS sp_rong,
         sum(CASE WHEN p.original_price IS NULL THEN 1 ELSE 0 END) AS thieu_gia_goc
    MATCH (cu:Customer)
    WITH sp, sp_rong, thieu_gia_goc, count(cu) AS skh,
         sum(CASE WHEN cu.name IS NULL THEN 1 ELSE 0 END) AS kh_rong
    MATCH (o:Order)
    OPTIONAL MATCH (o)<-[pl:PLACED]-()
    WITH sp, sp_rong, thieu_gia_goc, skh, kh_rong, o, count(pl) AS n_placed
    RETURN sp, sp_rong, thieu_gia_goc, skh, kh_rong,
           count(o) AS sdh,
           sum(CASE WHEN n_placed <> 1 THEN 1 ELSE 0 END) AS don_khong_co_khach
"""


def _noop(*_args, **_kwargs) -> None:
    pass


def make_graph(uri: str | None = None) -> Neo4jGraph:
    """Kết nối ghi vào Neo4j (không refresh schema: DB có thể còn trống, schema chỉ cần khi chatbot chạy)."""
    settings = get_settings()
    return Neo4jGraph(url=uri or settings.neo4j_uri, username=settings.neo4j_username,
                      password=settings.neo4j_password, refresh_schema=False, timeout=300)


SET_MIN_PRICES = """
MATCH (p:Product) WHERE p.product_id IS NOT NULL
SET p.min_price = $prices[p.product_id]
RETURN count(p.min_price) AS priced
"""


def read_min_prices(cur: psycopg.Cursor) -> dict[str, int]:
    """{mã sản phẩm: giá "từ"} cho sản phẩm có từ hai phân loại (cùng quy tắc với `read_products`)."""
    cur.execute("SELECT product_id, sale_price, available FROM product_variants ORDER BY product_id, variant_id")
    variants: dict[str, list[tuple[int, bool]]] = {}
    counts: dict[str, int] = {}
    for v in cur.fetchall():
        counts[v["product_id"]] = counts.get(v["product_id"], 0) + 1
        if v.get("sale_price"):
            variants.setdefault(v["product_id"], []).append((int(v["sale_price"]), bool(v.get("available"))))
    prices = {pid: min_variant_price(variants.get(pid, [])) for pid, n in counts.items() if n > 1}
    return {pid: price for pid, price in prices.items() if price}


def sync_min_prices(database_url: str | None = None, neo4j_uri: str | None = None) -> int:
    """Ghi `Product.min_price` cho mọi sản phẩm từ PostgreSQL (sản phẩm một phân loại: xoá thuộc tính). Không đụng phần khác của
    đồ thị. Trả về số sản phẩm có giá "từ"."""
    with psycopg.connect(database_url or get_settings().postgres_uri, row_factory=dict_row) as pg, pg.cursor() as cur:
        prices = read_min_prices(cur)
    with make_graph(neo4j_uri) as graph:
        return graph.query(SET_MIN_PRICES, params={"prices": prices})[0]["priced"]


def count_nodes(graph: Neo4jGraph) -> int:
    return graph.query("MATCH (n) RETURN count(n) AS n")[0]["n"]


MEMORY_LABELS = ("Episode", "UserFact")              # trí nhớ dài hạn do memory-writer ghi (chatbot/memory)


class MemoryWouldBeLost(RuntimeError):
    """Đồ thị đích đang có node trí nhớ và người gọi chưa đồng ý xoá chúng."""

    def __init__(self, count: int):
        super().__init__(f"Đồ thị đích có {count} node trí nhớ dài hạn của khách ({' / '.join(MEMORY_LABELS)}) sẽ bị XOÁ khi dựng lại. "
                         "Chưa xoá gì. Chạy lại với --drop-memory nếu chấp nhận mất các node này.")
        self.count = count


def count_memory_nodes(graph: Neo4jGraph) -> int:
    return graph.query("MATCH (n) WHERE " + " OR ".join(f"n:{label}" for label in MEMORY_LABELS) + " RETURN count(n) AS n")[0]["n"]


def point_settings_at(uri: str | None) -> None:
    """Chuyển cả `chatbot.knowledge.indexing` (đọc Settings + client dùng chung) sang Neo4j khác."""
    if not uri:
        return
    from chatbot.knowledge.client import get_graph

    os.environ["NEO4J_URI"] = uri
    get_settings.cache_clear()
    get_graph.cache_clear()


def wipe(graph: Neo4jGraph) -> int:
    """Xoá sạch đồ thị đích: `add_graph_documents` dùng MERGE nên KHÔNG nhân bản node, nhưng cũng KHÔNG dọn dữ liệu
    cũ và KHÔNG cập nhật property của node đã tồn tại. Xoá luôn cả embedding / text của Product."""
    before = count_nodes(graph)
    graph.query("MATCH (n) CALL (n) { DETACH DELETE n } IN TRANSACTIONS OF 10000 ROWS")
    return before


def load_documents(graph: Neo4jGraph, docs: list[GraphDocument], label: str, echo=_noop) -> None:
    for i in range(0, len(docs), BATCH_SIZE):
        graph.add_graph_documents(docs[i:i + BATCH_SIZE])
        if (i // BATCH_SIZE) % 8 == 0 or i + BATCH_SIZE >= len(docs):
            echo(f"   {label}: {min(i + BATCH_SIZE, len(docs))}/{len(docs)}")


def build_graph(graph: Neo4jGraph, products: list[dict], customers: list[dict], orders: list[dict], echo=_noop) -> dict:
    """Xoá đồ thị đích rồi nạp products -> customers -> orders, quan hệ dẫn xuất và kiểm tra tính toàn vẹn."""
    product_name_by_id = {p["product_id"]: clean_text(p["product_name_vn"]) for p in products}
    bounds = price_bounds(p.get("sale_price") for p in products)
    product_documents = [product_to_graph_document(p, bounds) for p in products]
    customer_documents = [customer_to_graph_document(c) for c in customers]
    order_documents = [order_to_graph_document(o, product_name_by_id) for o in orders]

    for label in NODE_LABELS:
        graph.query(f"CREATE CONSTRAINT IF NOT EXISTS FOR (n:{label}) REQUIRE n.id IS UNIQUE")
    graph.query("CREATE CONSTRAINT IF NOT EXISTS FOR (n:RoutineStep) REQUIRE n.id IS UNIQUE")
    echo(f"Đã tạo {len(NODE_LABELS) + 1} ràng buộc duy nhất trên (nhãn, id)")

    echo(f"Đã xoá sạch {wipe(graph)} node cũ")

    load_documents(graph, product_documents, "sản phẩm", echo)
    if bounds is not None:
        graph.query(SAVE_PRICE_BOUNDS, params={"segments": segment_rows(bounds)})
        echo(f"Phân khúc giá theo catalog: Giá rẻ < {bounds[0]:,.0f}đ <= Tầm trung < {bounds[1]:,.0f}đ <= Giá cao")
    load_documents(graph, customer_documents, "khách hàng", echo)
    load_documents(graph, order_documents, "đơn hàng", echo)

    purchased = graph.query(PURCHASED_QUERY)[0]
    echo(f"PURCHASED: {purchased['purchased_edges']} cạnh, trong đó {purchased['repeat_purchases']} cặp khách–sản phẩm mua lại ≥ 2 lần")

    bought = graph.query(BOUGHT_TOGETHER_QUERY)[0]
    echo(f"BOUGHT_TOGETHER: {bought['edges']} cạnh (2 chiều), cặp mua chung nhiều nhất: {bought['max_orders']} đơn")

    graph.query("MATCH (:Category)-[r:ROUTINE_STEP]->() DELETE r")   # ánh xạ là bảng cố định -> dựng lại từ đầu
    routine = graph.query(ROUTINE_STEP_QUERY, params={
        "steps": [{"step": n, "name": name, "categories": cats} for n, name, cats in ROUTINE_STEPS]})[0]
    echo(f"RoutineStep: {routine['steps']} bước, gắn {routine['categories']} loại sản phẩm")

    kt = graph.query(INTEGRITY_QUERY)[0]
    n_contains = graph.query("MATCH (:Order)-[r:CONTAINS]->(:Product) RETURN count(r) AS n")[0]["n"]
    n_items = sum(len(o["items"]) for o in orders)
    assert kt["sp"] == len(products), f"Product: {kt['sp']} != {len(products)} trong PostgreSQL"
    assert kt["sp_rong"] == 0, f"{kt['sp_rong']} Product chỉ có id (đơn hàng trỏ tới tên sản phẩm không tồn tại)"
    assert kt["thieu_gia_goc"] == 0, f"{kt['thieu_gia_goc']} sản phẩm thiếu original_price — property chưa được cập nhật!"
    assert kt["skh"] == len(customers), f"Customer: {kt['skh']} != {len(customers)}"
    assert kt["kh_rong"] == 0, f"{kt['kh_rong']} Customer chỉ có id — nạp đơn hàng TRƯỚC khách hàng?"
    assert kt["sdh"] == len(orders), f"Order: {kt['sdh']} != {len(orders)}"
    assert kt["don_khong_co_khach"] == 0, f"{kt['don_khong_co_khach']} đơn không có đúng 1 khách"
    assert n_contains == n_items, f"CONTAINS: {n_contains} != {n_items} dòng hàng trong PostgreSQL"
    echo(f"Kiểm chứng: {kt['sp']} sản phẩm, {kt['skh']} khách hàng, {kt['sdh']} đơn hàng, {n_contains} dòng hàng — khớp PostgreSQL 100%")
    return {"products": kt["sp"], "customers": kt["skh"], "orders": kt["sdh"], "contains": n_contains}


def _embed_limited(limit: int, echo) -> int:
    """Nhúng tối đa `limit` sản phẩm: `embed_products()` nhúng mọi node có `text` mà chưa có embedding, nên tạm cất `text`
    của phần còn lại sang `text_hold` rồi trả về sau (kể cả khi lỗi)."""
    from chatbot.knowledge.client import get_graph
    from chatbot.knowledge.indexing import embed_products

    graph = get_graph()
    graph.query("MATCH (p:Product) WITH p ORDER BY p.product_id SKIP $n "
                "SET p.text_hold = p.text REMOVE p.text", params={"n": limit})
    try:
        return embed_products(show_progress=False)
    finally:
        graph.query("MATCH (p:Product) WHERE p.text_hold IS NOT NULL SET p.text = p.text_hold REMOVE p.text_hold")
        echo(f"  (chỉ nhúng {limit} sản phẩm đầu theo product_id)")


def build_knowledge_graph(neo4j_uri: str | None = None, database_url: str | None = None, *,
                          skip_embeddings: bool = False, limit_embeddings: int | None = None, drop_memory: bool = False,
                          echo=print) -> dict:
    """PostgreSQL -> Neo4j đầy đủ. XOÁ SẠCH đồ thị đích trước khi nạp — người gọi phải đã xin xác nhận.
    Đồ thị đích có node trí nhớ (Episode / UserFact) mà `drop_memory` chưa bật -> `MemoryWouldBeLost`, không xoá gì."""
    with make_graph(neo4j_uri) as graph:
        memory_nodes = count_memory_nodes(graph)
        if memory_nodes and not drop_memory:
            raise MemoryWouldBeLost(memory_nodes)
        products, customers, orders = read_source(database_url)
        echo(f"PostgreSQL: products={len(products)} customers={len(customers)} orders={len(orders)} "
             f"({sum(len(o['items']) for o in orders)} dòng hàng)")
        if memory_nodes:
            echo(f"Xoá cả {memory_nodes} node trí nhớ dài hạn của khách (--drop-memory)")
        result = build_graph(graph, products, customers, orders, echo)
        from chatbot.skin.store import resync_graph  # hồ sơ soi da sống ở PostgreSQL -> nạp lại sau khi xoá đồ thị

        echo(f"SkinAnalysis: {resync_graph(graph, database_url or get_settings().postgres_uri)} lần soi da")

    point_settings_at(neo4j_uri)
    from chatbot.knowledge.indexing import build_product_text, embed_products, ensure_entity_fulltext_index, ensure_indexes

    echo(f"Product.text: {build_product_text()} sản phẩm")
    if skip_embeddings:
        # Không nạp model embedding: chỉ phần index không cần model
        from chatbot.memory.queries import ensure_memory_schema

        ensure_entity_fulltext_index()
        ensure_memory_schema()
        result["embedded"] = 0
        echo("Bỏ qua embedding (--skip-embeddings): vector / keyword index sẽ do lần chạy sau tạo")
    else:
        ensure_indexes()
        result["embedded"] = _embed_limited(limit_embeddings, echo) if limit_embeddings else embed_products()
        echo(f"Embedding: {result['embedded']} sản phẩm đã có embedding")
    return result
