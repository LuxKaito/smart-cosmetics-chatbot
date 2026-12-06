"""Cập nhật khách hàng + đơn hàng trong knowledge graph theo từng khách (`chatbot sync-kg-customers`,
`POST /api/v1/internal/kg/customers`, `ensure_customer`) mà KHÔNG xoá đồ thị.

`build-kg` dựng node Customer / Order một lần; khách đăng ký và đơn đặt sau đó chỉ vào PostgreSQL (ai-bridge ghi), nên đồ thị
thiếu khách: ghi trí nhớ (`MATCH (c:Customer ...)`) và hồ sơ soi da không ghi được gì, tool cá nhân hoá không thấy đơn đã mua.
Ở đây mỗi khách được đọc lại từ PostgreSQL và ghi đúng thuộc tính build-kg ghi (`customer_to_graph_document`,
`order_to_graph_document`), cập nhật cả node đã có, rồi tính lại PURCHASED của khách đó và BOUGHT_TOGETHER của các sản phẩm liên
quan. Dòng hàng trỏ tới sản phẩm theo `product_id`; sản phẩm chưa có trong đồ thị thì bỏ dòng đó và báo `missing_products`
(không tạo node Product rỗng). Chạy lại bao nhiêu lần cũng cho cùng kết quả.

`Customer.source_version` = dấu thời gian sửa cuối của dòng khách và các đơn của khách trong PostgreSQL: `ensure_customer` so dấu
này để biết node còn đúng không, nên khách nào dùng chatbot cũng được cập nhật kể cả khi backend chưa báo.
"""
from __future__ import annotations

import logging
import time
from collections.abc import Callable

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from chatbot.core.config import get_settings
from chatbot.knowledge import incremental
from chatbot.knowledge.graph_build import (
    BOUGHT_TOGETHER_QUERY,
    CUSTOMER_FIELDS,
    PURCHASED_QUERY,
    _columns,
    clean_text,
    customer_to_graph_document,
    order_to_graph_document,
)

log = logging.getLogger(__name__)

MAX_CUSTOMERS = 500
CUSTOMER_ID_PATTERN = r"^KH[0-9]{4,}$"
CUSTOMER_PROPERTY_KEYS = ("name", "gender", "joined_at", "total_spent", "order_count", "last_order_date")
ORDER_PROPERTY_KEYS = ("order_date", "status", "channel", "payment_method", "subtotal", "discount", "voucher_code",
                       "shipping_fee", "total", "item_count")
ENSURE_TTL = 300.0                       # giây giữa hai lần so phiên bản của cùng một khách trong một tiến trình

# Dấu phiên bản của một khách trong PostgreSQL (dùng cho cả đọc nguồn lẫn ensure_customer).
VERSION_SQL = """
SELECT c.customer_id, concat_ws('|', c.updated_at, count(o.order_id), max(o.updated_at)) AS version
FROM customers c LEFT JOIN orders o ON o.customer_id = c.customer_id
WHERE c.customer_id = ANY(%(ids)s)
GROUP BY c.customer_id, c.updated_at
"""

FIND_PRODUCTS = "MATCH (p:Product) WHERE p.product_id IN $ids RETURN DISTINCT p.product_id AS product_id"

# Từng dòng, không collect(): Neo4jGraph.query bỏ các list dài hơn 128 phần tử khỏi kết quả.
OLD_ORDER_PRODUCTS = """
MATCH (o:Order)-[:CONTAINS]->(p:Product) WHERE o.id IN $oids
RETURN DISTINCT p.product_id AS product_id
"""

READ_VERSION = "MATCH (c:Customer {id: $id}) RETURN c.source_version AS version"

# add_graph_documents không cập nhật thuộc tính node đã có: tự SET. Khoá vắng mặt mang null -> `SET +=` xoá thuộc tính đó.
# Hạng / thành phố: bỏ cạnh không còn đúng rồi MERGE cạnh mới (đổi Thành viên -> Bạc không để lại hai hạng).
UPSERT_CUSTOMERS = """
UNWIND $rows AS row
MERGE (c:Customer {id: row.id})
SET c += row.props, c.source_version = row.version
WITH c, row
OPTIONAL MATCH (c)-[r:HAS_TIER|LIVES_IN]->(t)
WITH c, row, [x IN collect({r: r, keep: (type(r) = 'HAS_TIER' AND t.id = row.tier) OR (type(r) = 'LIVES_IN' AND t.id = row.city)})
              WHERE x.r IS NOT NULL AND NOT x.keep | x.r] AS stale
FOREACH (r IN stale | DELETE r)
FOREACH (_ IN CASE WHEN row.tier IS NULL THEN [] ELSE [1] END |
  MERGE (m:MembershipTier {id: row.tier}) MERGE (c)-[:HAS_TIER]->(m))
FOREACH (_ IN CASE WHEN row.city IS NULL THEN [] ELSE [1] END |
  MERGE (y:City {id: row.city}) MERGE (c)-[:LIVES_IN]->(y))
RETURN count(c) AS n
"""

