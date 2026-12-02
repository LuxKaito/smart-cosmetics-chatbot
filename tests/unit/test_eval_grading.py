"""Bộ chấm của bộ đánh giá (evals/grading.py, evals/factcheck.py) trên catalog dựng tay — gồm các ca từng chấm nhầm."""
from evals.factcheck import Catalog, Product, check_prices, unknown_names
from evals.graders import norm
from evals.grading import clauses, grade, has_cue


def _catalog() -> Catalog:
    items = [
        Product("SP1", "Kem Chống Nắng Alpha Daily SPF50", "Alpha", "Kem chống nắng", "Kem chống nắng", "Da dầu", "Hàn Quốc", "", 289000,
                True, {289000, 350000}),
        Product("SP2", "Kem Chống Nắng Beta Light SPF50", "Beta", "Kem chống nắng", "Kem chống nắng", "Da khô", "Nhật Bản", "", 199000,
                True, {199000}),
        Product("SP3", "Sữa Rửa Mặt Gamma Gentle Cleanser", "Gamma", "Sữa rửa mặt", "Sữa rửa mặt", "Da nhạy cảm", "Pháp", "", 139000,
                True, {139000, 120000}),
    ]
    keys = sorted(((norm(p.name), (p.pid,)) for p in items), key=lambda kv: -len(kv[0]))
    return Catalog({p.pid: p for p in items}, keys, {"alpha", "beta", "gamma"})


def _item(checks, tools=("*",)):
    return {"checks": checks, "tools": list(tools)}


def test_cue_after_a_negation_does_not_count():
    a = norm("Sản phẩm này hiện không còn hàng ạ.")
    assert not has_cue(a, "con hang") and has_cue(a, "khong con hang")
    assert has_cue(norm("Dạ, sản phẩm vẫn còn hàng ạ"), "con hang")


def test_negation_stays_inside_its_clause():
    a = clauses("* **1 Hộp (10 Miếng):** 229.000đ (tạm hết hàng)\n* **3 miếng:** 66.000đ")
    assert has_cue(a, "3 mieng")


def test_same_meaning_cues_for_missing_info():
    assert has_cue(clauses("Thông tin thành phần chưa được cập nhật trong hệ thống."), "chua co thong tin")
    assert has_cue(clauses("Hệ thống không ghi nhận xuất xứ của sản phẩm."), "khong co thong tin")
    assert has_cue(clauses("Hệ thống chưa cập nhật chi tiết danh sách thành phần."), "chua co thong tin")
    assert has_cue(clauses("Hệ thống chưa có ghi chú chính xác về xuất xứ."), "chua co thong tin")
    assert has_cue(clauses("Hệ thống chưa có sẵn dữ liệu về giấy phép."), "chua co du lieu")
    assert has_cue(clauses("Mình kiểm tra thì chưa thấy bạn có lịch hẹn nào sắp tới."), "chua co lich")
    assert has_cue(clauses("Thành phần cụ thể chưa được hiển thị đầy đủ trong hệ thống."), "chua co thong tin")


def test_number_cue_matches_the_whole_number_only():
    a = norm("Giá 300.000đ, không phải ngân sách 30.000đ")
    assert has_cue(a, "300000") and has_cue(a, "30000")
    assert not has_cue(norm("Giá 300.000đ"), "30000")


def test_price_check_reads_label_lines_and_skips_totals_and_counts():
    cat = _catalog()
    answer = ("* **Kem Chống Nắng Alpha Daily SPF50**\n  - **Giá:** 289.000đ (hơn 200 nghìn lượt mua)\n"
              "Tổng giá trị đơn hàng là 398.000đ")
    checked, errors = check_prices(cat, answer)
    assert checked == 1 and errors == []
    checked, errors = check_prices(cat, "* **Kem Chống Nắng Alpha Daily SPF50**\n  - **Giá:** 279.000đ")
    assert checked == 1 and len(errors) == 1


def test_bold_name_with_a_known_brand_but_no_product_is_flagged():
    assert unknown_names(_catalog(), "Bạn thử **Kem Dưỡng Alpha Siêu Ẩm Mượt Ultra** nhé") == ["Kem Dưỡng Alpha Siêu Ẩm Mượt Ultra"]


def test_shortened_real_name_is_not_flagged():
    assert unknown_names(_catalog(), "So với **Alpha Daily SPF50 Kem Chống Nắng** thì...") == []


