"""Template sản phẩm (ai cũng dùng được): lọc đa tiêu chí, hồ sơ 1-hop của một sản phẩm, sản phẩm tương tự."""


# Lọc sản phẩm đa tiêu chí (tham số nào None thì bỏ qua)
FILTER_PRODUCTS = """
MATCH (p:Product)
WHERE coalesce(p.in_stock, true)          // chỉ gợi ý hàng còn bán được
  AND ($brand IS NULL OR EXISTS {
        MATCH (p)-[:HAS_BRAND]->(b:Brand) WHERE toLower(b.id) CONTAINS toLower($brand) })
  AND ($origin IS NULL OR EXISTS {
        MATCH (p)-[:HAS_ORIGIN]->(o:Origin) WHERE toLower(o.id) CONTAINS toLower($origin) })
  AND ($skin_type IS NULL OR EXISTS {
        MATCH (p)-[:SUITABLE_FOR]->(s:SkinType) WHERE toLower(s.id) CONTAINS toLower($skin_type) })
  AND ($benefits IS NULL OR EXISTS {       // nhãn công dụng CHUẨN (tool đã đổi cách khách gọi sang nhãn): khớp đúng nhãn
        MATCH (p)-[:HAS_BENEFIT]->(bn:Benefit) WHERE bn.id IN $benefits })
  AND ($price_segment IS NULL OR EXISTS {
        MATCH (p)-[:IN_PRICE_SEGMENT]->(ps:PriceSegment) WHERE ps.id = $price_segment })
  AND ($category IS NULL OR EXISTS {
        MATCH (p)-[:HAS_CATEGORY]->(c:Category) WHERE toLower(c.id) CONTAINS toLower($category) })
  AND ($category_group IS NULL OR EXISTS {
        MATCH (p)-[:IN_GROUP]->(g:CategoryGroup) WHERE toLower(g.id) CONTAINS toLower($category_group) })
  AND ($ingredients IS NULL OR all(x IN $ingredients WHERE EXISTS {
        MATCH (p)-[:CONTAINS_INGREDIENT]->(i:Ingredient) WHERE toLower(i.id) CONTAINS toLower(x) }))
  AND ($min_price  IS NULL OR p.sale_price >= $min_price)
  AND ($max_price  IS NULL OR p.sale_price <= $max_price)
  AND ($min_rating IS NULL OR p.rating     >= $min_rating)
  AND ($free_of IS NULL OR (p.contains IS NOT NULL AND none(x IN $free_of WHERE x IN p.contains)))   // "không chứa cồn..."
  AND ($only IS NULL OR p.id IN $only)     // nhu cầu hẹp / công dụng chưa có nhãn: chỉ sản phẩm có nêu đúng cụm từ khách nói
  AND NOT p.id IN coalesce($exclude, [])  // sản phẩm đã giới thiệu (khách hỏi "thêm / khác") / khách báo không hợp
  AND NOT EXISTS {                         // thành phần khách đã báo dị ứng
        MATCH (p)-[:CONTAINS_INGREDIENT]->(ai:Ingredient) WHERE toLower(ai.id) IN [x IN coalesce($without, []) | toLower(x)] }
RETURN p.id AS product,
       p.sale_price AS sale_price,
       p.rating     AS rating,
       p.volume     AS volume,
       p.variant_names AS variant_names,
       p.min_price  AS min_price,
       [(p)-[:HAS_CATEGORY]->(c) | c.id][0]                 AS category,
       [(p)-[:HAS_BRAND]->(b) | b.id][0]                    AS brand,
       [(p)-[:IN_PRICE_SEGMENT]->(ps) | ps.id][0]           AS price_segment,
       [(p)-[:SUITABLE_FOR]->(s) | s.id]                    AS skin_types,
       [(p)-[:CONTAINS_INGREDIENT]->(i) | i.id][..6]        AS ingredients,
       [(p)-[:HAS_BENEFIT]->(bn) | bn.id]                   AS benefits,
       size([(p)<-[:PURCHASED]-() | 1])                     AS buyers,
       p.sold_count AS sold_count
ORDER BY CASE WHEN any(x IN benefits WHERE x IN coalesce($prefer, [])) THEN 1 ELSE 0 END DESC,   // nhãn ứng với nhu cầu hẹp đứng trước
         CASE $sort_by WHEN 'buyers' THEN buyers ELSE 0 END DESC,
         CASE $sort_by WHEN 'buyers' THEN coalesce(p.sold_count, 0) ELSE 0 END DESC,
         CASE $sort_by WHEN 'price_asc' THEN -coalesce(p.sale_price, 0) ELSE 0 END DESC,
         coalesce(p.rating, 0) DESC, buyers DESC, coalesce(p.sold_count, 0) DESC, coalesce(p.sale_price, 0) ASC
LIMIT $limit
"""

