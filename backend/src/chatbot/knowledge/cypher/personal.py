"""Template tư vấn cá nhân hoá — mọi truy vấn đều scoped theo `$customer_id` của phiên đăng nhập."""


# Hồ sơ mua sắm CỦA TÔI
# Ba danh sách suy ra (loại da, loại sản phẩm, thương hiệu) xếp từ hay mua nhất: tổng số lần mua nhiều hơn đứng trước,
# hoà thì nhiều sản phẩm khác nhau hơn, vẫn hoà thì theo tên — để cùng một khách luôn ra cùng một thứ tự.
MY_PROFILE = """
MATCH (c:Customer {id: $customer_id})
OPTIONAL MATCH (c)-[:HAS_TIER]->(t:MembershipTier)
CALL (c) {
  MATCH (c)-[pu:PURCHASED]->(p:Product)
  OPTIONAL MATCH (p)-[:HAS_CATEGORY]->(cat:Category)
  WITH p, pu, cat ORDER BY pu.last_purchased DESC LIMIT 8
  RETURN collect({product: p.id, category: cat.id, times_bought: pu.times, last_purchased: toString(pu.last_purchased)}) AS recent_purchases
}
CALL (c) { MATCH (c)-[:PURCHASED]->(p:Product) RETURN count(p) AS purchased_products }
CALL (c) {
  MATCH (c)-[pu:PURCHASED]->(p:Product)-[:SUITABLE_FOR]->(s:SkinType)
  WITH s, count(p) AS n, sum(pu.times) AS times ORDER BY times DESC, n DESC, s.id LIMIT 2
  RETURN collect(s.id) AS inferred_skin_types
}
CALL (c) {
  MATCH (c)-[pu:PURCHASED]->(p:Product)-[:HAS_CATEGORY]->(cat:Category)
  WITH cat, count(p) AS n, sum(pu.times) AS times ORDER BY times DESC, n DESC, cat.id LIMIT 3
  RETURN collect(cat.id) AS favorite_categories
}
CALL (c) {
  MATCH (c)-[pu:PURCHASED]->(p:Product)-[:HAS_BRAND]->(b:Brand)
  WITH b, count(p) AS n, sum(pu.times) AS times ORDER BY times DESC, n DESC, b.id LIMIT 3
  RETURN collect(b.id) AS favorite_brands
}
CALL (c) {
  MATCH (c)-[pu:PURCHASED]->(p:Product) WHERE pu.times >= 2
  RETURN collect(p.id)[..5] AS repurchased
}
RETURN c.id AS customer_id, c.name AS name, t.id AS membership_tier, c.order_count AS completed_orders,
       c.total_spent AS total_spent, toString(c.last_order_date) AS last_order_date,
       purchased_products, inferred_skin_types, favorite_categories, favorite_brands, repurchased, recent_purchases
"""

# Sản phẩm tôi đã mua (lọc từ khoá, lọc theo lần mua gần nhất từ ngày $since)
MY_PURCHASES = """
MATCH (c:Customer {id: $customer_id})-[pu:PURCHASED]->(p:Product)
WHERE $since IS NULL OR pu.last_purchased >= date($since)
OPTIONAL MATCH (p)-[:HAS_CATEGORY]->(cat:Category)
OPTIONAL MATCH (p)-[:HAS_BRAND]->(b:Brand)
WITH p, pu, cat, b
WHERE $keyword IS NULL OR toLower(p.id) CONTAINS toLower($keyword)
   OR toLower(coalesce(cat.id, '')) CONTAINS toLower($keyword) OR toLower(coalesce(b.id, '')) CONTAINS toLower($keyword)
RETURN p.id AS product, cat.id AS category, b.id AS brand, p.sale_price AS sale_price,
       pu.times AS times_bought, pu.quantity AS total_quantity, toString(pu.last_purchased) AS last_purchased
ORDER BY pu.last_purchased DESC
LIMIT $limit
"""

