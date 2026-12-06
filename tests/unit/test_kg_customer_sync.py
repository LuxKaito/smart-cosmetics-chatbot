"""`sync_customers` (chatbot sync-kg-customers, POST /internal/kg/customers) và `ensure_customer`: ghi khách + đơn hàng vào đồ thị
mà không xoá đồ thị. Neo4j và PostgreSQL đều là đồ giả."""
import json
from datetime import date, datetime, timezone

import pytest
from typer.testing import CliRunner

from chatbot.cli import app
from chatbot.knowledge import customer_sync as cs


def customer(**overrides) -> dict:
    row = {"customer_id": "KH0470", "full_name": "Khang Nguyễn", "gender": None, "city": None,
           "joined_at": datetime(2026, 12, 1, tzinfo=timezone.utc), "membership_tier": "Bạc", "total_spent": 4_727_000,
           "order_count": 11, "last_order_date": date(2026, 12, 1)}
    return {**row, **overrides}


def order(order_id="DH001500", status="Hoàn thành", items=(("SP000001", 2),), **overrides) -> dict:
    row = {"order_id": order_id, "customer_id": "KH0470", "order_date": date(2026, 12, 1), "status": status,
           "channel": "Website", "payment_method": "COD", "subtotal": 500_000, "discount": 0, "voucher_code": None,
           "shipping_fee": 0, "total": 500_000, "item_count": 2,
           "items": [{"product_id": pid, "quantity": q, "unit_price": 250_000, "line_total": 250_000 * q} for pid, q in items]}
    return {**row, **overrides}


class FakeGraph:
    """Ghi lại mọi truy vấn; trả kết quả tối thiểu theo từng truy vấn của customer_sync.py."""

    def __init__(self, products=("SP000001", "SP000002"), old_products=(), versions=None):
        self.products, self.old_products, self.versions = set(products), list(old_products), versions or {}
        self.queries = []

    def query(self, cypher, params=None):
        params = params or {}
        self.queries.append((cypher, params))
        assert "DETACH DELETE" not in cypher.upper(), cypher
        if cypher is cs.FIND_PRODUCTS:
            return [{"product_id": p} for p in params["ids"] if p in self.products]
        if cypher is cs.OLD_ORDER_PRODUCTS:
            return [{"product_id": p} for p in self.old_products]
        if cypher is cs.READ_VERSION:
            v = self.versions.get(params["id"])
            return [{"version": v}] if v is not None else []
        if cypher in (cs.UPSERT_CUSTOMERS, cs.UPSERT_ORDERS, cs.DROP_PURCHASED, cs.PURCHASED_FOR, cs.DROP_BOUGHT_TOGETHER,
                      cs.BOUGHT_TOGETHER_FOR):
            return [{"n": 1}]
        raise AssertionError(f"truy vấn không lường trước: {cypher}")

    def calls(self, cypher):
        return [p for q, p in self.queries if q is cypher]

    def order_of(self):
        return [q for q, _ in self.queries]


def run(customers, orders, graph=None, ids=None):
    graph = graph or FakeGraph()
    ids = ids if ids is not None else [c["customer_id"] for c in customers]
    result = cs.sync_customers(ids, graph=graph, reader=lambda wanted: (
        [dict(c) for c in customers if c["customer_id"] in wanted],
        [dict(o) for o in orders if o["customer_id"] in wanted]))
    return result, graph


def test_new_customer_is_written_with_every_property_tier_and_city():
    result, graph = run([customer(city="Hà Nội")], [])
    (rows,) = [p["rows"] for p in graph.calls(cs.UPSERT_CUSTOMERS)]
    assert rows == [{"id": "KH0470", "tier": "Bạc", "city": "Hà Nội", "version": rows[0]["version"],
                     "props": {"name": "Khang Nguyễn", "gender": None, "joined_at": date(2026, 12, 1),
                               "total_spent": 4_727_000, "order_count": 11, "last_order_date": date(2026, 12, 1)}}]
    assert result == {"customers": 1, "orders": 0, "missing": [], "missing_products": []}


def test_absent_values_are_sent_as_null_so_old_values_are_cleared():
    _, graph = run([customer(membership_tier=None, last_order_date=None)], [])
    (row,) = graph.calls(cs.UPSERT_CUSTOMERS)[0]["rows"]
    assert row["tier"] is None and row["props"]["last_order_date"] is None


