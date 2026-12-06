"""Template Cypher cho routine theo kết quả soi da (AI Skin Mirror)."""

# Ứng viên cho MỘT bước routine: đúng loại sản phẩm của bước, chăm sóc da mặt, còn hàng, trong ngân sách, không chứa hoạt
# chất cần tránh, không nằm trong `exclude`. Điểm = 4·hoạt chất riêng của bước + 3·hoạt chất khớp vấn đề da
# + 2·công dụng khớp + 2·loại da khớp + 1·hợp mọi loại da.
# `hit_*` là LÝ DO gợi ý — lấy thẳng từ đường đi trong graph (Sản phẩm -> Thành phần / Công dụng / Loại da).
SKIN_STEP_CANDIDATES = """
MATCH (p:Product)-[:HAS_CATEGORY]->(c:Category), (p)-[:IN_GROUP]->(:CategoryGroup {id: 'Chăm Sóc Da Mặt'})
WHERE c.id IN $categories AND coalesce(p.in_stock, true) AND p.sale_price IS NOT NULL
  AND ($max_price IS NULL OR p.sale_price <= $max_price)
  AND NOT EXISTS { MATCH (p)-[:CONTAINS_INGREDIENT]->(x:Ingredient) WHERE x.id IN $avoid }
  AND NOT any(rx IN $avoid_names WHERE p.id =~ rx)
  AND (NOT $require_known OR EXISTS { (p)-[:CONTAINS_INGREDIENT]->(:Ingredient) })
  AND NOT p.product_id IN $exclude
WITH p, c,
     [(p)-[:CONTAINS_INGREDIENT]->(i:Ingredient) WHERE i.id IN $bonus | i.id]   AS hit_bonus,
     [(p)-[:CONTAINS_INGREDIENT]->(i:Ingredient) WHERE i.id IN $actives | i.id] AS hit_actives,
     [(p)-[:HAS_BENEFIT]->(b:Benefit) WHERE b.id IN $benefits | b.id]           AS hit_benefits,
     [(p)-[:SUITABLE_FOR]->(s:SkinType) WHERE s.id IN $skin_types | s.id]       AS hit_skin,
     EXISTS { (p)-[:SUITABLE_FOR]->(:SkinType {id: 'Da thường/Mọi loại da'}) } AS all_skin
WITH p, c, hit_bonus, hit_actives, hit_benefits, hit_skin,
     size(hit_bonus) * 4 + size(hit_actives) * 3 + size(hit_benefits) * 2 + size(hit_skin) * 2 + CASE WHEN all_skin THEN 1 ELSE 0 END AS score
WHERE score > 0
RETURN p.product_id AS product_id, p.id AS product, c.id AS category, p.sale_price AS sale_price,
       p.original_price AS original_price, p.rating AS rating, p.volume AS volume,
       [(p)-[:HAS_BRAND]->(b) | b.id][0] AS brand,
       [(p)-[:CONTAINS_INGREDIENT]->(i) | i.id] AS ingredients,
       hit_bonus, hit_actives, hit_benefits, hit_skin, score
ORDER BY score DESC, coalesce(p.sold_count, 0) DESC, coalesce(p.rating, 0) DESC, p.sale_price ASC
LIMIT $limit
"""

# Hồ sơ soi da trong graph: (Customer)-[:HAS_ANALYSIS]->(SkinAnalysis)-[:INDICATES]->(SkinType)
UPSERT_SKIN_ANALYSIS = """
MATCH (c:Customer {id: $customer_id})
MERGE (a:SkinAnalysis {id: $analysis_id})
SET a.created_at = datetime($created_at), a.display_type = $display_type, a.skin_types = $skin_types,
    a.concerns = $concerns, a.acne_total = $acne_total, a.acne_level = $acne_level,
    a.summary = $summary, a.routine = $routine, a.notes = $notes, a.photo_notes = $photo_notes, a.views = $views
MERGE (c)-[:HAS_ANALYSIS]->(a)
WITH a
OPTIONAL MATCH (a)-[old:INDICATES]->()
DELETE old
WITH a
UNWIND $skin_types AS st
MATCH (s:SkinType {id: st})
MERGE (a)-[:INDICATES]->(s)
"""

DELETE_SKIN_ANALYSIS = "MATCH (a:SkinAnalysis {id: $analysis_id}) DETACH DELETE a"

# Loại da chính của lần soi gần nhất trong 60 ngày — mặc định cho build_my_routine khi khách không nêu loại da
LATEST_SKIN_TYPE = """
MATCH (:Customer {id: $customer_id})-[:HAS_ANALYSIS]->(a:SkinAnalysis)
WHERE a.created_at >= datetime() - duration('P60D') AND size(a.skin_types) > 0
RETURN a.skin_types[0] AS skin_type, toString(date(datetime({datetime: a.created_at, timezone: 'Asia/Ho_Chi_Minh'}))) AS date ORDER BY a.created_at DESC LIMIT 1
"""

# Hồ sơ soi da cho agent: lần soi mới nhất + xu hướng mụn của tối đa 6 lần gần nhất (cũ -> mới)
MY_SKIN_PROFILE = """
MATCH (:Customer {id: $customer_id})-[:HAS_ANALYSIS]->(a:SkinAnalysis)
WITH a ORDER BY a.created_at DESC
WITH collect(a)[..6] AS recent
WITH recent WHERE size(recent) > 0                  // chưa soi lần nào -> không trả dòng nào
WITH recent[0] AS last, recent
RETURN last.id AS analysis_id, toString(date(datetime({datetime: last.created_at, timezone: 'Asia/Ho_Chi_Minh'}))) AS date, last.display_type AS display_type,
       last.skin_types AS skin_types, last.concerns AS concerns, last.acne_level AS acne_level, last.summary AS summary,
       last.routine AS routine, last.notes AS notes, coalesce(last.photo_notes, []) AS photo_notes, last.views AS views,
       size(recent) AS analyses,
       [x IN reverse(recent) | {date: toString(date(datetime({datetime: x.created_at, timezone: 'Asia/Ho_Chi_Minh'}))), acne_total: x.acne_total, acne_level: x.acne_level}] AS trend
"""