# Dòng hàng dựng lại từ đầu mỗi lần (đơn sửa số lượng / bỏ món); sản phẩm tìm theo product_id, không MERGE theo tên.
UPSERT_ORDERS = """
UNWIND $rows AS row
MATCH (c:Customer {id: row.customer_id})
MERGE (o:Order {id: row.id})
SET o += row.props
MERGE (c)-[:PLACED]->(o)
WITH o, row
OPTIONAL MATCH (o)-[old:CONTAINS]->()
DELETE old
WITH DISTINCT o, row
UNWIND row.items AS it
MATCH (p:Product {product_id: it.product_id})
CREATE (o)-[:CONTAINS {quantity: it.quantity, unit_price: it.unit_price, line_total: it.line_total}]->(p)
RETURN count(*) AS n
"""

# PURCHASED / BOUGHT_TOGETHER: đúng truy vấn của build-kg, giới hạn vào khách / sản phẩm vừa đổi; xoá trước để đơn huỷ được trừ.
DROP_PURCHASED = "MATCH (c:Customer)-[r:PURCHASED]->() WHERE c.id IN $ids DELETE r RETURN count(r) AS n"
PURCHASED_FOR = PURCHASED_QUERY.replace("WHERE o.status = 'Hoàn thành'", "WHERE o.status = 'Hoàn thành' AND c.id IN $ids")
DROP_BOUGHT_TOGETHER = """
MATCH (a:Product)-[r:BOUGHT_TOGETHER]-(:Product) WHERE a.product_id IN $pids
WITH DISTINCT r DELETE r RETURN count(r) AS n
"""
BOUGHT_TOGETHER_FOR = BOUGHT_TOGETHER_QUERY.replace(
    "WHERE a <> b", "WHERE a <> b AND (a.product_id IN $pids OR b.product_id IN $pids)")
assert PURCHASED_FOR != PURCHASED_QUERY and BOUGHT_TOGETHER_FOR != BOUGHT_TOGETHER_QUERY


def read_source(customer_ids: list[str], database_url: str | None = None) -> tuple[list[dict], list[dict]]:
    """(khách kèm `version`, đơn của các khách đó kèm `items[]`). Chỉ các cột build-kg đọc: không có dữ liệu liên hệ."""
    url = database_url or get_settings().postgres_uri
    with psycopg.connect(url, row_factory=dict_row) as pg, pg.cursor() as cur:
        cur.execute(sql.SQL("SELECT {} FROM customers WHERE customer_id = ANY(%(ids)s) ORDER BY customer_id")
                    .format(_columns(CUSTOMER_FIELDS)), {"ids": customer_ids})
        customers = cur.fetchall()
        cur.execute(VERSION_SQL, {"ids": customer_ids})
        versions = {r["customer_id"]: r["version"] for r in cur.fetchall()}
        cur.execute("SELECT * FROM orders WHERE customer_id = ANY(%(ids)s) ORDER BY order_id", {"ids": customer_ids})
        orders = cur.fetchall()
        cur.execute("SELECT order_id, product_id, quantity, unit_price, line_total FROM order_items "
                    "WHERE order_id = ANY(%(ids)s) ORDER BY order_id, id", {"ids": [o["order_id"] for o in orders]})
        items: dict[str, list[dict]] = {}
        for it in cur.fetchall():
            items.setdefault(it["order_id"], []).append(it)
    for c in customers:
        c["version"] = versions.get(c["customer_id"])
    for o in orders:
        o["items"] = items.get(o["order_id"], [])
    return customers, orders


def read_version(customer_id: str) -> str | None:
    with psycopg.connect(get_settings().postgres_uri, row_factory=dict_row) as pg:
        row = pg.execute(VERSION_SQL, {"ids": [customer_id]}).fetchone()
    return row["version"] if row else None


def _customer_row(c: dict) -> dict:
    props = customer_to_graph_document(c).nodes[0].properties
    return {"id": c["customer_id"], "props": {k: props.get(k) for k in CUSTOMER_PROPERTY_KEYS},
            "tier": clean_text(c.get("membership_tier")) or None, "city": clean_text(c.get("city")) or None,
            "version": c.get("version")}