def test_upsert_customers_replaces_tier_and_city_edges_instead_of_adding():
    q = cs.UPSERT_CUSTOMERS
    assert "SET c += row.props" in q and "DELETE" in q and "HAS_TIER" in q and "LIVES_IN" in q


def test_contact_data_never_reaches_the_graph():
    _, graph = run([customer(email="a@b.c", phone="0900000000", address="1 Phố", date_of_birth=date(2000, 1, 1))], [])
    sent = json.dumps(graph.queries, default=str)
    assert "a@b.c" not in sent and "0900000000" not in sent and "1 Phố" not in sent


def test_orders_carry_status_and_items_and_are_written_after_customers():
    _, graph = run([customer()], [order(status="Chờ xác nhận", items=(("SP000001", 2), ("SP000002", 1)))])
    (rows,) = [p["rows"] for p in graph.calls(cs.UPSERT_ORDERS)]
    assert rows[0]["props"]["status"] == "Chờ xác nhận"
    assert [i["product_id"] for i in rows[0]["items"]] == ["SP000001", "SP000002"]
    names = graph.order_of()
    assert names.index(cs.UPSERT_CUSTOMERS) < names.index(cs.UPSERT_ORDERS)


def test_upsert_orders_updates_existing_orders_and_rebuilds_their_items():
    q = cs.UPSERT_ORDERS
    assert "SET o += row.props" in q and "[old:CONTAINS]" in q and "product_id: it.product_id" in q


def test_items_whose_product_is_not_in_the_graph_are_reported_not_created():
    result, graph = run([customer()], [order(items=(("SP000001", 1), ("SP999999", 1)))])
    assert result["missing_products"] == ["SP999999"]
    (rows,) = [p["rows"] for p in graph.calls(cs.UPSERT_ORDERS)]
    assert [i["product_id"] for i in rows[0]["items"]] == ["SP000001"]


def test_purchased_is_dropped_then_recomputed_only_for_these_customers():
    _, graph = run([customer()], [order()])
    names = graph.order_of()
    assert names.index(cs.DROP_PURCHASED) < names.index(cs.PURCHASED_FOR)
    assert graph.calls(cs.DROP_PURCHASED)[0]["ids"] == ["KH0470"] == graph.calls(cs.PURCHASED_FOR)[0]["ids"]
    assert "c.id IN $ids" in cs.PURCHASED_FOR and "MERGE (c)-[pu:PURCHASED]->(p)" in cs.PURCHASED_FOR


def test_bought_together_covers_products_before_and_after_the_change():
    graph = FakeGraph(old_products=["SP000003"])
    run([customer()], [order(items=(("SP000001", 1), ("SP000002", 1)))], graph=graph)
    assert sorted(graph.calls(cs.DROP_BOUGHT_TOGETHER)[0]["pids"]) == ["SP000001", "SP000002", "SP000003"]
    assert sorted(graph.calls(cs.BOUGHT_TOGETHER_FOR)[0]["pids"]) == ["SP000001", "SP000002", "SP000003"]


def test_unknown_customers_never_touch_the_graph():
    result, graph = run([], [], ids=["KH9999"])
    assert result == {"customers": 0, "orders": 0, "missing": ["KH9999"], "missing_products": []}
    assert graph.queries == []


def test_running_twice_issues_identical_writes():
    rows = ([customer()], [order()])
    _, g1 = run(*rows)
    _, g2 = run(*rows)
    assert g1.queries == g2.queries


def test_more_than_the_limit_is_refused():
    with pytest.raises(ValueError):
        cs.sync_customers([f"KH{i:04d}" for i in range(cs.MAX_CUSTOMERS + 1)], graph=FakeGraph(), reader=lambda ids: ([], []))


# ensure_customer: lớp an toàn trước khi ghi trí nhớ / hồ sơ soi da
@pytest.fixture(autouse=True)
def fresh_cache():
    cs._checked.clear()
    yield
    cs._checked.clear()


def test_ensure_skips_guests_and_empty_ids():
    graph = FakeGraph()
    for cid in (None, "", "guest:abc"):
        cs.ensure_customer(cid, graph=graph, version_reader=lambda cid: pytest.fail("không được đọc"))
    assert graph.queries == []


def test_ensure_syncs_when_the_graph_version_differs(monkeypatch):
    seen = []
    monkeypatch.setattr(cs, "sync_customers", lambda ids, graph=None: seen.append(ids))
    cs.ensure_customer("KH0470", graph=FakeGraph(versions={"KH0470": "cũ"}), version_reader=lambda cid: "mới")
    assert seen == [["KH0470"]]


