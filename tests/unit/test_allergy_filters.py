"""Dị ứng khách đã báo phải lọc ở MỌI chỗ tool đưa tên sản phẩm cho model, kể cả ghi nhớ cũ nối vào nút "Không chứa ..."."""
from types import SimpleNamespace

from langchain_core.documents import Document
from langchain_core.messages import HumanMessage

from chatbot.agent.context import CustomerContext
from chatbot.skin import allergies
from chatbot.skin.allergies import Allergies


class Graph:
    def __init__(self, rows):
        self.rows = rows

    def query(self, cypher, params=None):
        return self.rows


def test_an_old_allergy_fact_linked_to_an_alcohol_free_node_filters_alcohol_instead_of_alcohol_free_products():
    found = allergies.load(Graph([{"text": "Khách dị ứng với cồn.", "ingredients": ["Không chứa cồn", "Niacinamide"], "products": []}]),
                           "KH0007")
    assert found.ingredients == ["Niacinamide"]
    assert found.flags == ["Cồn"]


RELATED = "\nSản phẩm liên quan (dùng chung thành phần): Gel Rửa Mặt Có Cồn; Dầu Gội Có Cồn"


def _search(monkeypatch, found_allergies):
    from chatbot.agent.tools import products

    doc = Document(page_content="Sản phẩm: Toner Không Cồn\nGiá bán: 200000đ" + RELATED,
                   metadata={"product": "Toner Không Cồn", "in_stock": True, "ingredients": ["Niacinamide"], "contains": []})
    store = SimpleNamespace(similarity_search_with_score=lambda query, k: [(doc, 0.9)])
    monkeypatch.setattr(products, "_allergies", lambda runtime: found_allergies)
    monkeypatch.setattr(products, "get_vector_store", lambda: store)
    monkeypatch.setattr(products, "narrow_need", lambda query: None)
    monkeypatch.setattr(products, "get_graph", lambda: None)
    monkeypatch.setattr(products, "fetch_extras", lambda graph, names: {})
    text = "toner cho da dầu"
    rt = SimpleNamespace(state={"messages": [HumanMessage(text)]}, context=CustomerContext(customer_id="KH0007"))
    return products.search_products_semantic.func(text, rt)


def test_semantic_search_drops_the_unfiltered_related_products_line_when_the_customer_has_an_allergy(monkeypatch):
    out = _search(monkeypatch, Allergies(unfiltered=["Khách dị ứng với cồn."], flags=["Cồn"]))
    assert "Toner Không Cồn" in out
    assert "Sản phẩm liên quan" not in out and "Gel Rửa Mặt Có Cồn" not in out


def test_semantic_search_keeps_the_related_products_line_without_an_allergy(monkeypatch):
    assert "Sản phẩm liên quan (dùng chung thành phần): Gel Rửa Mặt Có Cồn" in _search(monkeypatch, Allergies())
