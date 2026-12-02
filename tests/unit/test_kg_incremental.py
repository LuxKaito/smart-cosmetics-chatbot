"""`sync_products` (chatbot sync-kg): ghi lại từng sản phẩm đúng như build-kg mà không xoá đồ thị. Neo4j, model embedding và
PostgreSQL đều là đồ giả — test này không bao giờ nối tới dữ liệu thật."""
import json
import logging

import pytest
from typer.testing import CliRunner

from chatbot.cli import app
from chatbot.knowledge import graph_build, incremental, indexing

DIM = 1024


def product_row(**overrides) -> dict:
    """Một dòng `products` như `read_rows` trả về (cột build-kg đọc + is_active)."""
    row = {
        "product_id": "SP000001", "product_name_vn": "Kem Dưỡng Ẩm A", "product_name_en": "Moisturizer A",
        "benefits": "Dưỡng ẩm; Làm dịu", "highlights": "Không cồn; Cấp ẩm 72h", "volume": "50ml", "brand": "Brand A",
        "origin": "Hàn Quốc", "skin_type": "Da khô, Da nhạy cảm", "original_price": 300000, "sale_price": 250000, "rating": 4.8,
        "main_ingredients": "Ceramide, Hyaluronic Acid", "usage_instructions": "Thoa sáng tối", "category": "Kem dưỡng da mặt",
        "category_group": "Chăm sóc da mặt", "stock_quantity": 12, "sold_count": 40, "variant_names": "30ml | 50ml",
        "product_url": "https://shop.example/products/kem-a", "contains": "", "full_ingredients": "Water, Ceramide NP",
        "variants": ["30ml: 150.000đ, còn hàng", "50ml: 250.000đ, còn hàng"], "min_price": 150000, "is_active": True,
    }
    return {**row, **overrides}


class FakeEmbeddings:
    def __init__(self, dim: int = DIM):
        self.dim, self.documents = dim, []

    def embed_query(self, text):
        return [0.0] * self.dim

    def embed_documents(self, texts):
        self.documents.append(list(texts))
        return [[0.5] * self.dim for _ in texts]


class FakeGraph:
    """Ghi lại mọi truy vấn; trả kết quả tối thiểu theo từng loại truy vấn của incremental.py / indexing.py."""

    def __init__(self, index_dim: int | None = DIM, conflicts: list | None = None, bounds=(150_000.0, 500_000.0),
                 stored: dict | None = None, rebuilt: dict | None = None):
        self.index_dim, self.conflicts, self.bounds = index_dim, conflicts or [], bounds
        self.queries, self.documents = [], []
        # Product.text / có embedding hay chưa TRƯỚC khi ghi (mặc định: node chưa có gì) và text SAU khi ghi lại.
        self.stored, self.rebuilt = stored or {}, rebuilt or {}
        self.text_reads = 0

    def query(self, cypher, params=None):
        params = params or {}
        self.queries.append((cypher, params))
        assert "DETACH DELETE" not in cypher.upper(), cypher
        if "SHOW INDEXES" in cypher:
            return [{"dim": self.index_dim}] if self.index_dim else []
        if cypher is graph_build.READ_PRICE_BOUNDS:
            return graph_build.segment_rows(self.bounds) if self.bounds else []
        if cypher is incremental.FIND_NAME_CONFLICTS:
            return self.conflicts
        if cypher is incremental.RENAME_NODES:
            return [{"renamed": 0}]
        if cypher in (incremental.SET_PRODUCT_PROPERTIES, incremental.DROP_STALE_EDGES):
            return [{"n": len(params["rows"])}]
        if cypher is incremental.READ_TEXT_STATE:
            self.text_reads += 1
            if self.text_reads == 1:
                return [{"product_id": pid, "text": text, "embedded": True} for pid, text in self.stored.items()
                        if pid in params["ids"]]
            return [{"product_id": pid, "text": self.rebuilt.get(pid, f"Sản phẩm của {pid}"), "embedded": pid in self.stored}
                    for pid in params["ids"]]
        if cypher is indexing.BUILD_PRODUCT_TEXT_FOR:
            return [{"products_updated": len(params["product_ids"])}]
        if "RETURN elementId(p) AS eid, p.text AS text" in cypher:
            return [{"eid": f"eid-{pid}", "text": f"Sản phẩm của {pid}"} for pid in params["ids"]]
        if "setNodeVectorProperty" in cypher:
            assert all(len(row["embedding"]) == DIM for row in params["data"])
            return [{"n": len(params["data"])}]
        raise AssertionError(f"truy vấn không lường trước: {cypher}")

    def add_graph_documents(self, docs, include_source=False, baseEntityLabel=False):
        assert not include_source and not baseEntityLabel             # đúng cách build-kg gọi
        self.documents.extend(docs)

    def calls(self, cypher):
        return [p for q, p in self.queries if q is cypher]


