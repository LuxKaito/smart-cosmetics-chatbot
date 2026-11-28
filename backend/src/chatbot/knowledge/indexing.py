"""Tầng chỉ mục (idempotent): `Product.text`, full-text index cho entity resolution, vector + keyword index.

Thứ tự khi dựng lại knowledge graph: `build_product_text()` -> `ensure_indexes()` -> `embed_products()`.
Không hàm nào chạy lúc import.
"""
import logging

import numpy as np
from langchain_neo4j import Neo4jVector

from chatbot.core.config import get_settings
from chatbot.knowledge.client import embedding_dim, get_embeddings, get_graph

log = logging.getLogger(__name__)

PRODUCT_VECTOR_INDEX  = "product_vector"
PRODUCT_KEYWORD_INDEX = "product_keyword"
ENTITY_FULLTEXT_INDEX = "entity_fulltext"


# Graph textualization: chiếu 1-hop neighborhood của Product thành Product.text. Phần thân dùng chung cho dựng lại toàn bộ
# (`BUILD_PRODUCT_TEXT`) và cập nhật vài sản phẩm theo product_id (`BUILD_PRODUCT_TEXT_FOR`, dùng ở knowledge/incremental.py).
_PRODUCT_TEXT_BODY = r"""
WITH p,
     [(p)-[:HAS_BRAND]->(b:Brand)                | b.id][0]  AS brand,
     [(p)-[:HAS_ORIGIN]->(o:Origin)              | o.id][0]  AS origin,
     [(p)-[:IN_PRICE_SEGMENT]->(ps:PriceSegment) | ps.id][0] AS segment,
     [(p)-[:HAS_CATEGORY]->(ct:Category)         | ct.id][0] AS category,
     [(p)-[:IN_GROUP]->(gr:CategoryGroup)        | gr.id][0] AS category_group,
     [(p)-[:SUITABLE_FOR]->(s:SkinType)          | s.id]     AS skin_types,
     [(p)-[:CONTAINS_INGREDIENT]->(i:Ingredient) | i.id]     AS ingredients,
     [(p)-[:HAS_BENEFIT]->(bn:Benefit)           | bn.id]    AS benefits
SET p.text =
      'Sản phẩm: ' + p.id
    + coalesce('\nLoại sản phẩm: ' + category, '')
    + coalesce('\nNgành hàng: ' + category_group, '')
    + coalesce('\nTên tiếng Anh: ' + p.name_en, '')
    + coalesce('\nThương hiệu: ' + brand, '')
    + '\nXuất xứ: ' + coalesce(origin, 'chưa có thông tin')
    + CASE WHEN size(skin_types)  > 0 THEN '\nLoại da phù hợp: ' + apoc.text.join(skin_types, ', ')  ELSE '' END
    + CASE WHEN size(benefits)    > 0 THEN '\nCông dụng: '       + apoc.text.join(benefits, '; ')    ELSE '' END
    + CASE WHEN size(ingredients) > 0 THEN '\nThành phần chính: '+ apoc.text.join(ingredients, ', ') ELSE '' END
    + coalesce('\nDung tích: ' + p.volume, '')
    + coalesce('\nPhân khúc giá: ' + segment, '')
    + coalesce('\nGiá bán: ' + toString(p.sale_price) + 'đ', '')
    + coalesce('\nĐánh giá: ' + toString(p.rating) + '/5', '')
    + coalesce('\nPhân loại / màu: ' + replace(p.variant_names, ' | ', ', '), '')
    + CASE p.in_stock WHEN false THEN '\nTình trạng: tạm hết hàng' WHEN true THEN '\nTình trạng: còn hàng' ELSE '' END
    + CASE WHEN size(coalesce(p.highlights, [])) > 0 THEN '\nĐiểm nổi bật: ' + apoc.text.join(p.highlights, '; ') ELSE '' END
    + coalesce('\nHướng dẫn dùng: ' + p.usage_instructions, '')
RETURN count(p) AS products_updated
"""
BUILD_PRODUCT_TEXT = "\nMATCH (p:Product)" + _PRODUCT_TEXT_BODY
BUILD_PRODUCT_TEXT_FOR = "\nMATCH (p:Product) WHERE p.product_id IN $product_ids" + _PRODUCT_TEXT_BODY