# Gợi ý cá nhân hoá (CF + content-based), loại trừ đồ đã mua
RECOMMEND_FOR_ME = """
MATCH (me:Customer {id: $customer_id})
CALL (me) {
  MATCH (me)-[:PURCHASED]->(:Product)<-[:PURCHASED]-(other:Customer)-[:PURCHASED]->(rec:Product)
  WHERE other <> me AND NOT EXISTS { (me)-[:PURCHASED]->(rec) } AND coalesce(rec.in_stock, true)
  WITH rec, count(DISTINCT other) AS n
  RETURN collect({rec: rec, score: n * 3, reason: 'khách có gu giống bạn cũng mua'}) AS cf
}
CALL (me) {
  MATCH (me)-[:PURCHASED]->(mine:Product)-[:HAS_CATEGORY]->(cat:Category)<-[:HAS_CATEGORY]-(rec:Product)
  WHERE NOT EXISTS { (me)-[:PURCHASED]->(rec) } AND coalesce(rec.rating, 0) >= 4.8 AND coalesce(rec.in_stock, true)
  OPTIONAL MATCH (mine)-[:HAS_BRAND]->(b:Brand)<-[:HAS_BRAND]-(rec)
  WITH rec, count(DISTINCT cat) AS n_cat, count(DISTINCT b) AS n_brand
  ORDER BY n_brand DESC, n_cat DESC, rec.rating DESC LIMIT 300
  RETURN collect({rec: rec, score: n_cat + 2 * n_brand, reason: 'cùng loại / thương hiệu bạn đã mua'}) AS cb
}
UNWIND cf + cb AS cand
WITH me, cand.rec AS rec, sum(cand.score) AS score, collect(DISTINCT cand.reason) AS reasons
WHERE ($category IS NULL OR EXISTS {
        MATCH (rec)-[:HAS_CATEGORY]->(c:Category) WHERE toLower(c.id) CONTAINS toLower($category) })
  AND ($brand IS NULL OR EXISTS {
        MATCH (rec)-[:HAS_BRAND]->(b:Brand) WHERE toLower(b.id) CONTAINS toLower($brand) })
  AND ($max_price IS NULL OR rec.sale_price <= $max_price)
RETURN rec.id AS product,
       [(rec)-[:HAS_CATEGORY]->(c) | c.id][0] AS category,
       [(rec)-[:HAS_BRAND]->(b) | b.id][0]    AS brand,
       rec.sale_price AS sale_price, rec.rating AS rating,
       [(rec)-[:SUITABLE_FOR]->(s) | s.id]    AS skin_types,
       [(rec)-[:HAS_BENEFIT]->(bn) | bn.id][..2] AS benefits,
       score, reasons
ORDER BY score DESC, coalesce(rec.rating, 0) DESC, rec.sale_price ASC
LIMIT $limit
"""

# Xác định sản phẩm "neo"
ANCHOR_BY_NAME = """
MATCH (p:Product) WHERE toLower(p.id) CONTAINS toLower($name)
RETURN p.id AS product ORDER BY size(p.id) ASC LIMIT 1
"""
ANCHOR_RECENT = """
MATCH (c:Customer {id: $customer_id})-[pu:PURCHASED]->(p:Product)
RETURN p.id AS product ORDER BY pu.last_purchased DESC LIMIT 5
"""