# Hồ sơ đầy đủ 1-hop của một sản phẩm
PRODUCT_PROFILE = """
MATCH (p:Product)
WHERE toLower(p.id) CONTAINS toLower($name) OR p.product_id = $name
WITH p ORDER BY size(p.id) ASC LIMIT $limit
RETURN p.id AS product,
       p {.product_id, .name_en, .volume, .original_price, .sale_price, .rating, .usage_instructions,
          .in_stock, .sold_count, .variants, .highlights, .contains, .product_url} AS attributes,
       [(p)-[:HAS_CATEGORY]->(c) | c.id][0]           AS category,
       [(p)-[:HAS_BRAND]->(b) | b.id][0]              AS brand,
       [(p)-[:HAS_ORIGIN]->(o) | o.id][0]             AS origin,
       [(p)-[:IN_PRICE_SEGMENT]->(ps) | ps.id][0]     AS price_segment,
       [(p)-[:SUITABLE_FOR]->(s) | s.id]              AS skin_types,
       [(p)-[:CONTAINS_INGREDIENT]->(i) | i.id]       AS ingredients,
       [(p)-[:HAS_BENEFIT]->(bn) | bn.id]             AS benefits,
       size([(p)<-[:PURCHASED]-() | 1])               AS buyers
"""

# Gợi ý sản phẩm tương tự bằng traversal (thế mạnh riêng của graph)
SIMILAR_PRODUCTS = """
MATCH (p:Product) WHERE toLower(p.id) CONTAINS toLower($name)
WITH p ORDER BY size(p.id) ASC LIMIT 1
MATCH (p)-[:CONTAINS_INGREDIENT]->(i:Ingredient)<-[:CONTAINS_INGREDIENT]-(other:Product)
WHERE other <> p AND coalesce(other.in_stock, true)
  AND (NOT coalesce($cheaper, false) OR other.sale_price < p.sale_price)   // "rẻ hơn X": chỉ sản phẩm giá thấp hơn X
OPTIONAL MATCH (p)-[:HAS_BENEFIT]->(bn:Benefit)<-[:HAS_BENEFIT]-(other)
OPTIONAL MATCH (p)-[:SUITABLE_FOR]->(s:SkinType)<-[:SUITABLE_FOR]-(other)
WITH p, other,
     count(DISTINCT i)  AS shared_ingredients,
     count(DISTINCT bn) AS shared_benefits,
     count(DISTINCT s)  AS shared_skin_types
// "tương tự / thay thế" = CÙNG LOẠI trước (sữa rửa mặt -> sữa rửa mặt), khác loại chỉ lấp chỗ trống
WITH p, other, shared_ingredients, shared_benefits, shared_skin_types,
     EXISTS { (p)-[:HAS_CATEGORY]->(:Category)<-[:HAS_CATEGORY]-(other) } AS same_category
RETURN p.id     AS reference_product,
       p.sale_price AS reference_price,
       other.id AS product,
       other.sale_price AS sale_price,
       other.original_price AS original_price,
       other.rating     AS rating,
       same_category, shared_ingredients, shared_benefits, shared_skin_types,
       shared_ingredients * 3 + shared_benefits * 2 + shared_skin_types AS similarity_score
ORDER BY same_category DESC, similarity_score DESC, coalesce(other.rating, 0) DESC
LIMIT $limit
"""
