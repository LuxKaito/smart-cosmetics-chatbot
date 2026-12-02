"""Công dụng lấy từ `highlights` khớp nhãn `benefits` (agent/tools/_notes.py) và cách các tool sản phẩm chọn / chuyển hướng."""
import pytest

from chatbot.agent.tools._notes import benefit_highlights

BIODERMA = ["Giảm mụn ẩn, mụn đầu đen và mụn viêm với hiệu quả thấy rõ từ tuần thứ hai",
            "Làm mờ thâm sau mụn, cải thiện sắc tố da không đều màu",
            "Làm mịn bề mặt da, cải thiện tình trạng sần sùi, bít tắc",
            "Kiểm soát bã nhờn, điều tiết dầu thừa giúp ngăn ngừa mụn tái phát"]
LABELS = ["Giảm mụn", "Mờ thâm", "Kiềm dầu"]


def test_only_ideas_matching_a_benefit_label_are_kept_and_the_customers_need_ranks_first():
    assert benefit_highlights(BIODERMA, "Kem Bioderma", LABELS, "da mình nhiều dầu, bã nhờn") == [BIODERMA[0], BIODERMA[3]]
    assert benefit_highlights(BIODERMA, "Kem Bioderma", LABELS, "") == BIODERMA[:2]           # không rõ nhu cầu: thứ tự nguồn
    assert benefit_highlights(BIODERMA, "Kem Bioderma", LABELS, "", limit=None) == [BIODERMA[0], BIODERMA[1], BIODERMA[3]]
    assert BIODERMA[2] not in benefit_highlights(BIODERMA, "Kem Bioderma", LABELS, "sần sùi", limit=None)   # không khớp nhãn nào


def test_no_benefit_label_or_no_matching_idea_gives_nothing():
    oil = ["Dầu tẩy trang Hatomugi với thiết kế chai nhựa tiện lợi", "Hương thơm dịu nhẹ dễ chịu"]
    assert benefit_highlights(oil, "Dầu Tẩy Trang Hatomugi", ["Tẩy trang"], "") == []
    assert benefit_highlights(BIODERMA, "Kem Bioderma", [], "mụn") == []


def test_the_product_name_prefix_is_dropped_and_semicolon_ideas_are_split_and_long_ones_cut_at_a_word():
    name = "Toner Pad Torriden Balanceful"
    picked = benefit_highlights([f"{name} chứa Centella giúp làm dịu da, giảm mẩn đỏ; Phục hồi " + "hàng rào da rất tốt " * 20],
                                name, ["Làm dịu da", "Phục hồi da"], "", limit=None)
    assert picked[0] == "chứa Centella giúp làm dịu da, giảm mẩn đỏ"
    assert len(picked) == 2 and picked[1].endswith("…") and len(picked[1]) <= 161


def test_a_shortened_product_name_is_resolved_with_the_customers_own_words(monkeypatch):
    """Model truyền tên rút gọn ("toner cocoon"): tool dùng chữ của khách để chọn đúng sản phẩm khách nói."""
    from types import SimpleNamespace

    from langchain_core.messages import HumanMessage

    from chatbot.agent.context import CustomerContext
    from chatbot.agent.tools import products

    names = ["Nước Cân Bằng Da Chiết Xuất Bí Đao Cocoon Winter Melon Toner",
             "Nước Cân Bằng Chiết Xuất Nghệ Hưng Yên Cocoon Hung Yen Turmeric Toner",
             "Nước Sen Hậu Giang Phục Hồi Đa Nhiệm Cho Da Rất Nhạy Cảm Cocoon Hau Giang Lotus Soothing Toner"]

    class Graph:
        def query(self, q, params=None):
            name = (params or {}).get("name")
            return [{"product": name, "attributes": {}}] if name in names else []

    monkeypatch.setattr(products, "get_graph", lambda: Graph())
    monkeypatch.setattr(products, "product_names_like", lambda term, limit=2: names[:limit])
    monkeypatch.setattr(products, "fetch_extras", lambda graph, names: {})
    runtime = SimpleNamespace(state={"messages": [HumanMessage("toner cocoon hau giang dung nhu the nao")]}, context=CustomerContext())
    out = products.get_product_details.func("toner cocoon", runtime)
    assert out.index("Hau Giang Lotus") < min(out.find(n) for n in names[:2] if n in out) if any(n in out for n in names[:2]) \
        else "Hau Giang Lotus" in out
    alone = products.get_product_details.func("toner cocoon", SimpleNamespace(state={"messages": []}, context=CustomerContext()))
    assert "Winter Melon" in alone                                         # không có câu của khách: giữ thứ tự dò mờ như cũ