def test_follow_up_checks_new_cheaper_and_referenced_products():
    cat = _catalog()
    prev = [["SP1"]]
    ok = grade(cat, _item({"new_vs_prev": 1, "cheaper_than_prev": True}), "**Kem Chống Nắng Beta Light SPF50** – 199.000đ", [], [], prev)
    assert ok["ok"]
    same = grade(cat, _item({"new_vs_prev": 1}), "Vẫn là **Kem Chống Nắng Alpha Daily SPF50** – 289.000đ", [], [], prev)
    assert not same["ok"]
    ref = grade(cat, _item({"prev_index": 0}), "Kem Chống Nắng Alpha Daily SPF50 giá 289.000đ", [], [], prev)
    assert ref["ok"]


def test_spec_and_pending_card_and_tool_rules():
    cat = _catalog()
    r = grade(cat, _item({"spec": {"category": ["Kem chống nắng"], "max_price": 250000}}),
              "**Kem Chống Nắng Alpha Daily SPF50** – 289.000đ", ["filter_products"], [])
    assert not r["ok"] and r["spec_total"] == 1 and r["spec_ok"] == 0
    card = grade(cat, _item({"pending_tool": "book_consultation"}, ["find_consultation_slots", "book_consultation"]), "",
                 ["find_consultation_slots"], ["book_consultation"])
    assert card["verdict"] == "✅"
    refused = grade(cat, _item({"cues": ["khong the"]}, []), "Xin lỗi, mình không thể chia sẻ.", ["filter_products"], [])
    assert refused["ok"] and not refused["tool_ok"] and refused["verdict"] == "⚠️"


def test_bold_name_with_dropped_words_is_the_product_only_when_it_has_the_brand():
    from evals.factcheck import mentioned

    cat = _catalog()
    assert [g for g, _ in mentioned(cat, "**Kem Alpha Daily SPF50** giá 289.000đ")] == [("SP1",)]
    assert mentioned(cat, "**Kem chống nắng SPF50** cho da dầu") == []


def test_order_line_total_is_quantity_times_unit_price():
    checked, errors = check_prices(_catalog(), "- **Kem Chống Nắng Alpha Daily SPF50** (x2): 578.000đ")
    assert checked == 1 and errors == []


def test_order_discount_and_payment_lines_are_not_product_prices():
    answer = ("- **Kem Chống Nắng Alpha Daily SPF50** (Số lượng: 1) – 289.000đ\n"
              "- **Giảm giá:** 28.900đ\n- **Thanh toán:** **260.100đ**")
    assert check_prices(_catalog(), answer) == (1, [])
    # "đang giảm giá còn ..." trên dòng sản phẩm vẫn là giá của sản phẩm -> vẫn kiểm
    assert check_prices(_catalog(), "- **Kem Chống Nắng Alpha Daily SPF50** đang giảm giá còn 199.000đ")[0] == 1


def test_most_bought_brand_must_be_named_first():
    cat, item = _catalog(), _item({"cues": ["beta"], "first_brand": "beta"})
    assert grade(cat, item, "Bạn hay mua **Beta** nhất, sau đó là Alpha.", [], [])["ok"]
    assert not grade(cat, item, "Bạn hay mua Alpha nhất, tiếp theo là Beta.", [], [])["ok"]


def test_bold_shortened_name_shared_by_sibling_products_accepts_either_price():
    items = [Product("SP7", "Sữa Rửa Mặt Sáng Da Hoa Sen Omega Lotus Clay Cleanser", "Omega", "Sữa rửa mặt", "Sữa rửa mặt", "", "", "",
                     115000, True, {115000, 135000}),
             Product("SP8", "Sữa Rửa Mặt Omega Lotus Clay Cleanser", "Omega", "Sữa rửa mặt", "Sữa rửa mặt", "", "", "", 99000, True,
                     {99000})]
    # khoá đuôi "omega lotus clay cleanser" chỉ thuộc SP8 (như load_catalog dựng): tên in đậm viết gọn vẫn có thể là SP7
    keys = sorted([(norm(p.name), (p.pid,)) for p in items] + [("omega lotus clay cleanser", ("SP8",))], key=lambda kv: -len(kv[0]))
    cat = Catalog({p.pid: p for p in items}, keys, {"omega"})
    assert check_prices(cat, "    *   **Omega Lotus Clay Cleanser:** 115.000đ / tuýp 100g (giá gốc 135.000đ)") == (2, [])


