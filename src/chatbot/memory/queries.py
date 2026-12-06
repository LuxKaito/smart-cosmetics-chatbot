"""Memory graph — trí nhớ dài hạn bi-temporal, dùng chung một Neo4j với knowledge graph nghiệp vụ (theo Zep/Graphiti, arXiv 2501.13956):

    (:Customer)-[:HAS_EPISODE]->(:Episode {at, user_text})
    (:Episode)-[:MENTIONS]->(:UserFact {kind, topic, text, valid_from, valid_to, recorded_at, confidence, embedding})
    (:UserFact)-[:ABOUT]->(:Ingredient | :SkinType | :Category | :Brand | :Benefit | :Product)

Fact mới cùng `kind+topic` nhưng khác nội dung -> fact cũ bị đóng `valid_to`, không xoá. Mỗi lượt, ghi nhớ còn hiệu lực (MEM_OPEN)
được đưa vào lời dặn của Advisor và dữ liệu chấm; tool `recall_user_facts` (MEM_RECALL) xếp ghi nhớ theo độ giống với chủ đề hỏi.
"""
from functools import lru_cache

from chatbot.knowledge.client import get_graph


@lru_cache
def ensure_memory_schema() -> None:
    """Constraint của memory graph (IF NOT EXISTS); mỗi tiến trình chỉ chạy một lần, ở lần dùng trí nhớ đầu tiên. Không cần
    vector index: recall chỉ so độ giống trên vài chục ghi nhớ của MỘT khách."""
    graph = get_graph()
    graph.query("CREATE CONSTRAINT episode_id IF NOT EXISTS FOR (e:Episode) REQUIRE e.id IS UNIQUE")
    graph.query("CREATE CONSTRAINT userfact_id IF NOT EXISTS FOR (f:UserFact) REQUIRE f.id IS UNIQUE")


# Đóng fact mở cùng kind+topic khi có fact mới khác nội dung (bi-temporal: không xoá). Fact của CÙNG tin nhắn ($eid) không đóng
# nhau: "da mình dầu và đang bị mụn" là hai fact cùng đúng.
MEM_CLOSE_CONFLICT = """
MATCH (c:Customer {id: $customer_id})-[:HAS_EPISODE]->(ep:Episode)-[:MENTIONS]->(old:UserFact)
WHERE old.valid_to IS NULL AND old.kind = $kind AND old.text <> $text AND ep.id <> $eid
  AND (old.topic = $topic OR $kind = 'skin_state')
SET old.valid_to = datetime($at), old.closed_by = $text
RETURN count(old) AS closed
"""

MEM_EPISODE = """
MATCH (c:Customer {id: $customer_id})
CREATE (e:Episode {id: $eid, at: datetime($at), user_text: left($user_text, 500)})
CREATE (c)-[:HAS_EPISODE]->(e)
RETURN e.id AS eid
"""

MEM_FACT = """
MATCH (e:Episode {id: $eid})
CREATE (f:UserFact {id: $fid, kind: $kind, topic: $topic, text: $text, confidence: $confidence,
                    valid_from: datetime($at), recorded_at: datetime($at), embedding: $embedding})
CREATE (e)-[:MENTIONS]->(f)
RETURN f.id AS fid
"""

MEM_ABOUT = """
MATCH (f:UserFact {id: $fid})
UNWIND $abouts AS aid
MATCH (t) WHERE t.id = aid AND (t:Ingredient OR t:SkinType OR t:Category OR t:Brand OR t:Benefit OR t:Product)
MERGE (f)-[:ABOUT]->(t)
RETURN count(t) AS linked
"""

