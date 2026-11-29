"""Điểm nổi bật sát nhu cầu của khách và dòng lưu ý khi dùng mà các tool gợi ý trả kèm (agent/tools/_notes.py). 0 request model."""
from chatbot.agent.tools._notes import caution_note, is_sensitive, pick_highlights, seller_cautions

BIODERMA = ["Giảm mụn ẩn, mụn đầu đen và mụn viêm với hiệu quả thấy rõ từ tuần thứ hai",
            "Làm mờ thâm sau mụn, cải thiện sắc tố da không đều màu",
            "Làm mịn bề mặt da, cải thiện tình trạng sần sùi, bít tắc",
            "Kiểm soát bã nhờn, điều tiết dầu thừa giúp ngăn ngừa mụn tái phát"]


def _extra(**values) -> dict:
    return {"highlights": [], "usage": None, "ingredients": [], "skin_types": [], "category_group": "Chăm Sóc Da Mặt", "category": "Toner / Nước cân bằng",
            **values}


def test_highlights_closest_to_what_the_customer_asked_come_first_in_source_order():
    assert pick_highlights(BIODERMA, "Kem Bioderma", "da mình nhiều dầu, bã nhờn") == [BIODERMA[0], BIODERMA[3]]
    assert pick_highlights(BIODERMA, "Kem Bioderma", "") == BIODERMA[:2]                     # không rõ nhu cầu: hai điểm đầu của nguồn
    assert pick_highlights([], "Kem Bioderma", "thâm") == []


def test_a_highlight_that_repeats_the_product_name_loses_the_name_and_long_ones_are_cut_at_a_word():
    name = "Toner Pad Torriden Balanceful"
    picked = pick_highlights([f"{name} chứa phức hợp Centella giúp làm dịu da, giảm mẩn đỏ", "x" * 5, "Rau má " + "rất dài " * 40], name, "làm dịu")
    assert picked[0] == "chứa phức hợp Centella giúp làm dịu da, giảm mẩn đỏ"
    assert len(picked) == 2 and picked[1].endswith("…") and len(picked[1]) <= 161


def test_seller_cautions_keep_frequency_sunscreen_and_do_not_use_sentences_and_drop_marketing_lines():
    usage = ("Bước 1: Làm sạch da. Bước 2: Lấy lượng kem vừa đủ, thoa đều khắp mặt (tránh vùng mắt) "
             "Lưu ý: Với da nhạy cảm hoặc mới dùng acid, nên bắt đầu 2–3 lần/tuần, sau đó tăng dần tần suất. "
             "Ban ngày, nên dùng kem chống nắng để bảo vệ hiệu quả dưỡng sáng. "
             "Đừng để những nốt mụn hay bóng dầu cản đường bạn mỗi ngày. "
             "Không sử dụng sản phẩm vào vùng da trầy xước hoặc có vết thương hở.")
    assert seller_cautions(usage) == [
        "Với da nhạy cảm hoặc mới dùng acid, nên bắt đầu 2–3 lần/tuần, sau đó tăng dần tần suất.",
        "Ban ngày, nên dùng kem chống nắng để bảo vệ hiệu quả dưỡng sáng.",
        "Không sử dụng sản phẩm vào vùng da trầy xước hoặc có vết thương hở."]
    assert seller_cautions("Thoa đều lên da mỗi sáng và tối sau bước toner.") == [] and seller_cautions(None) == []


def test_sensitive_skin_is_read_from_the_question_or_the_skin_type_with_or_without_diacritics():
    assert is_sensitive("toner cho da nhay cam") and is_sensitive("", "Da nhạy cảm") and is_sensitive("da mình dễ kích ứng lắm")
    assert not is_sensitive("kem chống nắng cho da dầu", "Da dầu")
    assert not is_sensitive("da mình dễ đổ dầu lắm") and not is_sensitive("da de do dau") and is_sensitive("da mình dễ đỏ khi dùng acid")