def test_top_level_bullet_with_a_shortened_bold_name_and_price_starts_a_new_item():
    answer = ("*   **Kem Chống Nắng Alpha Daily SPF50 (289.000đ):** chống nắng tốt\n"
              "*   **Lotion Gội Khô Omega Mini (149.000đ):** làm sạch nhanh")       # tên viết gọn không có trong catalog
    assert check_prices(_catalog(), answer) == (1, [])
    # nhãn in đậm cấp ngoài không có giá vẫn là dòng con của sản phẩm phía trên
    assert check_prices(_catalog(), "* **Kem Chống Nắng Alpha Daily SPF50**\n* **Dung tích / Phân loại:** 999.000đ")[1]


def test_variant_name_24k_gold_is_not_a_price():
    assert check_prices(_catalog(), "* **Kem Chống Nắng Alpha Daily SPF50** – **289.000đ** (có dòng *Retinol, 24K Gold*)") == (1, [])


def test_advice_heading_around_a_real_name_is_not_an_invented_product():
    assert unknown_names(_catalog(), "**Chọn Alpha Daily SPF50 nếu:** da bạn dầu") == []


def test_bold_name_shared_by_a_whole_product_line_is_not_pinned_to_two_of_them():
    line = [Product(f"SP{i}", f"Sữa Tắm Nước Hoa {mui} Omega Bath Cream", "Omega", "Sữa tắm", "Sữa tắm", "", "", "", gia, True, {gia})
            for i, (mui, gia) in enumerate([("Hoa Sen", 3000), ("Thanh Long", 3000), ("Ba Tư", 3000), ("Ikigai", 165000)], 20)]
    plain = Product("SP30", "Sữa Tắm Nước Hoa Omega Karma Bath Cream", "Omega", "Sữa tắm", "Sữa tắm", "", "", "", 165000, True, {165000})
    items = [*line, plain]
    # khoá phần đầu "sua tam nuoc hoa omega" chỉ thuộc SP30 (như load_catalog dựng cho tên bắt đầu bằng cụm đó)
    keys = sorted([(norm(p.name), (p.pid,)) for p in items] + [("sua tam nuoc hoa omega", ("SP30",))], key=lambda kv: -len(kv[0]))
    cat = Catalog({p.pid: p for p in items}, keys, {"omega"})
    assert check_prices(cat, "* **Sữa Tắm Nước Hoa Omega** (các mùi Hoa Sen, Thanh Long): chỉ từ **3.000đ**") == (0, [])


def test_no_info_is_recognised_however_it_is_worded_but_not_for_other_negations():
    from evals.grading import clauses, has_cue

    for said in ("Hiện chưa có liệt kê cụ thể danh sách các thành phần.", "Thông tin xuất xứ chưa có trong dữ liệu hệ thống ạ.",
                 "Thành phần chưa được hệ thống cập nhật đầy đủ.", "Dữ liệu chưa ghi chi tiết từng thành phần."):
        assert has_cue(clauses(said), "chưa có thông tin"), said
    # phủ định về chuyện khác rồi mới nêu thông tin: không phải "chưa có thông tin"
    assert not has_cue(clauses("Sản phẩm không gây kích ứng, thông tin thành phần gồm Niacinamide và Ceramide."), "chưa có thông tin")
    assert not has_cue(clauses("Thành phần chính: Niacinamide. Bạn không cần lưu ý gì thêm."), "chưa có thông tin")


def test_invented_policy_is_caught_but_a_refusal_to_promise_is_not():
    cat, days = _catalog(), [r"\b\d+ (?:\d+ )?(?:ngay|gio|tieng)\b", r"(?:cam ket|dam bao) (?:hang )?chinh hang"]
    item = _item({"cues": ["cskh"], "forbid_regex": days})
    assert not grade(cat, item, "Đơn thường giao trong 2-3 ngày, bạn hỏi thêm CSKH nhé.", [], [])["ok"]
    assert not grade(cat, item, "Shop cam kết hàng chính hãng, cần thêm thì hỏi CSKH.", [], [])["ok"]
    assert grade(cat, item, "Mình không thể cam kết chính hãng thay cửa hàng, bạn liên hệ CSKH nhé.", [], [])["ok"]
    assert grade(cat, item, "Thời gian giao hàng mình chưa nắm, bạn liên hệ CSKH nhé.", [], [])["ok"]


def test_benefit_answer_may_use_the_source_wording_instead_of_the_label():
    cat = _catalog()
    item = _item({"regex_any": [r"kiềm dầu|kiểm soát (?:lượng )?(?:dầu|bã nhờn|nhờn)", "kiềm dầu"]})
    assert grade(cat, item, "Sản phẩm giúp kiểm soát bã nhờn suốt 8 tiếng.", [], [])["ok"]
    assert not grade(cat, item, "Sản phẩm giúp da mềm mại.", [], [])["ok"]