def _order_row(o: dict, known: set[str]) -> dict:
    props = order_to_graph_document({**o, "items": []}, {}).nodes[0].properties
    return {"id": o["order_id"], "customer_id": o["customer_id"], "props": {k: props.get(k) for k in ORDER_PROPERTY_KEYS},
            "items": [{"product_id": it["product_id"], "quantity": int(it["quantity"]), "unit_price": int(it["unit_price"]),
                       "line_total": int(it["line_total"])} for it in o.get("items", []) if it["product_id"] in known]}


def sync_customers(customer_ids: list[str], *, graph=None,
                   reader: Callable[[list[str]], tuple[list[dict], list[dict]]] | None = None) -> dict:
    """Đồng bộ các khách `customer_ids` (kèm mọi đơn của họ) từ PostgreSQL sang Neo4j, không xoá node nào.

    Trả về `{"customers": n, "orders": n, "missing": [...], "missing_products": [...]}`: `missing` = mã khách không có trong
    PostgreSQL (không đụng đồ thị), `missing_products` = sản phẩm của dòng hàng chưa có node Product (dòng đó bị bỏ)."""
    ids = list(dict.fromkeys(customer_ids))
    if len(ids) > MAX_CUSTOMERS:
        raise ValueError(f"tối đa {MAX_CUSTOMERS} mã khách mỗi lần (nhận {len(ids)})")
    customers, orders = (reader or read_source)(ids) if ids else ([], [])
    found = {c["customer_id"] for c in customers}
    orders = [o for o in orders if o["customer_id"] in found]
    result = {"customers": len(customers), "orders": len(orders), "missing": [i for i in ids if i not in found],
              "missing_products": []}
    if not customers:
        return result
    if graph is None:
        from chatbot.knowledge.client import get_graph
        graph = get_graph()

    wanted = sorted({it["product_id"] for o in orders for it in o.get("items", [])})
    with incremental._lock:                                        # không chen với sync-kg sản phẩm (đổi tên node Product)
        known = {r["product_id"] for r in graph.query(FIND_PRODUCTS, params={"ids": wanted})} if wanted else set()
        old = [r["product_id"] for r in graph.query(OLD_ORDER_PRODUCTS, params={"oids": [o["order_id"] for o in orders]})]             if orders else []
        graph.query(UPSERT_CUSTOMERS, params={"rows": [_customer_row(c) for c in customers]})
        if orders:
            graph.query(UPSERT_ORDERS, params={"rows": [_order_row(o, known) for o in orders]})
        cids = sorted(found)
        graph.query(DROP_PURCHASED, params={"ids": cids})
        graph.query(PURCHASED_FOR, params={"ids": cids})
        pids = sorted(set(old) | known)
        if pids:
            graph.query(DROP_BOUGHT_TOGETHER, params={"pids": pids})
            graph.query(BOUGHT_TOGETHER_FOR, params={"pids": pids})
    result["missing_products"] = [p for p in wanted if p not in known]
    if result["missing_products"]:
        log.warning(f"sync-kg-customers: bỏ dòng hàng của sản phẩm chưa có trong đồ thị: {', '.join(result['missing_products'][:20])}")
    log.info(f"sync-kg-customers: {result['customers']} khách, {result['orders']} đơn, {len(result['missing'])} không có trong PostgreSQL")
    return result


_checked: dict[str, float] = {}


def ensure_customer(customer_id: str | None, *, graph=None,
                    version_reader: Callable[[str], str | None] | None = None) -> None:
    """Node Customer của khách đã đăng nhập có mặt và khớp PostgreSQL trước khi ghi trí nhớ / hồ sơ soi da / đọc đơn đã mua.
    Khách vãng lai bỏ qua. Mỗi khách so phiên bản tối đa một lần mỗi ENSURE_TTL giây. Không bao giờ ném lỗi."""
    if not customer_id or customer_id.startswith("guest:"):
        return
    now = time.monotonic()
    if now - _checked.get(customer_id, -ENSURE_TTL) < ENSURE_TTL:
        return
    _checked[customer_id] = now
    try:
        version = (version_reader or read_version)(customer_id)
        if version is None:
            return
        if graph is None:
            from chatbot.knowledge.client import get_graph
            graph = get_graph()
        rows = graph.query(READ_VERSION, params={"id": customer_id})
        if rows and rows[0]["version"] == version:
            return
        sync_customers([customer_id], graph=graph)
    except Exception as exc:                                       # không chặn lượt chat / lần phân tích vì đồng bộ lỗi
        log.warning(f"ensure_customer {customer_id}: {type(exc).__name__}: {exc}")


def all_customer_ids(database_url: str | None = None) -> list[str]:
    with psycopg.connect(database_url or get_settings().postgres_uri) as pg:
        return [r[0] for r in pg.execute("SELECT customer_id FROM customers ORDER BY customer_id").fetchall()]
