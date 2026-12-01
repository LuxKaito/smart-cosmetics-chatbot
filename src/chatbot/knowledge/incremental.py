"""Cập nhật knowledge graph theo từng sản phẩm (`chatbot sync-kg`, `POST /api/v1/internal/kg/products`) mà KHÔNG xoá đồ thị.

`chatbot build-kg` xoá sạch rồi dựng lại toàn bộ đồ thị, nên sửa giá / tồn kho / sản phẩm mới bên cửa hàng không bao giờ tới được
phần gợi ý. Ở đây mỗi mã sản phẩm được đọc lại từ PostgreSQL rồi ghi vào node Product của nó ĐÚNG như build-kg sẽ dựng: cùng
`product_to_graph_document`, cùng `add_graph_documents`, cùng truy vấn `Product.text`, cùng model embedding và cùng chuỗi đầu vào.
Không xoá node nào (trí nhớ dài hạn của khách, đơn hàng, PURCHASED / BOUGHT_TOGETHER đều trỏ vào node Product); chỉ xoá các
cạnh thuộc tính đi ra từ chính sản phẩm đó mà dữ liệu nguồn không còn (đổi thương hiệu, đổi loại...).

Chạy lại bao nhiêu lần cũng cho cùng kết quả: mọi bước là MERGE / SET theo dữ liệu nguồn hiện tại.

Embedding chỉ tính lại cho sản phẩm có `Product.text` đổi (giá, tồn, đánh giá, thuộc tính...) hoặc chưa có embedding: trên máy
chủ chỉ có CPU mỗi sản phẩm mất khoảng 2 giây, còn lệnh resync-products của ai-bridge gửi lại toàn bộ catalog dù đa số không đổi.

Phân khúc giá: dùng ĐÚNG ngưỡng (P33 / P66 của catalog) mà lần build-kg gần nhất đã lưu trên node PriceSegment, để sản phẩm sửa
giá / sản phẩm mới được xếp cùng thang với phần còn lại. Đồ thị dựng bằng bản cũ chưa có ngưỡng thì tính từ giá của catalog
đang bán trong PostgreSQL (lần build-kg sau sẽ lưu ngưỡng).

Sản phẩm ngừng kinh doanh (`is_active = false`): đồ thị không có khái niệm is_active — mọi truy vấn gợi ý (cypher/products.py,
cypher/personal.py, cypher/skin.py, retriever.py) chỉ lọc `coalesce(p.in_stock, true)`, nên ở đây ép `in_stock = false`
(Product.text theo đó ghi "Tình trạng: tạm hết hàng"). Lưu ý: build-kg không đọc is_active, nên lần dựng lại toàn bộ sau đó sẽ
tính lại in_stock chỉ theo stock_quantity.
"""
from __future__ import annotations

import logging
import threading
from collections.abc import Callable

import psycopg
from psycopg.rows import dict_row

from chatbot.core.config import get_settings
from chatbot.knowledge.graph_build import (
    PRICE_SEGMENT_NAMES,
    PRODUCT_ATTRIBUTE_RELS,
    PRODUCT_FIELDS,
    PRODUCT_PROPERTY_KEYS,
    READ_PRICE_BOUNDS,
    PriceBounds,
    bounds_from_segments,
    load_documents,
    price_bounds,
    product_to_graph_document,
    read_products,
)
from chatbot.knowledge.indexing import BUILD_PRODUCT_TEXT_FOR, embed_products_by_id, vector_index_dim

log = logging.getLogger(__name__)

MAX_PRODUCTS = 200                       # một lô tối đa (bằng giới hạn của endpoint)
_lock = threading.Lock()                 # các lô chạy nối tiếp: đổi tên node / nhúng lại không chen nhau


class ProductNameConflict(RuntimeError):
    """Tên mới của sản phẩm đang là `id` của một node Product khác (Product.id là tên, có ràng buộc duy nhất). Xảy ra khi hai
    sản phẩm đổi tên cho nhau / tên cũ của sản phẩm này được sản phẩm khác lấy: đồng bộ sản phẩm đang giữ tên đó trước."""

    def __init__(self, conflicts: list[dict]):
        self.conflicts = conflicts
        detail = "; ".join(f"{c['product_id']} muốn đổi tên thành '{c['name']}' nhưng tên này đang thuộc node của "
                           f"{c['held_by'] or '(node không có product_id)'}" for c in conflicts)
        super().__init__(f"Chưa ghi gì vào đồ thị: {detail}. Đồng bộ sản phẩm đang giữ tên đó trước (hoặc cùng lô sau khi nó đã đổi tên).")


