"""Áp thay đổi của bảng sản phẩm (nhãn công dụng, mô tả công dụng, nhóm thành phần hay bị tránh, xuất xứ) vào hệ đang chạy mà
KHÔNG dựng lại đồ thị — đồ thị có ghi nhớ của khách và kết quả phân tích da nên không chạy `chatbot build-kg`.

Nguồn: data/seed/products.xlsx do `chatbot prepare-data` sinh ra (sau lệnh đó phải chép lại data/seed/customers.json từ bản sao
lưu, vì lệnh ghi đè file này). Cập nhật PostgreSQL, Neo4j, `Product.text`, rồi nhúng lại; mỗi bước có kiểm chứng. Chạy từ backend/:

    uv run python ../data/apply_catalog_changes.py
"""
import sys

import pandas as pd
import psycopg

sys.path.insert(0, "src")
from chatbot.core.config import get_settings  # noqa: E402
from chatbot.knowledge import indexing  # noqa: E402
from chatbot.knowledge.client import get_graph  # noqa: E402
from chatbot.knowledge.graph_build import split_benefits  # noqa: E402
from chatbot.seeding.enrich import BENEFIT_TAGS  # noqa: E402

seed = pd.read_excel("../data/seed/products.xlsx")
seed = seed.astype(object).where(seed.notna(), None)      # ô trống -> None (để nguyên NaN thì PostgreSQL ghi thành chữ "NaN")
wanted = {r["product_name_vn"]: (r["benefits"], r["highlights"], r["contains"], r["full_ingredients"] is not None)
          for r in seed.to_dict("records")}
origins = dict(zip(seed["product_name_vn"], seed["origin"], strict=True))

# PostgreSQL: khớp 1:1 theo tên rồi cập nhật hai cột
with psycopg.connect(get_settings().postgres_uri) as conn:
    current = dict(conn.execute("SELECT product_name_vn, product_id FROM products").fetchall())
    assert set(current) == set(wanted) and len(current) == len(wanted) == len(seed), "tên sản phẩm không khớp 1:1 với file seed"
    conn.cursor().executemany("UPDATE products SET benefits = %s, highlights = %s, contains = %s WHERE product_name_vn = %s",
                              [(b, h, c, name) for name, (b, h, c, _) in wanted.items()])
    conn.cursor().executemany("UPDATE products SET origin = %s WHERE product_name_vn = %s AND origin IS DISTINCT FROM %s",
                              [(o, name, o) for name, o in origins.items()])
    conn.commit()
    origin_rows = conn.execute("SELECT product_id, origin FROM products").fetchall()
    rows = conn.execute("SELECT product_id, benefits, highlights, contains, full_ingredients IS NOT NULL FROM products").fetchall()
print(f"PostgreSQL: {len(rows)} sản phẩm đã cập nhật benefits / highlights / contains")

# Neo4j: liên kết HAS_BENEFIT chỉ tới nhãn chuẩn; highlights là thuộc tính của Product
# contains: chỉ ghi khi có bảng thành phần đầy đủ ([] = không chứa nhóm thành phần hay bị tránh nào; null = không rõ)
batch = [{"pid": pid, "labels": split_benefits(b), "highlights": split_benefits(h), "contains": split_benefits(c) if known else None}
         for pid, b, h, c, known in rows]
assert all(set(r["labels"]) <= set(BENEFIT_TAGS) for r in batch), "có nhãn ngoài từ vựng"
g = get_graph()
g.query("MATCH (:Product)-[r:HAS_BENEFIT]->(:Benefit) DELETE r")
g.query("""UNWIND $rows AS r MATCH (p:Product {product_id: r.pid})
           SET p.highlights = CASE WHEN size(r.highlights) > 0 THEN r.highlights ELSE null END, p.contains = r.contains
           WITH p, r UNWIND r.labels AS label MERGE (b:Benefit {id: label}) MERGE (p)-[:HAS_BENEFIT]->(b)""", params={"rows": batch})
orphans = g.query("MATCH (b:Benefit) WHERE NOT (b)<-[:HAS_BENEFIT]-() DETACH DELETE b RETURN count(*) AS n")[0]["n"]
print(f"Neo4j: xoá {orphans} nút Benefit không còn sản phẩm nào")

# Xuất xứ: bỏ liên kết của sản phẩm không còn xuất xứ trong file seed, rồi dọn cạnh thương hiệu và nút mồ côi
g.query("""UNWIND $rows AS r MATCH (p:Product {product_id: r.pid})
           OPTIONAL MATCH (p)-[old:HAS_ORIGIN]->(o:Origin) WHERE r.origin IS NULL OR o.id <> r.origin DELETE old
           WITH p, r WHERE r.origin IS NOT NULL MERGE (o:Origin {id: r.origin}) MERGE (p)-[:HAS_ORIGIN]->(o)""",
        params={"rows": [{"pid": pid, "origin": origin} for pid, origin in origin_rows]})
g.query("MATCH (b:Brand)-[r:ORIGINATES_FROM]->(o:Origin) WHERE NOT (b)<-[:HAS_BRAND]-(:Product)-[:HAS_ORIGIN]->(o) DELETE r")
g.query("MATCH (o:Origin) WHERE NOT (o)<-[:HAS_ORIGIN]-() DETACH DELETE o")
in_graph = {r["pid"]: r["origin"] for r in g.query(
    "MATCH (p:Product) RETURN p.product_id AS pid, [(p)-[:HAS_ORIGIN]->(o) | o.id] AS origin")}
assert all(in_graph[pid] == ([origin] if origin else []) for pid, origin in origin_rows), "xuất xứ trong đồ thị lệch PostgreSQL"
print(f"Xuất xứ: {sum(1 for _, o in origin_rows if o)} / {len(origin_rows)} sản phẩm có xuất xứ, đồ thị khớp PostgreSQL")

# Kiểm tra: đồ thị = PostgreSQL
got = {r["pid"]: (set(r["labels"]), r["highlights"] or [], r["contains"]) for r in g.query(
    "MATCH (p:Product) RETURN p.product_id AS pid, [(p)-[:HAS_BENEFIT]->(b) | b.id] AS labels, p.highlights AS highlights, "
    "p.contains AS contains")}
bad = [r["pid"] for r in batch if got.get(r["pid"]) != (set(r["labels"]), r["highlights"], r["contains"])]
nodes = {r["b"] for r in g.query("MATCH (b:Benefit) RETURN b.id AS b")}
assert not bad, f"{len(bad)} sản phẩm lệch giữa đồ thị và PostgreSQL: {bad[:5]}"
assert nodes <= set(BENEFIT_TAGS), nodes - set(BENEFIT_TAGS)
print(f"Kiểm tra: {len(batch)} sản phẩm khớp; {len(nodes)} nút Benefit, đều thuộc từ vựng {len(BENEFIT_TAGS)} nhãn")

# Product.text đổi -> nhúng lại (ensure_indexes thấy embedding cũ không khớp văn bản mới thì xoá)
print("Product.text:", indexing.build_product_text(), "sản phẩm")
print("embedding bị xoá để nhúng lại:", indexing.clear_embeddings())
indexing.ensure_indexes()
print("đã nhúng:", indexing.embed_products(show_progress=False), "sản phẩm")