# Recall: ghi nhớ CÒN HIỆU LỰC của đúng khách, xếp theo độ giống với chủ đề hỏi. Lọc theo khách TRƯỚC rồi mới tính độ giống
# (mỗi khách chỉ vài chục ghi nhớ): tìm top-k trên chỉ mục chung của mọi khách rồi mới lọc sẽ bỏ sót ghi nhớ của khách này.
MEM_RECALL = """
MATCH (:Customer {id: $customer_id})-[:HAS_EPISODE]->(:Episode)-[:MENTIONS]->(node:UserFact)
WHERE node.valid_to IS NULL
WITH node, vector.similarity.cosine(node.embedding, $qvec) AS score
RETURN node.text AS text, node.kind AS kind,
       toString(date(datetime({datetime: node.valid_from, timezone: 'Asia/Ho_Chi_Minh'}))) AS since, round(score, 3) AS score,
       [(node)-[:ABOUT]->(t) | labels(t)[0] + ': ' + t.id] AS about
ORDER BY score DESC LIMIT $k
"""

MEM_ALLERGIES = """
MATCH (:Customer {id: $customer_id})-[:HAS_EPISODE]->(:Episode)-[:MENTIONS]->(f:UserFact {kind: 'allergy'})
WHERE f.valid_to IS NULL
RETURN f.text AS text, [(f)-[:ABOUT]->(t) | t.id] AS about
"""

# Ghi nhớ còn hiệu lực đưa vào lời dặn mỗi lượt: dị ứng trước, rồi mới nhất trước
MEM_OPEN = """
MATCH (:Customer {id: $cid})-[:HAS_EPISODE]->(:Episode)-[:MENTIONS]->(f:UserFact)
WHERE f.valid_to IS NULL
RETURN f.kind AS kind, f.text AS text
ORDER BY CASE f.kind WHEN 'allergy' THEN 0 ELSE 1 END, f.valid_from DESC
LIMIT $limit
"""
MEM_KIND_LABELS = {"allergy": "dị ứng", "skin_state": "tình trạng da", "preference": "sở thích", "goal": "mục tiêu",
                   "feedback": "phản hồi sản phẩm"}


def open_facts(customer_id: str | None, limit: int = 20) -> list[str]:
    """Ghi nhớ còn hiệu lực của khách, mỗi dòng "[loại] nội dung" (rỗng với khách vãng lai / chưa có ghi nhớ)."""
    if not customer_id:
        return []
    rows = get_graph().query(MEM_OPEN, params={"cid": customer_id, "limit": limit})
    return [f"[{MEM_KIND_LABELS.get(r['kind'], r['kind'])}] {r['text']}" for r in rows]

# Danh sách ghi nhớ CÒN HIỆU LỰC của một khách, cho mục "Ghi nhớ của bạn" (mới nhất trước). `since` là thời điểm đầy đủ (UTC):
# trang web tự đổi sang giờ Việt Nam; cắt date() theo UTC làm ghi nhớ sau nửa đêm hiện thành ngày hôm trước.
MEM_LIST = """
MATCH (:Customer {id: $customer_id})-[:HAS_EPISODE]->(:Episode)-[:MENTIONS]->(f:UserFact)
WHERE f.valid_to IS NULL
RETURN f.id AS id, f.kind AS kind, f.text AS text, toString(f.valid_from) AS since,
       [(f)-[:ABOUT]->(t) | t.id] AS about
ORDER BY f.valid_from DESC
"""

MEM_EXISTS = """
MATCH (:Customer {id: $customer_id})-[:HAS_EPISODE]->(:Episode)-[:MENTIONS]->(f:UserFact {id: $fact_id})
RETURN count(f) AS n
"""

# Xoá MỘT ghi nhớ của đúng khách này (ghi nhớ của khách khác không khớp MATCH); tập hội thoại hết ghi nhớ thì xoá theo
MEM_DELETE_ONE = """
MATCH (:Customer {id: $customer_id})-[:HAS_EPISODE]->(e:Episode)-[:MENTIONS]->(f:UserFact {id: $fact_id})
DETACH DELETE f
WITH e WHERE NOT (e)-[:MENTIONS]->()
DETACH DELETE e
"""
