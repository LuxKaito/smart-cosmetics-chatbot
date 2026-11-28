"""Thẻ sản phẩm kèm câu trả lời: chỉ sản phẩm tool đã trả về VÀ câu trả lời có nhắc tới."""
from contextlib import contextmanager

from chatbot.chat.cards import MAX_CARDS, candidate_names, mentioned_products, product_cards

JSON_OUT = ('(đã nới công dụng \'chịu nước\' -> \'nước\')\n'
            '[{"product": "Kem Chống Nắng A SPF50+", "sale_price": 1}, {"reference_product": "Sữa Rửa Mặt B \\"Gentle\\" 150ml",'
            ' "product": "Gel Rửa Mặt C (Mẫu Mới)"}]')
TEXT_OUT = "(truy vấn: da khô)\n\n[score=1.000]\nSản phẩm: Kem Dưỡng D Cho Da Khô\nLoại sản phẩm: Kem dưỡng\n"


def test_candidate_names_reads_json_with_a_note_prefix_and_semantic_text():
    assert candidate_names([JSON_OUT, TEXT_OUT, JSON_OUT]) == [
        "Kem Chống Nắng A SPF50+", 'Sữa Rửa Mặt B "Gentle" 150ml', "Gel Rửa Mặt C (Mẫu Mới)", "Kem Dưỡng D Cho Da Khô"]


def test_only_products_named_in_the_answer_become_cards_in_answer_order():
    answer = "Mình gợi ý **Kem Dưỡng D Cho Da Khô** (120.000đ) và **kem chống nắng a spf50+**."
    assert mentioned_products([JSON_OUT, TEXT_OUT], answer) == ["Kem Dưỡng D Cho Da Khô", "Kem Chống Nắng A SPF50+"]
    assert mentioned_products([JSON_OUT], "Shop hiện chưa có sản phẩm phù hợp.") == []
    assert mentioned_products([], answer) == []                                   # không tool nào trả sản phẩm -> không thẻ


def test_shortened_names_still_match_but_short_fragments_do_not():
    out = '[{"product": "Tẩy Tế Bào Chết Toàn Thân Cocoon An Giang Palmyra Palm Sugar Body Polish (Mẫu Mới)"}]'
    assert mentioned_products([out], "Bạn đã mua Tẩy Tế Bào Chết Toàn Thân Cocoon An Giang Palmyra Palm Sugar Body Polish.")
    assert mentioned_products([out], "Có **Cocoon An Giang Palmyra Palm Sugar** rất hợp.")        # đoạn in đậm đủ dài nằm trong tên
    assert mentioned_products([out], "Bạn thích **Cocoon** đúng không?") == []
    many = "[" + ", ".join(f'{{"product": "Sản Phẩm Số {i:02d} Dành Cho Da Dầu"}}' for i in range(12)) + "]"
    answer = " ".join(f"Sản Phẩm Số {i:02d} Dành Cho Da Dầu" for i in range(12))
    assert len(mentioned_products([many], answer)) == MAX_CARDS


class FakeGraph:
    def query(self, cypher, params):
        rows = {"A": {"name": "A", "product_id": "SP1", "brand": "X", "volume": "50ml", "price": 100, "original_price": 150,
                      "rating": 4.8, "sold_count": 12, "in_stock": True},
                "B": {"name": "B", "product_id": "SP2", "brand": None, "volume": None, "price": 70, "original_price": 70,
                      "rating": None, "sold_count": 0, "in_stock": False}}
        return [rows[n] for n in params["names"] if n in rows]


class FakePool:
    def __init__(self):
        self.queries = 0

    @contextmanager
    def connection(self):
        pool = self

        class Conn:
            def execute(self, sql, args):
                pool.queries += 1
                rows = ([{"product_id": "SP1", "image_url": "https://x/a.png", "product_url": "https://shop/a"}]
                        if "FROM products" in sql else
                        [{"product_id": "SP1", "variant_title": "30ml", "sale_price": 60, "original_price": 80, "available": True,
                          "image_url": "https://x/a30.png", "image_is_fallback": False},
                         {"product_id": "SP1", "variant_title": "50ml", "sale_price": 100, "original_price": 150, "available": False,
                          "image_url": "https://x/a50.png", "image_is_fallback": False},
                         {"product_id": "SP2", "variant_title": "Mặc định", "sale_price": 70, "original_price": None,
                          "available": False, "image_url": None, "image_is_fallback": True}])
                return type("R", (), {"fetchall": lambda self: rows})()
        yield Conn()


def test_product_cards_join_graph_with_images_and_variants():
    pool = FakePool()
    cards = product_cards(FakeGraph(), pool, ["A", "B", "không có"])
    assert set(cards) == {"A", "B"} and pool.queries == 2                          # hai truy vấn cho cả lô
    a, b = cards["A"], cards["B"]
    # ảnh thẻ = ảnh riêng của phân loại CÒN HÀNG (ảnh chính của shop có khung khuyến mãi)
    assert (a["image_url"], a["product_url"], a["price"], a["brand"]) == ("https://x/a30.png", "https://shop/a", 100, "X")
    assert all("own_image" not in v for v in a["variants"])
    assert [v["title"] for v in a["variants"]] == ["30ml", "50ml"] and a["variants"][1]["available"] is False
    assert b["variants"] == [] and b["image_url"] is None and b["in_stock"] is False     # một biến thể = không cần chọn
    assert product_cards(FakeGraph(), pool, []) == {}