def run(rows, graph=None, embeddings=None, ids=None):
    graph, embeddings = graph or FakeGraph(), embeddings or FakeEmbeddings()
    ids = ids if ids is not None else [r["product_id"] for r in rows]
    by_id = {r["product_id"]: r for r in rows}
    result = incremental.sync_products(ids, graph=graph, embeddings=embeddings,
                                       reader=lambda wanted: [dict(by_id[i]) for i in wanted if i in by_id])
    return result, graph, embeddings


def test_writes_exactly_the_build_kg_document_and_all_properties():
    row = product_row(highlights=None, rating=None)                # thuộc tính vắng mặt phải bị XOÁ khỏi node cũ
    result, graph, embeddings = run([row])
    assert result == {"updated": 1, "deactivated": 0, "missing": []}

    assert graph.documents == [graph_build.product_to_graph_document(product_row(highlights=None, rating=None), (150_000.0, 500_000.0))]
    (props_call,) = graph.calls(incremental.SET_PRODUCT_PROPERTIES)
    params = props_call["rows"][0]
    assert params["name"] == "Kem Dưỡng Ẩm A" and params["product_id"] == "SP000001"
    assert set(params["props"]) == set(graph_build.PRODUCT_PROPERTY_KEYS)
    assert params["props"]["highlights"] is None and params["props"]["rating"] is None
    assert params["props"]["in_stock"] is True and params["props"]["sale_price"] == 250000
    assert params["props"]["product_url"] == "https://shop.example/products/kem-a"
    assert not {"id", "text", "embedding"} & set(params["props"])  # id đổi riêng ở RENAME_NODES; text / embedding tính lại sau
    assert sorted(params["keep"]) == sorted([
        "HAS_BRAND|Brand A", "HAS_ORIGIN|Hàn Quốc", "SUITABLE_FOR|Da khô", "SUITABLE_FOR|Da nhạy cảm", "IN_PRICE_SEGMENT|Tầm trung",
        "HAS_CATEGORY|Kem dưỡng da mặt", "IN_GROUP|Chăm sóc da mặt", "CONTAINS_INGREDIENT|Ceramide",
        "CONTAINS_INGREDIENT|Hyaluronic Acid", "HAS_BENEFIT|Dưỡng ẩm", "HAS_BENEFIT|Làm dịu"])

    assert graph.calls(indexing.BUILD_PRODUCT_TEXT_FOR) == [{"product_ids": ["SP000001"]}]
    assert embeddings.documents == [["\ntext:Sản phẩm của SP000001"]]      # đúng chuỗi from_existing_graph nhúng


def test_order_rename_then_merge_then_properties_then_stale_edges_then_text_then_embedding():
    _, graph, _ = run([product_row()])
    order = [q for q, _ in graph.queries if q in (incremental.FIND_NAME_CONFLICTS, incremental.RENAME_NODES,
                                                  incremental.SET_PRODUCT_PROPERTIES, incremental.DROP_STALE_EDGES,
                                                  indexing.BUILD_PRODUCT_TEXT_FOR)]
    assert order == [incremental.FIND_NAME_CONFLICTS, incremental.RENAME_NODES, incremental.SET_PRODUCT_PROPERTIES,
                     incremental.DROP_STALE_EDGES, indexing.BUILD_PRODUCT_TEXT_FOR]
    assert "setNodeVectorProperty" in graph.queries[-1][0]


def test_only_outgoing_attribute_edges_are_ever_deleted():
    _, graph, _ = run([product_row()])
    deleting = [q for q, _ in graph.queries if "DELETE" in q.upper()]
    assert deleting == [incremental.DROP_STALE_EDGES]
    assert "DELETE r" in incremental.DROP_STALE_EDGES and "-[r:" in incremental.DROP_STALE_EDGES and "<-[r" not in incremental.DROP_STALE_EDGES
    for rel in ("PURCHASED", "BOUGHT_TOGETHER", "CONTAINS]", "ABOUT", "ROUTINE_STEP"):
        assert rel not in incremental.DROP_STALE_EDGES


def test_inactive_product_is_forced_out_of_stock():
    result, graph, _ = run([product_row(is_active=False, stock_quantity=99)])
    assert result == {"updated": 0, "deactivated": 1, "missing": []}
    params = graph.calls(incremental.SET_PRODUCT_PROPERTIES)[0]["rows"][0]
    assert params["props"]["in_stock"] is False
    assert graph.documents[0].nodes[0].properties["in_stock"] is False    # node mới tạo cũng mang in_stock = false