def build_product_text() -> int:
    """Ghi lại `Product.text` cho mọi sản phẩm; trả về số node đã cập nhật.

    Đổi nội dung p.text thì embedding cũ không còn khớp: `ensure_indexes()` phát hiện bằng phép đo cosine và tự xoá,
    `embed_products()` nhúng lại (CPU ~13 phút, GPU vài phút — một lần duy nhất)."""
    return get_graph().query(BUILD_PRODUCT_TEXT)[0]["products_updated"]


# Full-text index cho entity resolution. Chỉ các nhãn SẢN PHẨM: chatbot không bao giờ được grounding sang Customer / City /
# MembershipTier. CREATE ... IF NOT EXISTS khớp theo tên, nên index cũ trùng tên nhưng khác nhãn / property phải xoá để tạo lại.
ENTITY_LABELS = ["Product", "Brand", "Origin", "SkinType", "Ingredient", "Benefit", "PriceSegment", "Category", "CategoryGroup"]
ENTITY_PROPS  = ["id"]


def ensure_entity_fulltext_index() -> None:
    graph = get_graph()
    existing = graph.query(
        "SHOW INDEXES YIELD name, type, labelsOrTypes, properties WHERE name = $n "
        "RETURN labelsOrTypes AS labels, properties AS props",
        params={"n": ENTITY_FULLTEXT_INDEX},
    )
    if existing and (set(existing[0]["labels"] or []) != set(ENTITY_LABELS)
                     or set(existing[0]["props"] or []) != set(ENTITY_PROPS)):
        log.info(f"'{ENTITY_FULLTEXT_INDEX}' hiện phủ {existing[0]['labels']} / {existing[0]['props']} — xoá để tạo lại đúng 9 nhãn sản phẩm")
        graph.query(f"DROP INDEX {ENTITY_FULLTEXT_INDEX} IF EXISTS")

    graph.query(f"""
    CREATE FULLTEXT INDEX {ENTITY_FULLTEXT_INDEX} IF NOT EXISTS
    FOR (n:{'|'.join(ENTITY_LABELS)})
    ON EACH [{', '.join('n.' + p for p in ENTITY_PROPS)}]
    """)
    graph.query("CALL db.awaitIndexes(300)")


# Đồng bộ vector index: Neo4j cố định số chiều của index ngay lúc tạo
# Đổi sang model embedding có số chiều khác thì index cũ không dùng lại được,
# và các embedding cũ cũng phải xoá để được tính lại.


def clear_embeddings() -> int:
    return get_graph().query(
        "MATCH (p:Product) WHERE p.embedding IS NOT NULL REMOVE p.embedding RETURN count(*) AS c"
    )[0]["c"]


def sync_vector_index(expected_dim: int) -> None:
    """Chỉ được tồn tại MỘT vector index trên (:Product).embedding, đúng tên và đúng số chiều.

    Bẫy: `CREATE VECTOR INDEX product_vector IF NOT EXISTS` sẽ bị Neo4j BỎ QUA nếu đã có
    index KHÁC TÊN nhưng cùng schema (:Product).embedding. Không lỗi, không cảnh báo —
    mãi tới lúc dựng Retriever A mới nổ 'The specified vector index name does not exist'.
    """
    graph = get_graph()
    for idx in graph.query(
        "SHOW INDEXES YIELD name, type, labelsOrTypes, properties, options WHERE type = 'VECTOR' "
        "RETURN name, labelsOrTypes AS labels, properties AS props, options"
    ):
        if list(idx["labels"] or []) != ["Product"] or list(idx["props"] or []) != ["embedding"]:
            continue
        dim = ((idx.get("options") or {}).get("indexConfig") or {}).get("vector.dimensions")
        if idx["name"] != PRODUCT_VECTOR_INDEX:
            graph.query(f"DROP INDEX {idx['name']} IF EXISTS")
            log.info(f"Xoá index lạ '{idx['name']}' (dim={dim}) đang chiếm schema (:Product).embedding")
        elif dim != expected_dim:
            graph.query(f"DROP INDEX {idx['name']} IF EXISTS")
            log.info(f"Xoá '{idx['name']}' vì lệch chiều {dim} != {expected_dim}")