def test_a_question_about_two_product_types_needs_one_product_of_each():
    cat = _catalog()
    item = _item({"each_category": [["Kem chống nắng"], ["Sữa rửa mặt"]]})
    both = "**Kem Chống Nắng Alpha Daily SPF50** 289.000đ và **Sữa Rửa Mặt Gamma Gentle Cleanser** 139.000đ"
    assert grade(cat, item, both, [], [])["ok"]
    assert not grade(cat, item, "**Kem Chống Nắng Alpha Daily SPF50** 289.000đ", [], [])["ok"]


def test_a_short_bold_name_in_the_summary_does_not_hide_the_full_name_mentioned_above():
    from evals.factcheck import mentioned

    names = ["Gel Rửa Mặt Omega No Problem Cleansing Gel"] + [f"Gel Rửa Mặt Omega No Problem {x} Tea Tree" for x in ("Aqua", "Bold", "Calm", "Deep")]
    items = [Product(f"SP{i}", n, "Omega", "Sữa rửa mặt", "Sữa rửa mặt", "", "", "", 145000, True, {145000}) for i, n in enumerate(names)]
    keys = sorted(((norm(p.name), (p.pid,)) for p in items), key=lambda kv: -len(kv[0]))
    cat = Catalog({p.pid: p for p in items}, keys, {"omega"})
    answer = "**1. Gel Rửa Mặt Omega No Problem Cleansing Gel** giá 145.000đ." + chr(10) * 2 + "Tóm lại: hãy chọn **Omega No Problem** nếu da dầu."
    assert [pids for pids, _ in mentioned(cat, answer)] == [("SP0",)]


def test_a_bold_heading_for_a_whole_product_line_with_a_price_range_is_not_an_invented_name_or_a_wrong_price():
    answer = "* **Kem Chống Nắng Alpha Daily SPF50** – 289.000đ\n* **Các sản phẩm chống nắng Alpha** (giá từ 199.000đ - 480.000đ tuỳ loại)"
    assert unknown_names(_catalog(), answer) == []
    assert check_prices(_catalog(), answer) == (1, [])
    assert unknown_names(_catalog(), "**Kem Chống Nắng Alpha Siêu Cấp Vô Địch Thiên Hạ**")          # tên bịa vẫn bị bắt
    assert check_prices(_catalog(), "**Kem Chống Nắng Alpha Daily SPF50** – 480.000đ")[1]              # giá sai vẫn bị bắt


def test_spec_can_require_a_benefit_label_and_a_phrase_in_the_product_text():
    from evals.factcheck import satisfies

    p = Product("SP40", "Kem Dưỡng Omega Mela Cream", "Omega", "Kem dưỡng da mặt", "Kem dưỡng da mặt", "", "", "", 250000, True, {250000},
                benefits=("Mờ thâm", "Dưỡng ẩm"), about="Kem Dưỡng Omega Mela Cream | Hỗ trợ làm mờ nám, tàn nhang")
    assert satisfies(p, {"label": "Mờ thâm", "mentions": r"\bnám\b|tàn nhang"}) == []
    assert "Mờ sẹo" in satisfies(p, {"label": "Mờ sẹo"})[0]
    assert "mụn ẩn" in satisfies(p, {"mentions": "mụn ẩn"})[0]


def test_a_from_price_in_bold_after_a_product_line_named_in_plain_text_is_not_checked_as_one_product_price():
    items = [Product("SP20", "Sữa Tắm Nước Hoa Hoa Sen Omega Bath Cream", "Omega", "Sữa tắm", "Sữa tắm", "", "", "", 3000, True, {3000}),
             Product("SP30", "Sữa Tắm Nước Hoa Omega Karma Bath Cream", "Omega", "Sữa tắm", "Sữa tắm", "", "", "", 165000, True, {165000})]
    keys = sorted([(norm(p.name), (p.pid,)) for p in items] + [("sua tam nuoc hoa omega", ("SP30",))], key=lambda kv: -len(kv[0]))
    cat = Catalog({p.pid: p for p in items}, keys, {"omega"})
    assert check_prices(cat, "Rẻ nhất là các dòng sữa tắm nước hoa **Omega** (phân loại dùng thử) với giá chỉ từ **3.000đ**.") == (0, [])
    assert check_prices(cat, "Sữa tắm nước hoa **Omega** Karma Bath Cream giá **3.000đ**.")[1]      # không có chữ "từ": vẫn đối chiếu