def test_reactivated_product_gets_in_stock_from_stock_quantity_again():
    _, graph, _ = run([product_row(is_active=True, stock_quantity=0)])
    assert graph.calls(incremental.SET_PRODUCT_PROPERTIES)[0]["rows"][0]["props"]["in_stock"] is False
    _, graph, _ = run([product_row(is_active=True, stock_quantity=5)])
    assert graph.calls(incremental.SET_PRODUCT_PROPERTIES)[0]["rows"][0]["props"]["in_stock"] is True


def test_missing_ids_never_touch_the_graph():
    graph = FakeGraph()
    result, _, embeddings = run([], graph=graph, ids=["SP999999", "SP999998", "SP999999"])
    assert result == {"updated": 0, "deactivated": 0, "missing": ["SP999999", "SP999998"]}
    assert graph.queries == [] and graph.documents == [] and embeddings.documents == []


def test_counts_add_up_to_the_unique_ids():
    rows = [product_row(), product_row(product_id="SP000002", product_name_vn="Sữa Rửa Mặt B", is_active=False)]
    result, graph, _ = run(rows, ids=["SP000001", "SP000002", "SP000003", "SP000001"])
    assert result == {"updated": 1, "deactivated": 1, "missing": ["SP000003"]}
    assert graph.calls(indexing.BUILD_PRODUCT_TEXT_FOR) == [{"product_ids": ["SP000001", "SP000002"]}]


def test_running_twice_issues_identical_writes():
    rows = [product_row(), product_row(product_id="SP000002", product_name_vn="Sữa Rửa Mặt B", is_active=False)]
    first, g1, e1 = run(rows)
    second, g2, e2 = run(rows)
    assert first == second and g1.queries == g2.queries and g1.documents == g2.documents and e1.documents == e2.documents


def test_name_conflict_aborts_before_any_write():
    graph = FakeGraph(conflicts=[{"product_id": "SP000002", "name": "Kem Dưỡng Ẩm A", "held_by": "SP000001"}])
    with pytest.raises(incremental.ProductNameConflict, match="SP000001"):
        run([product_row(product_id="SP000002")], graph=graph)
    assert graph.calls(incremental.RENAME_NODES) == [] and graph.documents == []


@pytest.mark.parametrize("index_dim, model_dim", [(None, DIM), (768, DIM)], ids=["no-index", "dim-mismatch"])
def test_vector_index_problems_abort_before_any_write(index_dim, model_dim):
    graph = FakeGraph(index_dim=index_dim)
    with pytest.raises(RuntimeError, match="build-kg"):
        run([product_row()], graph=graph, embeddings=FakeEmbeddings(model_dim))
    assert [q for q, _ in graph.queries if "SHOW INDEXES" not in q] == [] and graph.documents == []


def test_more_than_200_ids_is_refused():
    with pytest.raises(ValueError):
        incremental.sync_products([f"SP{n:06d}" for n in range(201)], graph=FakeGraph(), embeddings=FakeEmbeddings(),
                                  reader=lambda ids: [])


def test_property_and_edge_lists_cover_everything_build_kg_emits():
    """Thêm thuộc tính / loại cạnh mới vào product_to_graph_document mà quên hai danh sách thì sync-kg để lại dữ liệu cũ."""
    doc = graph_build.product_to_graph_document(product_row(contains="Cồn; Hương liệu"), (150_000.0, 500_000.0))
    assert set(doc.nodes[0].properties) == set(graph_build.PRODUCT_PROPERTY_KEYS)
    product_edges = {r.type for r in doc.relationships if r.source.type == "Product"}
    assert product_edges == set(graph_build.PRODUCT_ATTRIBUTE_RELS)


def test_scoped_text_query_is_the_build_kg_query_with_a_product_filter():
    assert indexing.BUILD_PRODUCT_TEXT.startswith("\nMATCH (p:Product)\nWITH p,")
    assert indexing.BUILD_PRODUCT_TEXT_FOR == indexing.BUILD_PRODUCT_TEXT.replace(
        "MATCH (p:Product)\n", "MATCH (p:Product) WHERE p.product_id IN $product_ids\n", 1)


class FakeCursor:
    def __init__(self):
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((query.as_string(None) if hasattr(query, "as_string") else query, params))

    def fetchall(self):
        return []