def test_caution_note_covers_only_face_products_with_strong_actives_in_the_order_shown():
    extras = {
        "Toner BHA": _extra(ingredients=["Niacinamide", "Salicylic Acid (BHA)"], usage="Sử dụng 2-3 lần/tuần vào buổi tối."),
        "Serum dịu nhẹ": _extra(ingredients=["Hyaluronic Acid", "Panthenol (Vitamin B5)"]),
        "Dầu gội BHA": _extra(ingredients=["Salicylic Acid (BHA)"], category_group="Chăm Sóc Tóc Và Da Đầu"),
        "Kem không rõ thành phần": _extra(),
        "Sữa rửa mặt BHA": _extra(ingredients=["Salicylic Acid (BHA)"], category="Sữa rửa mặt"),
    }
    note = caution_note(extras, ["Serum dịu nhẹ", "Dầu gội BHA", "Toner BHA", "Kem không rõ thành phần", "Sữa rửa mặt BHA", "Không có trong kho"],
                        sensitive=False)
    assert note.startswith("(LƯU Ý KHI DÙNG") and note.endswith(")")
    assert "- Toner BHA: có BHA; nhà bán hướng dẫn: Sử dụng 2-3 lần/tuần vào buổi tối." in note
    assert "Sản phẩm có BHA: mới dùng thì dùng thưa" in note and "ban ngày nên dùng kem chống nắng" in note and "Da nhạy cảm" not in note
    assert "Serum dịu nhẹ" not in note and "Dầu gội BHA" not in note and "Kem không rõ" not in note and "Sữa rửa mặt BHA" not in note
    assert caution_note(extras, ["Serum dịu nhẹ", "Dầu gội BHA"], sensitive=True) == ""


def test_general_cautions_follow_the_actives_present_and_the_shops_own_sensitive_skin_label_wins():
    extras = {
        "Serum AHA": _extra(ingredients=["AHA", "Niacinamide"]),
        "Pad dịu nhẹ [Mini]": _extra(ingredients=["PHA", "Salicylic Acid (BHA)"], skin_types=["Da nhạy cảm", "Da mụn"]),
        "Kem Retinol": _extra(ingredients=["Retinol"]),
        "Toner PHA": _extra(ingredients=["PHA"]),
    }
    plain = caution_note(extras, list(extras), sensitive=False)
    assert "Sản phẩm có BHA / AHA:" in plain and "AHA làm da nhạy cảm hơn với ánh nắng" in plain
    assert "Sản phẩm có Retinol: chỉ dùng buổi tối" in plain and "không dùng khi mang thai" in plain
    assert "Toner PHA" not in plain and "Da nhạy cảm:" not in plain                         # chỉ có PHA, khách không nhạy cảm: không có gì để nêu
    assert "[" not in plain and "Pad dịu nhẹ (Mini)" in plain                               # dấu ngoặc vuông làm hỏng việc tìm JSON phía sau
    sensitive = caution_note(extras, list(extras), sensitive=True)
    assert "- Toner PHA: có PHA" in sensitive and "Da nhạy cảm: thử sản phẩm trước ở một vùng da nhỏ" in sensitive
    warned = sensitive[sensitive.index("Da nhạy cảm: thử"):]
    assert "Serum AHA, Kem Retinol có AHA / Retinol" in warned and "Pad dịu nhẹ" not in warned    # sản phẩm cửa hàng ghi hợp da nhạy cảm



def test_a_shortened_product_name_is_resolved_with_the_customers_own_words(monkeypatch):
    """Bộ đánh giá 29/11/2026 (D-005): khách gõ "toner cocoon hau giang", model chỉ truyền name="toner cocoon" — tool phải dùng
    chữ của chính khách để chọn đúng "…Cocoon Hau Giang Lotus Soothing Toner" thay vì hai toner Cocoon khác."""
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
    monkeypatch.setattr(products, "caution_note", lambda *a, **k: "")
    runtime = SimpleNamespace(state={"messages": [HumanMessage("toner cocoon hau giang dung nhu the nao")]}, context=CustomerContext())
    out = products.get_product_details.func("toner cocoon", runtime)
    assert out.index("Hau Giang Lotus") < min(out.find(n) for n in names[:2] if n in out) if any(n in out for n in names[:2]) \
        else "Hau Giang Lotus" in out
    alone = products.get_product_details.func("toner cocoon", SimpleNamespace(state={"messages": []}, context=CustomerContext()))
    assert "Winter Melon" in alone                                         # không có câu của khách: giữ thứ tự dò mờ như cũ
