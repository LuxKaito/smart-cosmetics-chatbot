"""Trí nhớ dài hạn trên Neo4j thật (khách thử KH0007, dọn sau test): fact cùng một tin nhắn không đóng nhau, fact mới thì đóng
fact cũ cùng chủ đề. Model trích fact được thay bằng kết quả cố định -> 0 request Gemini."""
from chatbot.knowledge.client import get_graph
from chatbot.memory import writer
from chatbot.memory.writer import MemExtraction, MemFact, forget_customer, write_memory

CUSTOMER = "KH0007"
OPEN_FACTS = """MATCH (:Customer {id: $c})-[:HAS_EPISODE]->(:Episode)-[:MENTIONS]->(f:UserFact) WHERE f.valid_to IS NULL
                RETURN f.text AS text ORDER BY text"""


def _fact(text, topic):
    return MemFact(kind="skin_state", topic=topic, text=text, confidence=0.9, about=[])


def test_facts_of_one_message_stay_open_and_a_later_message_closes_the_old_state(monkeypatch):
    forget_customer(CUSTOMER)
    try:
        monkeypatch.setattr(writer, "_extract", lambda messages: MemExtraction(facts=[
            _fact("Khách có làn da dầu.", "loại da"), _fact("Khách đang bị mụn ở trán.", "mụn")]))
        assert write_memory(CUSTOMER, "Da mình dầu và đang bị mụn ở trán") == 2
        rows = get_graph().query(OPEN_FACTS, params={"c": CUSTOMER})
        assert [r["text"] for r in rows] == ["Khách có làn da dầu.", "Khách đang bị mụn ở trán."]

        monkeypatch.setattr(writer, "_extract", lambda messages: MemExtraction(facts=[_fact("Khách có làn da khô.", "loại da")]))
        write_memory(CUSTOMER, "Dạo này da mình chuyển sang khô rồi")
        rows = get_graph().query(OPEN_FACTS, params={"c": CUSTOMER})
        assert [r["text"] for r in rows] == ["Khách có làn da khô."]        # skin_state mới thay trạng thái da cũ
    finally:
        forget_customer(CUSTOMER)


def test_product_search_drops_products_with_an_ingredient_the_customer_is_allergic_to(monkeypatch):
    import json
    from types import SimpleNamespace

    from chatbot.agent.context import CustomerContext
    from chatbot.agent.tools.products import filter_products

    forget_customer(CUSTOMER)
    try:
        monkeypatch.setattr(writer, "_extract", lambda messages: MemExtraction(facts=[MemFact(
            kind="allergy", topic="niacinamide", text="Khách dị ứng với Niacinamide.", confidence=0.95, about=["Niacinamide"])]))
        assert write_memory(CUSTOMER, "Mình bị dị ứng Niacinamide nhé") == 1
        runtime = SimpleNamespace(context=CustomerContext(customer_id=CUSTOMER), state={"messages": []})
        out = filter_products.func(category="Serum", limit=10, runtime=runtime)
        assert out.startswith("(đã loại sản phẩm có thành phần Niacinamide")
        rows = json.loads(out[out.index("["):])
        assert rows and not any("niacinamide" in " ".join(r["ingredients"]).lower() for r in rows)
    finally:
        forget_customer(CUSTOMER)


def test_a_remembered_alcohol_allergy_filters_by_the_full_ingredient_list(monkeypatch):
    import json
    from types import SimpleNamespace

    from chatbot.agent.context import CustomerContext
    from chatbot.agent.tools.products import filter_products, search_products_semantic

    forget_customer(CUSTOMER)
    try:
        monkeypatch.setattr(writer, "_extract", lambda messages: MemExtraction(facts=[MemFact(
            kind="allergy", topic="cồn", text="Khách dị ứng với cồn.", confidence=0.95, about=[])]))
        assert write_memory(CUSTOMER, "Mình bị dị ứng cồn nhé") == 1
        runtime = SimpleNamespace(context=CustomerContext(customer_id=CUSTOMER), state={"messages": []})
        out = filter_products.func(category="Toner", limit=10, runtime=runtime)
        assert out.startswith("(đã loại sản phẩm có thành phần Cồn")
        names = [r["product"] for r in json.loads(out[out.index("["):])]
        found = search_products_semantic.func(query="toner cho da dầu", k=5, runtime=runtime)
        graph = get_graph()
        contains = {r["name"]: r["contains"] for r in graph.query("MATCH (p:Product) RETURN p.id AS name, p.contains AS contains")}
        assert names and all(contains[n] is not None and "Cồn" not in contains[n] for n in names)
        shown = [n for n in contains if n in found]
        assert shown and all(contains[n] is not None and "Cồn" not in contains[n] for n in shown)
    finally:
        forget_customer(CUSTOMER)


def test_an_alcohol_allergy_tagged_with_the_word_alcohol_is_not_linked_to_an_alcohol_free_ingredient(monkeypatch):
    from chatbot.skin import allergies

    forget_customer(CUSTOMER)
    try:
        monkeypatch.setattr(writer, "_extract", lambda messages: MemExtraction(facts=[MemFact(
            kind="allergy", topic="cồn", text="Khách bị dị ứng với cồn.", confidence=0.95, about=["cồn", "Niacinamide"])]))
        assert write_memory(CUSTOMER, "Mình bị dị ứng với cồn và niacinamide nhé") == 1
        found = allergies.load(get_graph(), CUSTOMER)
        assert found.ingredients == ["Niacinamide"]       # không trượt sang "Không chứa cồn"
        assert found.flags == ["Cồn"]                     # cồn lọc theo bảng thành phần đầy đủ
    finally:
        forget_customer(CUSTOMER)


def _allergy(text, topic):
    return MemFact(kind="allergy", topic=topic, text=text, confidence=0.95, about=[])


def test_the_same_allergy_told_twice_with_different_topic_keys_stays_one_open_fact(monkeypatch):
    forget_customer(CUSTOMER)
    try:
        monkeypatch.setattr(writer, "_extract", lambda messages: MemExtraction(facts=[_allergy("Khách bị dị ứng với cồn", "con")]))
        write_memory(CUSTOMER, "Mình bị dị ứng với cồn nhé")
        monkeypatch.setattr(writer, "_extract", lambda messages: MemExtraction(
            facts=[_allergy("Khách dị ứng với cồn, đọc kỹ bảng thành phần.", "alcohol_allergy")]))
        write_memory(CUSTOMER, "Nhắc lại là mình dị ứng cồn đó")
        rows = get_graph().query(OPEN_FACTS, params={"c": CUSTOMER})
        assert [r["text"] for r in rows] == ["Khách dị ứng với cồn, đọc kỹ bảng thành phần."]
    finally:
        forget_customer(CUSTOMER)


def test_a_fact_repeated_word_for_word_is_not_stored_again(monkeypatch):
    forget_customer(CUSTOMER)
    try:
        monkeypatch.setattr(writer, "_extract", lambda messages: MemExtraction(facts=[_fact("Khách có làn da dầu.", "loại da")]))
        assert write_memory(CUSTOMER, "Da mình dầu lắm") == 1
        assert write_memory(CUSTOMER, "Như mình nói, da mình dầu") == 0
        rows = get_graph().query(OPEN_FACTS, params={"c": CUSTOMER})
        assert [r["text"] for r in rows] == ["Khách có làn da dầu."]
    finally:
        forget_customer(CUSTOMER)