def check_embeddings_match_model(sample: int = 5, threshold: float = 0.98) -> None:
    """Embedding cũ có thể do MODEL KHÁC sinh ra — trộn với query embedding mới sẽ sai âm thầm.

    Cùng model + cùng văn bản -> cosine ≈ 1.0. Thấp hơn nghĩa là rác.

    Bẫy: `graph` khởi tạo với sanitize=True nên MỌI list dài hơn 128 phần tử bị loại khỏi
    kết quả trả về — p.embedding (1024 chiều) không bao giờ tới được Python, và `r["emb"]`
    nổ KeyError. Cách đúng: giữ vector trong DB, để Neo4j tính cosine hộ.
    """
    graph, dim, model_name = get_graph(), embedding_dim(), get_settings().hf_embedding_model
    rows = graph.query(
        "MATCH (p:Product) WHERE p.embedding IS NOT NULL AND p.text IS NOT NULL "
        "RETURN elementId(p) AS eid, p.text AS text, size(p.embedding) AS dim LIMIT $n",
        params={"n": sample})
    if not rows:
        log.info("Chưa có embedding nào — embed_products() sẽ nhúng toàn bộ.")
        return

    # Lệch số chiều = chắc chắn khác model. Phải chặn trước vì vector.similarity.cosine
    # NÉM LỖI khi hai vector khác chiều chứ không trả về điểm thấp.
    stale_dim = next((r["dim"] for r in rows if r["dim"] != dim), None)
    if stale_dim is not None:
        log.warning(f"Embedding đang lưu có {stale_dim} chiều, model hiện tại {dim} chiều "
                    f"-> xoá {clear_embeddings()} embedding cũ để nhúng lại bằng {model_name}")
        return

    # from_existing_graph nhúng chuỗi dạng '\ntext: <giá trị>', phải so cho đúng định dạng đó
    fresh = get_embeddings().embed_documents([f"\ntext: {r['text']}" for r in rows])
    probes = [{"eid": r["eid"], "vec": [float(x) for x in vec]} for r, vec in zip(rows, fresh)]

    # vector.similarity.cosine trả điểm ĐÃ CHUẨN HOÁ về [0, 1]: score = (1 + cosine) / 2
    # (trùng khớp -> 1.0, trực giao -> 0.5, ngược chiều -> 0.0) nên phải đổi ngược về cosine thật.
    sims = [r["cosine"] for r in graph.query(
        "UNWIND $probes AS probe "
        "MATCH (p:Product) WHERE elementId(p) = probe.eid "
        "RETURN 2 * vector.similarity.cosine(p.embedding, probe.vec) - 1 AS cosine",
        params={"probes": probes})]
    median = float(np.median(sims))

    if median < threshold:
        log.warning(f"Embedding đang lưu KHÔNG thuộc model hiện tại (cosine={median:.4f} < {threshold}) "
                    f"-> xoá {clear_embeddings()} embedding cũ để nhúng lại bằng {model_name}")
    else:
        log.info(f"Embedding khớp model hiện tại (cosine={median:.4f}) — giữ nguyên, không nhúng lại.")