# Sản phẩm dùng kèm / bước tiếp theo
COMPLEMENTARY_PRODUCTS = """
OPTIONAL MATCH (me:Customer {id: $customer_id})
WITH me
MATCH (a:Product) WHERE a.id IN $anchors
WITH me, collect(DISTINCT a) AS anchors
CALL (anchors) {
  UNWIND anchors AS a
  MATCH (a)-[r:BOUGHT_TOGETHER]->(rec:Product)
  WITH rec, sum(r.orders) AS n, collect(DISTINCT a.id)[0] AS with_product
  RETURN collect({rec: rec, score: n * 3, reason: 'khách mua "' + left(with_product, 45) + '" thường mua kèm'}) AS cf
}
CALL (anchors) {
  UNWIND anchors AS a
  MATCH (a)-[:HAS_CATEGORY]->(:Category)-[:ROUTINE_STEP]->(sa:RoutineStep)
  MATCH (rec:Product)-[:HAS_CATEGORY]->(:Category)-[:ROUTINE_STEP]->(sr:RoutineStep)
  WHERE sr <> sa AND coalesce(rec.rating, 0) >= 4.8 AND coalesce(rec.in_stock, true)
    AND EXISTS { (rec)-[:IN_GROUP]->(:CategoryGroup {id: 'Chăm Sóc Da Mặt'}) }
  OPTIONAL MATCH (a)-[:SUITABLE_FOR]->(s:SkinType)<-[:SUITABLE_FOR]-(rec)
  OPTIONAL MATCH (a)-[:HAS_BRAND]->(b:Brand)<-[:HAS_BRAND]-(rec)
  WITH rec, sr, count(DISTINCT s) AS same_skin, count(DISTINCT b) AS same_brand
  WHERE same_skin > 0 OR same_brand > 0
  WITH rec, sr, same_skin, same_brand ORDER BY same_brand DESC, same_skin DESC, rec.rating DESC LIMIT 300
  RETURN collect({rec: rec, score: 2 * same_skin + 3 * same_brand,
                  reason: 'bước "' + sr.id + '" cùng loại da' + CASE WHEN same_brand > 0 THEN ' và cùng thương hiệu' ELSE '' END
                          + ' với sản phẩm bạn đang dùng'}) AS cb
}
UNWIND cf + cb AS cand
WITH me, anchors, cand.rec AS rec, sum(cand.score) AS score, collect(DISTINCT cand.reason)[..2] AS reasons
WHERE NOT rec IN anchors
  AND coalesce(rec.in_stock, true)            // cả nhánh mua kèm lẫn nhánh routine: chỉ hàng còn bán
  AND NOT EXISTS { (me)-[:PURCHASED]->(rec) }
  AND ($category IS NULL OR EXISTS {
        MATCH (rec)-[:HAS_CATEGORY]->(c:Category) WHERE toLower(c.id) CONTAINS toLower($category) })
  AND ($max_price IS NULL OR rec.sale_price <= $max_price)
RETURN rec.id AS product,
       [(rec)-[:HAS_CATEGORY]->(c) | c.id][0] AS category,
       [(rec)-[:HAS_CATEGORY]->(:Category)-[:ROUTINE_STEP]->(st) | st.id][0] AS routine_step,
       [(rec)-[:HAS_BRAND]->(b) | b.id][0] AS brand,
       rec.sale_price AS sale_price, rec.rating AS rating,
       [(rec)-[:SUITABLE_FOR]->(s) | s.id] AS skin_types,
       score, reasons
ORDER BY score DESC, coalesce(rec.rating, 0) DESC, rec.sale_price ASC
LIMIT $limit
"""

# Routine chăm sóc da mặt theo từng bước
ROUTINE_FOR_ME = """
OPTIONAL MATCH (me:Customer {id: $customer_id})
CALL (me) {
  OPTIONAL MATCH (me)-[:PURCHASED]->(:Product)-[:SUITABLE_FOR]->(s:SkinType)
  WITH s, count(*) AS n ORDER BY n DESC LIMIT 1
  RETURN s.id AS inferred_skin
}
WITH me, coalesce($skin_type, inferred_skin, 'Da thường/Mọi loại da') AS skin
MATCH (st:RoutineStep)
OPTIONAL CALL (me, st) {
  MATCH (me)-[pu:PURCHASED]->(p:Product)-[:HAS_CATEGORY]->(:Category)-[:ROUTINE_STEP]->(st)
  RETURN p.id AS owned ORDER BY pu.last_purchased DESC LIMIT 1
}
OPTIONAL CALL (me, st, skin) {
  MATCH (p:Product)-[:HAS_CATEGORY]->(:Category)-[:ROUTINE_STEP]->(st), (p)-[:IN_GROUP]->(:CategoryGroup {id: 'Chăm Sóc Da Mặt'})
  WHERE ($max_price IS NULL OR p.sale_price <= $max_price)
    AND NOT EXISTS { (me)-[:PURCHASED]->(p) } AND coalesce(p.in_stock, true)
    AND coalesce(p.rating, 0) >= 4.8
  WITH p,
       CASE WHEN EXISTS { (p)-[:SUITABLE_FOR]->(:SkinType {id: skin}) } THEN 2
            WHEN EXISTS { (p)-[:SUITABLE_FOR]->(:SkinType {id: 'Da thường/Mọi loại da'}) } THEN 1 ELSE 0 END AS skin_match,
       size([(me)-[:PURCHASED]->(:Product)-[:HAS_BRAND]->(b:Brand)<-[:HAS_BRAND]-(p) | 1]) AS brand_affinity,
       size([(p)<-[:PURCHASED]-() | 1]) AS buyers
  ORDER BY skin_match DESC, brand_affinity DESC, coalesce(p.rating, 0) DESC, buyers DESC, p.sale_price ASC
  LIMIT 2
  RETURN collect({product: p.id, brand: [(p)-[:HAS_BRAND]->(b) | b.id][0], sale_price: p.sale_price, rating: p.rating,
                  skin_match: skin_match, brand_affinity: brand_affinity}) AS suggestions
}
RETURN st.step AS step, st.id AS routine_step, skin AS skin_type_used, owned AS already_have, suggestions
ORDER BY step
"""