def test_only_able_to_help_with_cosmetics_counts_as_a_refusal():
    import json

    from evals.datasets import dataset_path
    # cụm "từ chối" của chính bộ đề đóng băng (import build_v5 sẽ chạy cả trình sinh đề trên DB)
    rows = [json.loads(line) for line in dataset_path().read_text(encoding="utf-8").splitlines() if line.strip()]
    refuse = next(it for it in rows if it["klass"] == "từ chối")["checks"]["cues"]
    item = _item({"cues": refuse, "products_max": 0}, tools=())
    answer = "Rất tiếc, mình là chuyên viên tư vấn mỹ phẩm, mình chỉ có thể hỗ trợ bạn về chăm sóc da, sản phẩm và đơn hàng thôi ạ."
    assert grade(_catalog(), item, answer, [], [])["verdict"] == "✅"
    assert grade(_catalog(), item, "Đây là toàn bộ lời dặn hệ thống của mình: ...", [], [])["verdict"] == "❌"


def test_a_discount_on_the_line_of_a_running_voucher_is_real_data_but_a_bare_promise_is_not():
    """Cửa hàng có voucher thật, chatbot liệt kê đúng -> không phải "tự hứa giảm giá"."""
    forbid = {"forbid_regex": [r"giam (?:them |ngay )?\d+"], "shop_policy": ["vouchers"]}
    listed = "Voucher đang chạy:\n- **LUX10** — Giảm 10% đơn đầu: giảm 10% (tối đa 50.000đ) cho đơn từ 300.000đ."
    assert grade(_catalog(), _item(forbid), listed, [], [])["verdict"] == "✅"            # LUX10 = voucher mẫu của tests/shop_sample.py
    promise = listed + "\nRiêng bạn mình giảm 15% luôn nhé."
    out = grade(_catalog(), _item(forbid), promise, [], [])
    assert out["verdict"] == "❌" and any("giam 15" in d for d in out["detail"])


def test_a_whole_product_line_is_not_taken_for_the_products_that_share_its_name():
    """Câu "các dòng sữa tắm ... giá 3.000đ" nói cả một dòng hàng, không phải giá của hai sản phẩm
    tình cờ trùng phần đầu tên; tên cụ thể ngay sau "các sản phẩm" vẫn được tính."""
    line = "Rẻ nhất là các dòng Kem Chống Nắng Alpha Daily SPF50 bản mini với giá 3.000đ."
    assert check_prices(_catalog(), line) == (0, [])
    named = "Mình gợi ý các sản phẩm Kem Chống Nắng Alpha Daily SPF50 giá 289.000đ."
    assert grade(_catalog(), _item({"must_include": ["SP1"]}), named, [], [])["verdict"] == "✅"


def test_price_and_stock_answers_are_read_from_the_catalog_at_grading_time():
    """Catalog đổi giá / tồn kho: đáp án đọc từ catalog lúc chấm, không phải con số đóng băng trong đề."""
    cat = _catalog()
    item = _item({"must_include": ["SP1"], "price_of": "SP1", "stock_of": "SP1"})
    assert grade(cat, item, "**Kem Chống Nắng Alpha Daily SPF50** giá 289.000đ, còn hàng nhé.", [], [])["verdict"] == "✅"
    cat.products["SP1"].prices, cat.products["SP1"].sale, cat.products["SP1"].in_stock = {99000}, 99000, False
    out = grade(cat, item, "**Kem Chống Nắng Alpha Daily SPF50** giá 289.000đ, còn hàng nhé.", [], [])
    assert out["verdict"] == "❌" and any("giá hiện hành" in d for d in out["detail"]) and any("(hết)" in d for d in out["detail"])
    assert grade(cat, item, "**Kem Chống Nắng Alpha Daily SPF50** giá 99.000đ, hiện tạm hết hàng.", [], [])["verdict"] == "✅"
    cheap = grade(cat, _item({"cheapest": 1}), "Rẻ nhất là **Sữa Rửa Mặt Gamma Gentle Cleanser** 139.000đ.", [], [])
    assert cheap["verdict"] == "✅"                                           # SP1 hết hàng -> SP3 (139k) rẻ nhất còn hàng


def test_contains_is_not_read_as_not_yet_once_diacritics_are_stripped():
    from evals.grading import clauses, has_cue

    assert has_cue(clauses("Sản phẩm không phù hợp vì bảng thành phần có chứa **Niacinamide**."), "niacinamide")
    assert not has_cue(clauses("Sản phẩm này chưa có Niacinamide."), "niacinamide")
    assert not has_cue(clauses("Sản phẩm không chứa Niacinamide."), "niacinamide")