# Tên mới đang bị node khác giữ: node của sản phẩm khác, hoặc node chỉ có id (mỏ neo) trong khi sản phẩm này đã có node riêng
# (không có node riêng thì MERGE theo tên dùng luôn node mỏ neo đó — đúng như build-kg).
FIND_NAME_CONFLICTS = """
UNWIND $rows AS row
MATCH (other:Product {id: row.name})
WHERE coalesce(other.product_id, '') <> row.product_id
  AND (other.product_id IS NOT NULL OR EXISTS { MATCH (me:Product) WHERE me.product_id = row.product_id })
RETURN row.product_id AS product_id, row.name AS name, other.product_id AS held_by
"""

# Product.id là TÊN sản phẩm: đổi tên bên cửa hàng thì đổi id của node cũ tại chỗ, để MERGE theo tên tìm lại đúng node đó thay
# vì tạo node thứ hai (giữ nguyên cạnh đơn hàng, PURCHASED, trí nhớ của khách).
RENAME_NODES = """
UNWIND $rows AS row
MATCH (p:Product) WHERE p.product_id = row.product_id AND p.id <> row.name
SET p.id = row.name
RETURN count(p) AS renamed
"""

# add_graph_documents dùng apoc.merge.node(..., onCreateProps) nên KHÔNG cập nhật thuộc tính của node đã có: tự SET. `props`
# có đủ mọi khoá build-kg có thể gắn, khoá vắng mặt mang giá trị null -> `SET +=` xoá thuộc tính đó. id / text / embedding
# không nằm trong `props` nên không bị đụng tới ở bước này.
SET_PRODUCT_PROPERTIES = """
UNWIND $rows AS row
MATCH (p:Product {id: row.name})
SET p += row.props
RETURN count(p) AS n
"""

# Cạnh thuộc tính đi RA từ sản phẩm mà tài liệu mới không còn (MERGE chỉ thêm, không bao giờ bỏ cạnh cũ).
# Trạng thái text / embedding của các node, đọc trước và sau khi ghi lại Product.text để chỉ nhúng lại sản phẩm đã đổi.
READ_TEXT_STATE = """
MATCH (p:Product) WHERE p.product_id IN $ids
RETURN p.product_id AS product_id, p.text AS text, p.embedding IS NOT NULL AS embedded
"""

DROP_STALE_EDGES = f"""
UNWIND $rows AS row
MATCH (p:Product {{id: row.name}})-[r:{'|'.join(PRODUCT_ATTRIBUTE_RELS)}]->(t)
WHERE NOT (type(r) + '|' + t.id) IN row.keep
DELETE r
RETURN count(r) AS n
"""


def read_rows(product_ids: list[str], database_url: str | None = None) -> list[dict]:
    """Các dòng `products` (đúng các cột build-kg đọc, thêm `is_active`) của `product_ids`."""
    url = database_url or get_settings().postgres_uri
    with psycopg.connect(url, row_factory=dict_row) as pg, pg.cursor() as cur:
        return read_products(cur, product_ids, [*PRODUCT_FIELDS, "is_active"])


def read_catalog_prices() -> list[float]:
    """Giá bán của mọi sản phẩm đang kinh doanh (dự phòng khi đồ thị chưa lưu ngưỡng phân khúc)."""
    with psycopg.connect(get_settings().postgres_uri) as conn:
        return [r[0] for r in conn.execute("SELECT sale_price FROM products WHERE is_active AND sale_price > 0").fetchall()]


def current_price_bounds(graph, price_reader: Callable[[], list[float]] | None = None) -> PriceBounds | None:
    """Ngưỡng phân khúc giá của lần build-kg gần nhất (lưu trên node PriceSegment); chưa có thì tính từ catalog."""
    stored = bounds_from_segments(graph.query(READ_PRICE_BOUNDS, params={"names": list(PRICE_SEGMENT_NAMES)}))
    if stored is not None:
        return stored
    log.warning("sync-kg: đồ thị chưa lưu ngưỡng phân khúc giá — tính từ giá catalog trong PostgreSQL")
    return price_bounds((price_reader or read_catalog_prices)())


def _graph_row(row: dict, bounds: PriceBounds | None = None) -> tuple[dict, object]:
    """(tham số cho các truy vấn ở trên, GraphDocument của build-kg) cho một dòng products."""
    doc = product_to_graph_document(row, bounds)
    product = doc.nodes[0]
    if not row.get("is_active", True):
        product.properties["in_stock"] = False           # ngừng kinh doanh = không gợi ý (truy vấn gợi ý lọc in_stock)
    keep = [f"{rel.type}|{rel.target.id}" for rel in doc.relationships if rel.source.type == "Product"]
    params = {"product_id": row["product_id"], "name": product.id,
              "props": {key: product.properties.get(key) for key in PRODUCT_PROPERTY_KEYS}, "keep": keep}
    return params, doc


