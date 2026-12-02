"""Khối thông tin sản phẩm do mã điền dưới dòng tên in đậm của model (agent/middleware/product_blocks.py)."""
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from chatbot.agent.middleware.product_blocks import render_blocks

GARNIER = "Tinh Chất Giảm Mụn Mờ Thâm Cho Da Dầu Mụn Garnier Bright Complete Anti-Acnes Booster Serum"
COCOON = "Tinh Chất Bí Đao Hỗ Trợ Giảm Mụn Và Bóng Nhờn Cocoon Winter Melon Serum N15"
DATA = {
    GARNIER: {"name": GARNIER, "sale_price": 245000, "volume": "30ml", "variant_names": None, "rating": 5.0,
              "ingredients": ["Salicylic Acid (BHA)", "Niacinamide"], "benefits": ["Giảm mụn", "Mờ thâm"],
              "highlights": [f"{GARNIER} giúp giảm mụn trứng cá và làm mờ vết thâm sau mụn",
                             "Thiết kế chai thuỷ tinh có ống nhỏ giọt tiện lợi"]},
    COCOON: {"name": COCOON, "sale_price": 445000, "volume": "70ml", "variant_names": "30ml | 70ml", "rating": 4.8,
             "ingredients": ["Niacinamide", "Vitamin E", "Piroctone Olamine", "Bí đao", "Rau má"], "benefits": ["Kiềm dầu"],
             "highlights": ["Chiết xuất bí đao lành tính cho da nhạy cảm"]},
}


def _messages():
    tool = ToolMessage(f'[{{"product": "{GARNIER}"}}, {{"product": "{COCOON}"}}]', tool_call_id="t1", name="filter_products")
    return [HumanMessage("Da dầu mụn nên dùng gì?"), tool]


def test_each_bold_name_line_gets_the_four_data_lines_and_model_written_details_are_replaced():
    answer = (f"Mình gợi ý cho da dầu mụn:\n\n**{GARNIER}**\n- Giá: 199.000đ\n- Công dụng: trị mụn thần tốc\n\n"
              f"* **{COCOON}**\n\nBạn muốn xem thêm không?")
    out = render_blocks(answer, _messages(), lambda names: [DATA[n] for n in names if n in DATA])
    assert f"**{GARNIER}**\n- Giá: 245.000đ (30ml)\n- Đánh giá: 5/5\n- Thành phần chính: Salicylic Acid (BHA), Niacinamide\n" in out
    assert "- Công dụng: giúp giảm mụn trứng cá và làm mờ vết thâm sau mụn\n" in out and "199.000đ" not in out
    assert "thần tốc" not in out and "ống nhỏ giọt" not in out
    assert f"**{COCOON}**\n- Giá: từ 445.000đ (30ml | 70ml)\n- Đánh giá: 4.8/5\n" in out
    assert "- Thành phần chính: Niacinamide, Vitamin E, Piroctone Olamine, Bí đao\n" in out        # tối đa 4 thành phần
    assert "- Công dụng: Kiềm dầu" in out                                                          # không có ý khớp -> nhãn
    assert out.startswith("Mình gợi ý cho da dầu mụn:") and out.rstrip().endswith("Bạn muốn xem thêm không?")


def test_products_not_returned_by_a_tool_this_turn_and_prose_answers_are_left_alone():
    prose = f"Sản phẩm **{GARNIER}** có giá 245.000đ ạ."
    assert render_blocks(prose, _messages(), lambda names: [DATA[n] for n in names]) == prose
    other = "**Kem Dưỡng Không Có Trong Kết Quả Tool**\n\nBạn cần gì thêm?"
    assert render_blocks(other, _messages(), lambda names: [DATA[n] for n in names if n in DATA]) == other
    no_tool = [HumanMessage("chào"), AIMessage("chào bạn")]
    answer = f"**{GARNIER}**"
    assert render_blocks(answer, no_tool, lambda names: [DATA[n] for n in names if n in DATA]) == answer


def test_a_single_product_answer_lists_every_benefit_idea():
    data = {**DATA[GARNIER], "benefits": ["Giảm mụn", "Mờ thâm", "Kiềm dầu"],
            "highlights": ["Ngừa mụn trứng cá hiệu quả", "Làm mờ vết thâm sau mụn", "Kiểm soát dầu thừa suốt ngày dài"]}
    out = render_blocks(f"**{GARNIER}**", _messages(), lambda names: [data])
    assert "- Công dụng: Ngừa mụn trứng cá hiệu quả; Làm mờ vết thâm sau mụn; Kiểm soát dầu thừa suốt ngày dài" in out


def test_long_variant_lists_show_the_number_of_options_instead():
    data = {**DATA[COCOON], "variant_names": "30ml | Combo Du Lịch (1 Serum + 1 Nước Tẩy Trang Micellar Water)"}
    out = render_blocks(f"**{COCOON}**", _messages(), lambda names: [data])
    assert "- Giá: từ 445.000đ (2 phân loại)" in out


def _fetch(names):
    return [DATA[n] for n in names if n in DATA]


def test_a_number_inside_the_bold_name_is_still_recognised():
    out = render_blocks(f"**1. {GARNIER}**\n\n**2) {COCOON}**", _messages(), _fetch)
    assert f"**{GARNIER}**\n- Giá: 245.000đ" in out and f"**{COCOON}**\n- Giá: từ 445.000đ" in out and "1." not in out


def test_only_detail_lines_right_under_the_name_are_replaced_and_comparison_or_closing_text_stays():
    answer = (f"**{GARNIER}**\nCông dụng: tự viết\n* **Công dụng chính:** làm sạch sâu\n* **Loại da phù hợp:** da dầu\n\n"
              "Tóm tắt:\nCông dụng: Garnier hợp da mụn hơn.\n- Giá: hai sản phẩm gần nhau")
    out = render_blocks(answer, _messages(), _fetch)
    assert "tự viết" not in out
    assert "* **Công dụng chính:** làm sạch sâu" in out and "* **Loại da phù hợp:** da dầu" in out
    assert "Công dụng: Garnier hợp da mụn hơn." in out and "- Giá: hai sản phẩm gần nhau" in out


def test_a_product_details_turn_keeps_the_models_own_variant_prices_and_stock():
    details = ToolMessage(f'[{{"product": "{COCOON}", "variants": ["30ml: 245.000đ, còn hàng", "70ml: 445.000đ, tạm hết"]}}]',
                          tool_call_id="t2", name="get_product_details")
    answer = f"**{COCOON}**\n- Giá: 30ml 245.000đ (còn hàng), 70ml 445.000đ (tạm hết)"
    assert render_blocks(answer, [*_messages(), details], _fetch) == answer




def test_the_from_price_comes_from_the_cheapest_variant_on_sale():
    data = {**DATA[COCOON], "sale_price": 445000, "from_price": 245000}
    out = render_blocks(f"**{COCOON}**", _messages(), lambda names: [data])
    assert "- Giá: từ 245.000đ (30ml | 70ml)" in out


def test_a_bold_name_off_only_by_spacing_or_case_is_set_to_the_data_name_even_on_a_details_turn():
    details = ToolMessage('[{"product": "Son Kem 3CE Blur Water Tint", "attributes": {}}]', tool_call_id="t3",
                          name="get_product_details")
    msgs = [HumanMessage("son 3ce blur water tint còn hàng ko"), details]
    out = render_blocks("Dạ, **Son Kem 3CEBlur Water Tint** còn hàng, giá **289.000đ**.", msgs, _fetch)
    assert out == "Dạ, **Son Kem 3CE Blur Water Tint** còn hàng, giá **289.000đ**."