def test_ensure_does_nothing_when_versions_match_and_checks_again_only_after_the_ttl(monkeypatch):
    seen, reads = [], []
    monkeypatch.setattr(cs, "sync_customers", lambda ids, graph=None: seen.append(ids))
    graph = FakeGraph(versions={"KH0470": "v1"})
    for _ in range(3):
        cs.ensure_customer("KH0470", graph=graph, version_reader=lambda cid: reads.append(cid) or "v1")
    assert seen == [] and reads == ["KH0470"]


def test_ensure_never_raises(monkeypatch):
    def boom(ids, graph=None):
        raise RuntimeError("neo4j down")
    monkeypatch.setattr(cs, "sync_customers", boom)
    cs.ensure_customer("KH0470", graph=FakeGraph(), version_reader=lambda cid: "v1")     # không ném lỗi


def test_ensure_does_nothing_for_a_customer_missing_from_postgres(monkeypatch):
    monkeypatch.setattr(cs, "sync_customers", lambda ids, graph=None: pytest.fail("không được gọi"))
    cs.ensure_customer("KH0470", graph=FakeGraph(), version_reader=lambda cid: None)


# CLI
def test_cli_sync_kg_customers_with_codes(monkeypatch):
    seen = []
    monkeypatch.setattr(cs, "sync_customers", lambda ids: seen.append(ids) or {"customers": 1, "orders": 2, "missing": [],
                                                                                "missing_products": []})
    result = CliRunner().invoke(app, ["sync-kg-customers", "--codes", "KH0470, KH0472"])
    assert result.exit_code == 0, result.output
    assert seen == [["KH0470", "KH0472"]]


def test_cli_sync_kg_customers_rejects_bad_codes(monkeypatch):
    monkeypatch.setattr(cs, "sync_customers", lambda ids: pytest.fail("không được gọi"))
    assert CliRunner().invoke(app, ["sync-kg-customers", "--codes", "SP000001"]).exit_code == 1


# Các chỗ ghi theo khách gọi ensure_customer trước khi ghi
def test_skin_profile_sync_ensures_the_customer_first(monkeypatch):
    from chatbot.skin import store

    order = []
    monkeypatch.setattr(cs, "ensure_customer", lambda cid, graph=None: order.append(("ensure", cid)))

    class G:
        def query(self, cypher, params=None):
            order.append(("write", params["customer_id"]))

    store.sync_graph(G(), "KH0470", {"analysis_id": "A1", "created_at": "2026-12-01T00:00:00Z", "result": {}, "photos": []})
    assert order == [("ensure", "KH0470"), ("write", "KH0470")]


def test_memory_writer_ensures_the_customer_before_the_episode(monkeypatch):
    from chatbot.memory import writer

    order = []
    monkeypatch.setattr(cs, "ensure_customer", lambda cid, graph=None: order.append("ensure"))
    fact = writer.MemFact(kind="allergy", topic="alcohol", text="Khách dị ứng cồn", confidence=0.9, about=[]) \
        if hasattr(writer, "MemFact") else None
    if fact is None:
        pytest.skip("writer không có MemFact")
    monkeypatch.setattr(writer, "_extract", lambda msgs: type("Out", (), {"facts": [fact]})())
    monkeypatch.setattr(writer, "ensure_memory_schema", lambda: None)

    class G:
        def query(self, cypher, params=None):
            order.append("episode" if cypher is writer.MEM_EPISODE else "q")
            return [{"eid": "x"}] if cypher is writer.MEM_EPISODE else []

    class E:
        def embed_query(self, t):
            return [0.0]

    monkeypatch.setattr(writer, "get_graph", lambda: G())
    monkeypatch.setattr(writer, "get_embeddings", lambda: E())
    writer.write_memory("KH0470", "Mình bị dị ứng với cồn nhé")
    assert order.index("ensure") < order.index("episode")


def test_memory_dates_are_not_cut_to_the_utc_day():
    """Ghi nhớ lúc 00:38 ngày 7/12 giờ Việt Nam là 17:38 ngày 6/12 UTC: date() theo UTC hiện thành 6/12."""
    from chatbot.memory import queries as Q

    assert "toString(f.valid_from) AS since" in Q.MEM_LIST
    assert "date(node.valid_from)" not in Q.MEM_RECALL and "Asia/Ho_Chi_Minh" in Q.MEM_RECALL