def _defaults(graph, embeddings):
    if graph is None:
        from chatbot.knowledge.client import get_graph
        graph = get_graph()
    if embeddings is None:
        from chatbot.knowledge.client import get_embeddings
        embeddings = get_embeddings()
    return graph, embeddings


def sync_products(product_ids: list[str], *, graph=None, embeddings=None,
                  reader: Callable[[list[str]], list[dict]] | None = None,
                  price_reader: Callable[[], list[float]] | None = None) -> dict:
    """Đồng bộ các sản phẩm `product_ids` từ PostgreSQL sang Neo4j, không xoá đồ thị.

    Trả về `{"updated": n, "deactivated": n, "missing": [...]}`: `updated` = sản phẩm đang kinh doanh đã ghi lại,
    `deactivated` = sản phẩm `is_active = false` đã ghi lại với in_stock = false, `missing` = mã không có trong PostgreSQL
    (không đụng tới đồ thị). updated + deactivated + len(missing) = số mã khác nhau đã gửi.
    `graph` / `embeddings` / `reader` mặc định là kết nối dùng chung, model embedding dùng chung và `read_rows`; test truyền đồ giả.
    `price_reader`: giá catalog khi đồ thị chưa lưu ngưỡng phân khúc (mặc định đọc PostgreSQL).
    Lỗi `ProductNameConflict` (409 ở API) được ném TRƯỚC khi ghi bất cứ gì."""
    ids = list(dict.fromkeys(product_ids))
    if len(ids) > MAX_PRODUCTS:
        raise ValueError(f"tối đa {MAX_PRODUCTS} mã sản phẩm mỗi lần (nhận {len(ids)})")
    rows = (reader or read_rows)(ids) if ids else []
    found = {r["product_id"] for r in rows}
    missing = [pid for pid in ids if pid not in found]
    deactivated = sum(1 for r in rows if not r.get("is_active", True))
    result = {"updated": len(rows) - deactivated, "deactivated": deactivated, "missing": missing}
    if not rows:
        return result

    graph, embeddings = _defaults(graph, embeddings)

    # Kiểm tra trước khi ghi: vector index phải có sẵn và cùng số chiều với model (index do build-kg tạo; ở đây không bao giờ
    # xoá / tạo lại index), và không tên mới nào đụng node khác.
    index_dim = vector_index_dim(graph)
    if index_dim is None:
        raise RuntimeError("Chưa có vector index 'product_vector' — đồ thị chưa được dựng: chạy `chatbot build-kg` một lần trước.")
    model_dim = len(embeddings.embed_query("kem dưỡng ẩm cho da khô"))
    if model_dim != index_dim:
        raise RuntimeError(f"Model embedding {model_dim} chiều nhưng vector index {index_dim} chiều — cần dựng lại bằng build-kg.")

    bounds = current_price_bounds(graph, price_reader)
    pairs = [_graph_row(r, bounds) for r in rows]
    params, docs = [p for p, _ in pairs], [d for _, d in pairs]

    with _lock:
        conflicts = graph.query(FIND_NAME_CONFLICTS, params={"rows": params})
        if conflicts:
            raise ProductNameConflict(conflicts)
        before = {r["product_id"]: r for r in graph.query(READ_TEXT_STATE, params={"ids": ids})}
        renamed = graph.query(RENAME_NODES, params={"rows": params})[0]["renamed"]
        load_documents(graph, docs, "sản phẩm")                     # đúng đường nạp của build-kg: node + cạnh, MERGE theo (nhãn, id)
        graph.query(SET_PRODUCT_PROPERTIES, params={"rows": params})
        dropped = graph.query(DROP_STALE_EDGES, params={"rows": params})[0]["n"]
        texts = graph.query(BUILD_PRODUCT_TEXT_FOR, params={"product_ids": [p["product_id"] for p in params]})[0]["products_updated"]
        after = graph.query(READ_TEXT_STATE, params={"ids": [p["product_id"] for p in params]})
        changed = [r["product_id"] for r in after
                   if not before.get(r["product_id"], {}).get("embedded") or before[r["product_id"]].get("text") != r["text"]]
        embedded = embed_products_by_id(graph, embeddings, changed) if changed else 0
    if texts != len(rows) or embedded != len(changed):
        log.warning(f"sync-kg: {len(rows)} sản phẩm nhưng ghi text {texts}, embedding {embedded}/{len(changed)} — "
                    f"kiểm tra node trùng product_id")
    log.info(f"sync-kg: {result['updated']} cập nhật, {deactivated} ngừng kinh doanh, {len(missing)} không có trong PostgreSQL "
             f"(đổi tên {renamed}, bỏ {dropped} cạnh cũ, nhúng lại {embedded})")
    return result
