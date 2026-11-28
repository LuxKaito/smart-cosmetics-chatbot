"""Retriever A — hybrid vector search + graph expansion.

Vector index chỉ tìm *điểm vào*; ngữ cảnh trả về được mở rộng bằng traversal (thương hiệu, loại da, thành phần, công dụng,
số khách đã mua, sản phẩm chung thành phần) qua `retrieval_query` của `Neo4jVector` (`search_type="hybrid"`).
Thư viện gộp điểm hai nhánh vector / full-text (BM25) bằng max-normalized score fusion, KHÔNG phải Reciprocal Rank Fusion.
"""
import re
import unicodedata

from langchain_core.documents import Document
from langchain_neo4j import Neo4jGraph, Neo4jVector

from chatbot.knowledge.indexing import PRODUCT_KEYWORD_INDEX, PRODUCT_VECTOR_INDEX

GRAPH_EXPANSION_QUERY = r"""
WITH node, score,
     [(node)-[:HAS_BRAND]->(b:Brand)                | b.id][0]  AS brand,
     [(node)-[:HAS_ORIGIN]->(o:Origin)              | o.id][0]  AS origin,
     [(node)-[:IN_PRICE_SEGMENT]->(ps:PriceSegment) | ps.id][0] AS price_segment,
     [(node)-[:HAS_CATEGORY]->(ct:Category)         | ct.id][0] AS category,
     [(node)-[:SUITABLE_FOR]->(s:SkinType)          | s.id]     AS skin_types,
     [(node)-[:CONTAINS_INGREDIENT]->(i:Ingredient) | i.id]     AS ingredients,
     [(node)-[:HAS_BENEFIT]->(bn:Benefit)           | bn.id]    AS benefits,
     size([(node)<-[:PURCHASED]-(:Customer) | 1])               AS buyers        // độ phổ biến thật từ đơn hàng
WITH node, score, brand, origin, price_segment, category, skin_types, ingredients, benefits, buyers,
     apoc.coll.toSet(
       [(node)-[:CONTAINS_INGREDIENT]->(:Ingredient)<-[:CONTAINS_INGREDIENT]-(other:Product)
        WHERE other <> node | other.id]
     ) AS related_all
WITH node, score, brand, origin, price_segment, category, skin_types, ingredients, benefits, buyers,
     related_all[..5] AS related_products
RETURN
  coalesce(node.text, node.id)
  + CASE WHEN buyers > 0 THEN '\nĐã có ' + toString(buyers) + ' khách hàng mua' ELSE '' END
  + CASE WHEN size(related_products) > 0
         THEN '\nSản phẩm liên quan (dùng chung thành phần): ' + apoc.text.join(related_products, '; ')
         ELSE '' END                                            AS text,
  score                                                          AS score,
  {
    product:          node.id,
    product_id:       node.product_id,
    category:         category,
    brand:            brand,
    origin:           origin,
    price_segment:    price_segment,
    skin_types:       skin_types,
    ingredients:      ingredients,
    contains:         node.contains,
    benefits:         benefits,
    sale_price:       node.sale_price,
    rating:           node.rating,
    volume:           node.volume,
    in_stock:         coalesce(node.in_stock, true),
    buyers:           buyers,
    related_products: related_products
  }                                                              AS metadata
"""


# Sản phẩm có nêu một trong các cụm từ ở TÊN hoặc ĐIỂM NỔI BẬT, khớp nguyên từ. Không dò cả `text`: phần hướng dẫn dùng của kem
# che khuyết điểm cũng nhắc "vùng da bị nám" mà không phải công dụng của nó.
MENTIONS = "MATCH (node:Product) WHERE any(line IN [node.id] + coalesce(node.highlights, []) WHERE toLower(line) =~ $pattern) "
SEARCH_WITHIN = MENTIONS + """
  AND coalesce(node.in_stock, true) AND node.embedding IS NOT NULL
WITH node, vector.similarity.cosine(node.embedding, $embedding) AS score,
     EXISTS { MATCH (node)-[:HAS_BENEFIT]->(b:Benefit) WHERE b.id IN $labels } AS labelled
ORDER BY labelled DESC, score DESC LIMIT $k
""" + GRAPH_EXPANSION_QUERY


def _phrase_pattern(phrases) -> str:
    """Regex (Java, cho Cypher `=~`) khớp một trong các cụm từ như từ nguyên vẹn; chỉ giữ chữ và số nên không cần escape."""
    cleaned = [" ".join(re.findall(r"\w+", unicodedata.normalize("NFC", p).lower())) for p in phrases]
    alternatives = "|".join(c for c in cleaned if c)
    return rf"(?s).*(?<![\p{{L}}\p{{N}}])(?:{alternatives})(?![\p{{L}}\p{{N}}]).*" if alternatives else ""


def products_mentioning(graph: Neo4jGraph, phrases) -> list[str]:
    """Tên các sản phẩm mà tên / điểm nổi bật có nêu một trong `phrases`."""
    pattern = _phrase_pattern(phrases)
    return [r["product"] for r in graph.query(MENTIONS + "RETURN node.id AS product", params={"pattern": pattern})] if pattern else []


def search_within(graph: Neo4jGraph, embeddings, query: str, phrases, labels: list[str], k: int) -> list[tuple[Document, float]]:
    """Xếp theo độ giống nghĩa với `query` NGAY TRONG các sản phẩm còn hàng có nêu một trong `phrases`; sản phẩm mang nhãn công
    dụng `labels` đứng trước (đồ trang điểm "che nám" có nêu cụm từ nhưng không mang nhãn Mờ thâm)."""
    rows = graph.query(SEARCH_WITHIN, params={"pattern": _phrase_pattern(phrases), "labels": labels, "k": k,
                                              "embedding": [float(x) for x in embeddings.embed_query(query)]})
    return [(Document(page_content=r["text"], metadata=r["metadata"]), r["score"]) for r in rows]


def build_vector_store(embeddings, graph: Neo4jGraph) -> Neo4jVector:
    """Vector store trên index sản phẩm đã có; dùng lại driver của `graph` thay vì mở kết nối riêng."""
    return Neo4jVector.from_existing_index(
        embedding=embeddings,
        graph=graph,
        index_name=PRODUCT_VECTOR_INDEX,
        keyword_index_name=PRODUCT_KEYWORD_INDEX,
        search_type="hybrid",
        retrieval_query=GRAPH_EXPANSION_QUERY,
    )