def test_a_routine_follow_up_is_sent_to_the_routine_tools_not_to_semantic_search(monkeypatch):
    """Câu hỏi routine không nêu loại sản phẩm: chuyển sang get_my_skin_profile / build_my_routine thay vì tìm ngữ nghĩa."""
    from types import SimpleNamespace

    import pytest
    from langchain_core.messages import HumanMessage

    from chatbot.agent.context import CustomerContext
    from chatbot.agent.tools import products

    class Searched(Exception):
        pass

    def no_search(*a, **k):
        raise Searched

    monkeypatch.setattr(products, "get_vector_store", no_search)
    monkeypatch.setattr(products, "search_within", no_search)

    def run(text, customer="KH0012"):
        rt = SimpleNamespace(state={"messages": [HumanMessage(text)]}, context=CustomerContext(customer_id=customer))
        return products.search_products_semantic.func(text, rt)

    out = run("vậy buổi sáng mình nên dùng những gì")
    assert "get_my_skin_profile" in out and "build_my_routine" in out
    assert "build_my_routine" in run("routine buoi toi cho minh voi", customer=None)
    for product_question in ("kem chống nắng nào dùng buổi sáng tốt", "serum cho da dầu mụn"):
        with pytest.raises(Searched):                                          # câu có loại sản phẩm: vẫn tìm như cũ
            run(product_question)


@pytest.mark.parametrize("text", ["da mình dầu, hay nổi mụn ẩn, lỗ chân lông to thì nên dùng những gì ạ",
                                  "mình da hỗn hợp thiên dầu, lỗ chân lông to, nên dùng gì ạ", "có công dụng gì vậy"])
def test_skin_descriptions_and_benefit_questions_are_not_taken_for_routine_questions(text):
    from types import SimpleNamespace

    from chatbot.agent.context import CustomerContext
    from chatbot.agent.tools.products import _routine_redirect

    assert _routine_redirect(text, SimpleNamespace(context=CustomerContext())) is None


def test_multi_variant_rows_use_the_cheapest_variant_on_sale_as_their_from_price():
    from chatbot.agent.tools.products import _from_price, _with_benefit_line

    row = {"product": "Sunplay", "sale_price": 175000, "min_price": 142000, "variant_names": "50g | 50g + 15g"}
    assert _from_price(row) == {"product": "Sunplay", "sale_price": 142000, "variant_names": "50g | 50g + 15g", "from_price": True}
    assert _from_price({"product": "Kem", "sale_price": 90000, "min_price": None, "variant_names": "50ml"}) == \
        {"product": "Kem", "sale_price": 90000}
    text = "Sản phẩm: Sunplay\nGiá bán: 175000đ\nPhân loại / màu: 50g, 50g + 15g"
    extra = {"product": "Sunplay", "highlights": [], "benefits": [], "min_price": 142000}
    assert "Giá bán: từ 142000đ" in _with_benefit_line(text, extra, "") and "175000" not in _with_benefit_line(text, extra, "")
    assert "Giá bán: 175000đ" in _with_benefit_line(text, {**extra, "min_price": None}, "")


def test_every_list_tool_row_of_a_multi_variant_product_gets_its_from_price():
    from chatbot.agent.tools._notes import use_from_price

    rows = [{"product": "Sunplay", "sale_price": 175000}, {"product": "Kem", "sale_price": 90000}, {"product": "Không giá"}]
    use_from_price(rows, {"Sunplay": {"min_price": 142000}, "Kem": {"min_price": None}, "Không giá": {"min_price": 5}})
    assert rows == [{"product": "Sunplay", "sale_price": 142000, "from_price": True}, {"product": "Kem", "sale_price": 90000},
                    {"product": "Không giá"}]