def test_read_products_filters_both_tables_only_when_ids_are_given():
    cur = FakeCursor()
    graph_build.read_products(cur)
    assert all("WHERE" not in q and p is None for q, p in cur.executed)
    cur = FakeCursor()
    graph_build.read_products(cur, ["SP000001"], [*graph_build.PRODUCT_FIELDS, "is_active"])
    assert all("WHERE product_id = ANY(%(ids)s)" in q and p == {"ids": ["SP000001"]} for q, p in cur.executed)
    assert '"is_active"' in cur.executed[0][0] and "product_variants" in cur.executed[1][0]


@pytest.fixture()
def cli_logging():
    """Lệnh CLI gắn handler ghi ra stdout của lần chạy; trả logger về như cũ để handler đó không sống sang test khác."""
    logger = logging.getLogger("chatbot")
    handlers, level, propagate = logger.handlers[:], logger.level, logger.propagate
    yield
    logger.handlers[:], logger.propagate = handlers, propagate
    logger.setLevel(level)


def test_cli_sync_kg(monkeypatch, cli_logging):
    seen = []
    monkeypatch.setattr(incremental, "sync_products",
                        lambda ids: seen.append(ids) or {"updated": 1, "deactivated": 0, "missing": ["SP000002"]})
    result = CliRunner().invoke(app, ["sync-kg", "--codes", "SP000001, SP000002"])
    assert result.exit_code == 0, result.output
    assert seen == [["SP000001", "SP000002"]]
    assert json.loads(result.output.strip().splitlines()[-1]) == {"updated": 1, "deactivated": 0, "missing": ["SP000002"]}


@pytest.mark.parametrize("codes", ["SP1", "SP000001,KH0412", " , "], ids=["short", "mixed", "empty"])
def test_cli_sync_kg_rejects_bad_codes(monkeypatch, cli_logging, codes):
    monkeypatch.setattr(incremental, "sync_products", lambda ids: pytest.fail("không được gọi"))
    result = CliRunner().invoke(app, ["sync-kg", "--codes", codes])
    assert result.exit_code == 1


def test_price_segment_uses_the_bounds_saved_by_the_last_build():
    _, graph, _ = run([product_row(sale_price=250000)], graph=FakeGraph(bounds=(300_000.0, 600_000.0)))
    rels = [(r.type, r.target.id) for r in graph.documents[0].relationships]
    assert ("IN_PRICE_SEGMENT", "Giá rẻ") in rels


def test_a_graph_without_saved_bounds_falls_back_to_the_catalog_prices():
    graph = FakeGraph(bounds=None)
    incremental.sync_products(["SP000001"], graph=graph, embeddings=FakeEmbeddings(),
                              reader=lambda wanted: [product_row(sale_price=250000)],
                              price_reader=lambda: [100_000, 200_000, 300_000, 400_000])
    rels = [(r.type, r.target.id) for r in graph.documents[0].relationships]
    assert ("IN_PRICE_SEGMENT", "Tầm trung") in rels                            # P33 = 200.000, P66 = 300.000


def test_only_products_whose_text_changed_are_embedded_again():
    rows = [product_row(), product_row(product_id="SP000002", product_name_vn="Sữa Rửa Mặt B")]
    graph = FakeGraph(stored={"SP000001": "Sản phẩm của SP000001", "SP000002": "bản cũ"})
    result, graph, embeddings = run(rows, graph=graph)
    assert result["updated"] == 2
    assert embeddings.documents == [["\ntext:Sản phẩm của SP000002"]]


def test_nothing_is_embedded_when_no_text_changed():
    graph = FakeGraph(stored={"SP000001": "Sản phẩm của SP000001"})
    _, graph, embeddings = run([product_row()], graph=graph)
    assert embeddings.documents == []
    assert not any("setNodeVectorProperty" in q for q, _ in graph.queries)


def test_the_from_price_is_the_cheapest_variant_on_sale_not_the_price_source_variant():
    assert graph_build.min_variant_price([(175000, True), (142000, True), (99000, False)]) == 142000
    assert graph_build.min_variant_price([(175000, False), (142000, False)]) == 142000      # hết cả: xét mọi phân loại
    assert graph_build.min_variant_price([]) is None

    class Cursor:
        def execute(self, query, params=None):
            pass

        def fetchall(self):
            return [{"product_id": "SP1", "sale_price": 175000, "available": True},
                    {"product_id": "SP1", "sale_price": 142000, "available": True},
                    {"product_id": "SP2", "sale_price": 90000, "available": True}]

    assert graph_build.read_min_prices(Cursor()) == {"SP1": 142000}                          # một phân loại: không có giá "từ"