def ensure_indexes() -> None:
    """Full-text index của entity resolution, đồng bộ vector index với model embedding hiện tại, schema memory graph.
    Vector + keyword index trên `Product.text` do `embed_products()` tạo (cùng lúc với việc nhúng)."""
    from chatbot.memory.queries import ensure_memory_schema

    ensure_entity_fulltext_index()
    sync_vector_index(embedding_dim())
    check_embeddings_match_model()
    ensure_memory_schema()


# Vector index + hybrid keyword index trên Product.text
# from_existing_graph chỉ nhúng những node CHƯA có embedding -> chạy lại không nhúng lại từ đầu.


def embed_products(show_progress: bool = True) -> int:
    """Tạo vector + keyword index và nhúng các sản phẩm còn thiếu embedding; trả về tổng số sản phẩm đã có embedding."""
    embeddings = get_embeddings()
    before, embeddings.show_progress = embeddings.show_progress, show_progress
    try:
        # Gọi để TẠO index + nhúng node; đối tượng trả về không dùng tới
        # (retriever.py gắn lại index bằng from_existing_index kèm retrieval_query riêng).
        Neo4jVector.from_existing_graph(
            embedding=embeddings,
            graph=get_graph(),
            index_name=PRODUCT_VECTOR_INDEX,
            keyword_index_name=PRODUCT_KEYWORD_INDEX,
            search_type="hybrid",              # vector + full-text (BM25); gộp điểm chuẩn hoá theo max — KHÔNG phải RRF (xem retriever.py)
            node_label="Product",
            text_node_properties=["text"],
            embedding_node_property="embedding",
        )
    finally:
        embeddings.show_progress = before
    return get_graph().query("MATCH (p:Product) WHERE p.embedding IS NOT NULL RETURN count(p) AS c")[0]["c"]


# Nhúng lại vài sản phẩm (sync-kg): GHI ĐÈ embedding tại chỗ thay vì xoá rồi gọi `embed_products()` — node không lúc nào rời
# khỏi vector index, và không vô tình nhúng cả những node khác đang thiếu embedding.
# Chuỗi đưa vào model phải giống hệt chuỗi `Neo4jVector.from_existing_graph` tạo cho text_node_properties=["text"]:
# reduce(str='', k IN $props | str + '\n' + k + ':' + coalesce(n[k], '')) -> '\ntext:<Product.text>' (không có dấu cách).
EMBEDDING_TEXT_PREFIX = "\ntext:"


def vector_index_dim(graph) -> int | None:
    """Số chiều của vector index `product_vector` (None = chưa có index)."""
    rows = graph.query("SHOW INDEXES YIELD name, type, options WHERE type = 'VECTOR' AND name = $n "
                       "RETURN options.indexConfig['vector.dimensions'] AS dim", params={"n": PRODUCT_VECTOR_INDEX})
    return int(rows[0]["dim"]) if rows and rows[0]["dim"] is not None else None


def embed_products_by_id(graph, embeddings, product_ids: list[str]) -> int:
    """Tính lại embedding của các sản phẩm `product_ids` từ `Product.text` hiện tại, ghi đè bằng
    `db.create.setNodeVectorProperty` (cùng thủ tục thư viện dùng); trả về số node đã ghi.

    Không đọc `p.embedding` về Python: `graph` dùng sanitize=True nên list > 128 phần tử bị loại khỏi kết quả."""
    rows = graph.query("MATCH (p:Product) WHERE p.product_id IN $ids AND p.text IS NOT NULL "
                       "RETURN elementId(p) AS eid, p.text AS text", params={"ids": list(product_ids)})
    if not rows:
        return 0
    vectors = embeddings.embed_documents([EMBEDDING_TEXT_PREFIX + r["text"] for r in rows])
    data = [{"eid": r["eid"], "embedding": [float(x) for x in vec]} for r, vec in zip(rows, vectors)]
    return graph.query("UNWIND $data AS row MATCH (p:Product) WHERE elementId(p) = row.eid "
                       "CALL db.create.setNodeVectorProperty(p, 'embedding', row.embedding) RETURN count(*) AS n",
                       params={"data": data})[0]["n"]
