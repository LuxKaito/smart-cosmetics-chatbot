"""Làm sạch + bổ sung catalog Lâm Thảo trên mẫu nhỏ — không cần database."""
from random import Random

from chatbot.seeding.enrich import (
    SKIN_TYPES,
    benefit_bullets,
    benefit_tags,
    canonical_ingredients,
    extract_actives,
    extract_volume,
    infer_skin_types,
    join_benefits,
    split_skin_types,
    synth_reviews,
)


# Loại da
def test_split_skin_types_dedups_and_keeps_only_known_values():
    assert split_skin_types("Da thường/Mọi loại da, Da nhạy cảm, Da thường/Mọi loại da") == [
        "Da thường/Mọi loại da", "Da nhạy cảm"]
    assert split_skin_types("Đang cập nhật") == []
    assert split_skin_types(None) == []
    assert set(SKIN_TYPES) == {"Da dầu/Hỗn hợp dầu", "Da khô/Hỗn hợp khô", "Da nhạy cảm", "Da mụn", "Da thường/Mọi loại da"}


def test_infer_skin_types_reads_explicit_phrases_only():
    assert infer_skin_types("Gel Rửa Mặt Cho Da Dầu Mụn") == ["Da dầu/Hỗn hợp dầu", "Da mụn"]
    assert infer_skin_types("Kem Dưỡng Cho Da Khô Và Nhạy Cảm") == ["Da khô/Hỗn hợp khô", "Da nhạy cảm"]
    assert infer_skin_types("Sữa Rửa Mặt Dịu Nhẹ Cho Mọi Loại Da") == ["Da thường/Mọi loại da"]
    assert infer_skin_types("Son Kem Lì Màu Đỏ") == []
    assert infer_skin_types("Không dành cho da nhạy cảm") == []          # câu phủ định không tính


# Hoạt chất
def test_extract_actives_from_inci_in_order_and_canonical():
    inci = "Aqua, Niacinamide, Glycerin, Sodium Hyaluronate, Salicylic Acid, Centella Asiatica Extract, Panthenol"
    assert extract_actives(inci) == ["Niacinamide", "Hyaluronic Acid", "Salicylic Acid (BHA)", "Centella Asiatica",
                                     "Panthenol (Vitamin B5)"]


def test_extract_actives_respects_word_boundaries_and_limit():
    assert extract_actives("Zincum, Retinolate-free base") == []
    many = "Niacinamide, Retinol, Ascorbic Acid, Ceramide NP, Panthenol, Allantoin, Squalane, Peptide"
    assert len(extract_actives(many, limit=6)) == 6


def test_canonical_ingredients_unifies_synonyms_and_keeps_unknown():
    out = canonical_ingredients("Vitamin B5 (Panthenol), Sodium Hyaluronate (Hyaluronic Acid), Dầu nghệ Hưng Yên")
    assert out == ["Panthenol (Vitamin B5)", "Hyaluronic Acid", "Dầu nghệ Hưng Yên"]
    assert canonical_ingredients(None) == []


# Công dụng
def test_benefit_tags_from_keywords():
    tags = benefit_tags("Giúp kiềm dầu, giảm mụn và dưỡng ẩm cho da, chống nắng SPF50")
    assert {"Kiềm dầu", "Giảm mụn", "Dưỡng ẩm", "Chống nắng"} <= set(tags)
    assert benefit_tags(None) == []


def test_benefit_bullets_keep_every_line_of_the_source_in_full():
    text = ("Đoạn mở đầu dài dòng.\n⇒ Làm sạch da nhẹ nhàng: Giúp loại bỏ bụi bẩn; không khô căng.\n- Thiết kế siêu mỏng 3mm, thoáng khí hơn."
            "\n→ Dòng ba\n• Dòng bốn\n⇒ " + "x" * 400)
    out = benefit_bullets(text)
    assert out[0] == "Làm sạch da nhẹ nhàng: Giúp loại bỏ bụi bẩn, không khô căng"      # giữ cả phần sau dấu ":", ";" -> ","
    assert out[1:4] == ["Thiết kế siêu mỏng 3mm, thoáng khí hơn", "Dòng ba", "Dòng bốn"]
    assert len(out) == 5 and len(out[4]) <= 300                                       # không giới hạn 3 câu; chỉ chặn câu quá dài


def test_benefit_text_without_bullets_gives_its_first_three_sentences():
    assert benefit_bullets("Câu một về sản phẩm. Câu hai nói thêm! Câu ba kết lại. Câu bốn bị bỏ.") == [
        "Câu một về sản phẩm", "Câu hai nói thêm!", "Câu ba kết lại"]
    assert benefit_bullets(None) == [] and benefit_bullets("nan") == []


def test_benefits_hold_only_labels_and_highlights_hold_the_product_specific_lines():
    from chatbot.seeding.enrich import highlights

    assert join_benefits(["Dưỡng ẩm", "Làm sạch", "Dưỡng ẩm"]) == "Dưỡng ẩm; Làm sạch"
    assert join_benefits([]) is None
    bullets = ["Dưỡng ẩm", "Kết cấu mỏng nhẹ, thấm nhanh", "Mint Green Color"]
    assert highlights(bullets, ["Dưỡng ẩm"], "Mint Green | Latte Beige") == "Kết cấu mỏng nhẹ, thấm nhanh"
    assert highlights([], ["Dưỡng ẩm"]) is None


def test_labels_respect_the_product_group():
    from chatbot.seeding.enrich import BENEFIT_TAGS

    concealer = benefit_tags("⇒ Che phủ quầng thâm mắt, vết mụn và nếp nhăn", name="Kem Che Khuyết Điểm X",
                             category="Che khuyết điểm", group="Trang Điểm")
    assert concealer == ["Che phủ khuyết điểm"]                       # không mang nhãn chăm sóc da: Mờ thâm, Giảm mụn, Chống lão hoá
    brush = benefit_tags("- Tán đều kem che khuyết điểm, che phủ tốt", name="Cọ Che Khuyết Điểm X",
                         category="Dụng cụ trang điểm", group="Trang Điểm")
    assert brush == []                                                # dụng cụ không có công dụng mỹ phẩm
    cleanser = benefit_tags("⇒ Làm sạch bụi bẩn, dầu thừa và thông thoáng lỗ chân lông", name="Gel Rửa Mặt X",
                            category="Sữa rửa mặt", group="Chăm Sóc Da Mặt")
    assert cleanser == ["Làm sạch"]                                   # "dầu thừa" / "lỗ chân lông" chưa phải kiềm dầu / se khít
    serum = benefit_tags("⇒ Kiểm soát dầu, se khít lỗ chân lông, mờ vết thâm", name="Serum X", category="Serum / Tinh chất",
                         group="Chăm Sóc Da Mặt")
    assert {"Kiềm dầu", "Se khít lỗ chân lông", "Mờ thâm"} <= set(serum) <= set(BENEFIT_TAGS)
    lipstick = benefit_tags("⇒ Lên màu chuẩn, chất son lì mịn, bền màu", name="Son Kem X", category="Son kem / Tint", group="Trang Điểm")
    assert {"Lên màu chuẩn", "Mịn lì", "Lâu trôi"} <= set(lipstick)


def test_customer_wording_maps_to_labels():
    from chatbot.seeding.enrich import benefit_tags_for_query

    cases = {"cấp ẩm": ["Dưỡng ẩm"], "thâm": ["Mờ thâm"], "gàu": ["Giảm gàu"], "chịu nước": ["Chống nước"], "trắng răng": ["Trắng răng"],
             "Kiềm dầu": ["Kiềm dầu"], "kích ứng": ["Làm dịu da"], "zzzq": []}
    assert {k: benefit_tags_for_query(k) for k in cases} == cases


def test_scar_label_means_fading_existing_scars_not_prevention_or_makeup():
    from chatbot.seeding.enrich import benefit_tags, benefit_tags_for_query

    face = {"group": "Chăm Sóc Da Mặt"}
    assert "Mờ sẹo" in benefit_tags("Hỗ trợ làm mờ sẹo và vết thâm do mụn", name="Mặt nạ A", category="Mặt nạ", **face)
    assert "Mờ sẹo" in benefit_tags("Hỗ trợ tái tạo cấu trúc da, làm đầy sẹo", name="Serum B", category="Serum / Tinh chất", **face)
    assert "Mờ sẹo" not in benefit_tags("Giảm nguy cơ để lại thâm sẹo sau mụn", name="Miếng dán C", category="Trị mụn / Miếng dán mụn", **face)
    assert "Mờ sẹo" not in benefit_tags("Làm mờ lỗ chân lông, sẹo mụn", name="Kem nền D", category="Kem nền", group="Trang Điểm")
    cases = {"làm đầy sẹo lõm": ["Mờ sẹo"], "kem trị sẹo rỗ": ["Mờ sẹo"], "mờ thâm sẹo": ["Mờ sẹo"], "mờ thâm": ["Mờ thâm"]}
    assert {k: benefit_tags_for_query(k) for k in cases} == cases                # hỏi "thâm sẹo" thì lọc theo sẹo


# Dung tích
def test_extract_volume():
    assert extract_volume("Son Kem Lì 3.5g") == "3.5g"
    assert extract_volume(None, "Thương hiệu: X\nDung tích: 200 ml") == "200ml"
    assert extract_volume("Mặt Nạ Giấy Hộp 10 Miếng") == "10 miếng"
    assert extract_volume("Cọ Trang Điểm") is None


# Chỉ số giả lập
def test_synth_reviews_is_deterministic_and_bounded():
    assert synth_reviews(0, Random(1)) == (None, 0, 0)
    a, b = synth_reviews(5000, Random(7)), synth_reviews(5000, Random(7))
    assert a == b
    rating, reviews, qa = a
    assert 3.8 <= rating <= 5.0 and round(rating, 1) == rating
    assert 0 < reviews <= 500 and 0 <= qa <= reviews


# Danh mục
from chatbot.seeding.category_map import map_category  # noqa: E402


def test_map_category_fixes_known_vote_errors_and_groups():
    assert map_category("Chăm Sóc Da Mặt", "Làm Sạch Da", "Tẩy Tế Bào Chết Da Mặt", "Tẩy Da Chết X") == (
        "Tẩy tế bào chết da mặt", "Chăm Sóc Da Mặt")
    assert map_category("Chăm Sóc Da Mặt", "Chống Nắng Da Mặt", "Chưa phân loại", "Kem Chống Nắng Y") == (
        "Kem chống nắng", "Chăm Sóc Da Mặt")
    assert map_category("Nước Hoa", "Nước Hoa Nữ", "Chưa phân loại", "Nước Hoa Z") == ("Nước hoa", "Chăm Sóc Cơ Thể")
    assert map_category("Chăm Sóc Da Mặt", "Dụng Cụ / Phụ Kiện Chăm Sóc Da", "Dụng Cụ / Máy Rửa Mặt", "Máy Rửa Mặt") == (
        "Dụng cụ chăm sóc da", "Chăm Sóc Da Mặt")


def test_map_category_name_rules_and_combo_and_unknown():
    assert map_category("Chăm Sóc Da Mặt", "Dưỡng Ẩm", "Kem / Gel / Dầu Dưỡng", "Dầu Dưỡng Hoa Hồng")[0] == "Dầu dưỡng da"
    assert map_category("Chăm Sóc Da Mặt", "Dưỡng Ẩm", "Kem / Gel / Dầu Dưỡng", "Kem Dưỡng Chiết Xuất Dầu Cá Hồi")[0] == (
        "Kem dưỡng da mặt")
    assert map_category("Chăm Sóc Da Mặt", "Đặc Trị", "Serum / Tinh Chất", "Bộ Sản Phẩm Dưỡng Da 3 Món")[0] == (
        "Bộ / Combo nhiều loại")
    assert map_category("Trang Điểm", "Dụng Cụ Trang Điểm", "Cọ Trang Điểm", "Bộ Cọ 5 Cây Travel Kit")[0] == (
        "Dụng cụ trang điểm")                                                   # bộ cọ không phải combo mỹ phẩm
    assert map_category(None, None, None, "FLASH DEAL") == (None, None)


# Làm sạch catalog
import pandas as pd  # noqa: E402

from chatbot.seeding.lamthao import SEED_COLUMNS, clean_lamthao  # noqa: E402


def _lt(**over):
    row = {"product_name_vn": "Sữa Rửa Mặt A Cho Da Dầu 100ml", "product_name_en": "Cleanser A", "description": "Mô tả",
           "short_description": "Giúp làm sạch sâu", "benefits": "Mở đầu\n⇒ Kiềm dầu hiệu quả: chi tiết", "volume": None,
           "brand": "BrandA", "origin": "Hàn Quốc", "skin_type": "Đang cập nhật", "original_price": 200000.0,
           "sale_price": 150000.0, "rating": None, "review_count": None, "qa_count": None, "image_url": "https://x/a.png",
           "category_level_1": "Sức Khỏe - Làm Đẹp", "category_level_2": "Chăm Sóc Da Mặt", "category_level_3": "Làm Sạch Da",
           "category_level_4": "Sữa Rửa Mặt", "main_ingredients": None, "full_ingredients": "Aqua, Niacinamide, Salicylic Acid",
           "usage_instructions": "Dùng sáng tối", "product_id": 111, "product_url": "https://shop/a", "sold_count": 1000,
           "available": True, "total_inventory": 12, "variant_count": 1, "variant_names": "Default Title", "specs": None}
    return {**row, **over}


def test_clean_lamthao_rules():
    raw = pd.DataFrame([
        _lt(),
        _lt(product_name_vn="Sữa Rửa Mặt A Cho Da Dầu  100ml", brand="dup"),            # trùng tên sau chuẩn hoá
        _lt(product_name_vn="Không Giá", sale_price=None, original_price=None),
        _lt(product_name_vn="Đồ Gia Dụng", category_level_1="Gia Dụng & Đời Sống"),
        _lt(product_name_vn="Son B", category_level_2="Trang Điểm", category_level_3="Trang Điểm Môi",
            category_level_4="Son Kem / Tint", brand="BrandA", origin="Đang cập nhật", sold_count=-5, available=False,
            total_inventory=-3, variant_count=2, variant_names="01 Đỏ | 02 Hồng", full_ingredients=None),
    ])
    out = clean_lamthao(raw)
    assert out["product_name_vn"].tolist() == ["Sữa Rửa Mặt A Cho Da Dầu 100ml", "Son B"]
    assert list(out.columns) == SEED_COLUMNS and "product_id" not in out.columns
    assert out.iloc[0]["source_product_id"] == 111 and out.iloc[0]["image_urls"] == "https://x/a.png"
    a, b = out.iloc[0], out.iloc[1]
    assert (a["category"], a["category_group"]) == ("Sữa rửa mặt", "Chăm Sóc Da Mặt")
    assert a["skin_type"] == "Da dầu/Hỗn hợp dầu"                       # suy từ tên vì nguồn "Đang cập nhật"
    assert a["main_ingredients"] == "Niacinamide, Salicylic Acid (BHA)"
    assert "Kiềm dầu" in a["benefits"] and "Làm sạch" in a["benefits"]
    assert a["volume"] == "100ml" and a["stock_quantity"] == 12 and bool(a["is_active"]) is True
    assert pd.isna(a["variant_names"]) and a["review_count"] > 0
    assert pd.isna(b["origin"])                                         # thương hiệu mới có MỘT sản phẩm ghi xuất xứ: không đoán
    assert b["sold_count"] == 0 and b["stock_quantity"] == 0 and bool(b["is_active"]) is True
    assert pd.isna(b["rating"]) and b["review_count"] == 0             # chưa bán -> chưa có đánh giá
    assert b["variant_names"] == "01 Đỏ | 02 Hồng" and pd.isna(b["skin_type"])


def test_skin_types_named_in_title_are_merged_with_source():
    raw = pd.DataFrame([_lt(product_name_vn="Tinh Chất Giảm Mụn Cho Da Dầu Mụn X", skin_type="Da dầu/Hỗn hợp dầu")])
    assert clean_lamthao(raw).iloc[0]["skin_type"] == "Da dầu/Hỗn hợp dầu, Da mụn"


def test_benefit_tag_guards_and_marketing_ingredients():
    from chatbot.seeding.enrich import benefit_tags, canonical_ingredients, labelled_volume

    remover = benefit_tags("⇒ Làm sạch lớp trang điểm, bã nhờn và kem chống nắng", name="Nước Tẩy Trang X",
                           category="Tẩy trang", group="Chăm Sóc Da Mặt")
    assert "Chống nắng" not in remover and "Tẩy trang" in remover
    sun = benefit_tags("⇒ Bảo vệ da", name="Kem Chống Nắng SPF50", category="Kem chống nắng", group="Chăm Sóc Da Mặt")
    assert "Chống nắng" in sun
    assert "Lâu trôi" not in benefit_tags("giữ màu tóc", name="Dầu Gội", category="Dầu gội", group="Chăm Sóc Tóc Và Da Đầu")
    assert canonical_ingredients("Micellar Technology, Axit Salicylic công nghệ vi bao, Hệ thống cấp ẩm, Glycerin") == [
        "Salicylic Acid (BHA)", "Glycerin"]
    assert labelled_volume("Thương hiệu: X\nDung tích: 30ml\nCó 2 lớp") == "30ml"
    assert labelled_volume("Tăng 2 lần độ ẩm trong 10 ml") is None


def test_promo_prefix_is_stripped_and_variants_are_mapped():
    from chatbot.seeding.lamthao_variants import build_variants

    raw = pd.DataFrame([_lt(product_name_vn="[WEB: TẶNG CHẬU RỬA CỌ] Soáp Rửa Cọ X", product_id=7,
                            image_urls="https://x/1.png | https://x/2.png | https://x/1.png")])
    out = clean_lamthao(raw)
    assert out.iloc[0]["product_name_vn"] == "Soáp Rửa Cọ X"
    assert out.iloc[0]["image_urls"] == "https://x/1.png | https://x/2.png"
    products = out.assign(product_id=["SP000001"])
    variants = pd.DataFrame([
        {"variant_id": 11, "source_product_id": 7, "variant_title": "88ml", "sale_price": 144000, "original_price": 170000,
         "available": True, "inventory_quantity": 3, "barcode": 123.0, "sku": "A1", "image_url": "https://x/v11.png",
         "variant_url": "u"},
        {"variant_id": 12, "source_product_id": 7, "variant_title": "7ml", "sale_price": 29000, "original_price": None,
         "available": False, "inventory_quantity": -2, "barcode": None, "sku": None, "image_url": None, "variant_url": "u"},
        {"variant_id": 13, "source_product_id": 7, "variant_title": "473ml", "sale_price": 351000, "original_price": None,
         "available": False, "inventory_quantity": 0, "barcode": None, "sku": None, "image_url": None, "variant_url": "u"},
        {"variant_id": 99, "source_product_id": 999, "variant_title": "x", "sale_price": 1, "available": True},   # SP đã bị loại
    ])
    rows = build_variants(variants, products, {"12": "https://x/v12.png"})
    assert [r["variant_id"] for r in rows] == [11, 12, 13] and all(r["product_id"] == "SP000001" for r in rows)
    assert rows[0]["barcode"] == "123" and rows[1]["inventory_quantity"] == 0
    assert (rows[1]["image_url"], rows[1]["image_is_fallback"]) == ("https://x/v12.png", False)    # lấy từ crawl bổ sung
    assert (rows[2]["image_url"], rows[2]["image_is_fallback"]) == ("https://x/a.png", True)        # không có -> ảnh chính


def test_water_resistant_reads_full_text_for_sunscreen_and_makeup_only():
    from chatbot.seeding.enrich import water_resistant

    assert water_resistant("Kem X", "Kết cấu mỏng nhẹ, khả năng chống nước 80 phút.", category="Kem chống nắng")
    assert water_resistant("Mascara Y Waterproof", None, category="Mascara / Lông mi", group="Trang Điểm")
    assert not water_resistant("Kem X", "Sản phẩm không chống nước, thoa lại sau khi bơi.", category="Kem chống nắng")
    assert not water_resistant("Máy Sấy Z", "Thân máy chống nước", category="Máy sấy tóc", group="Chăm Sóc Tóc Và Da Đầu")


def test_query_naming_hair_or_skin_only_maps_to_that_sides_labels():
    from chatbot.seeding.enrich import benefit_tags_for_query

    assert benefit_tags_for_query("phục hồi tóc") == ["Phục hồi tóc hư tổn"]
    assert benefit_tags_for_query("dưỡng tóc phục hồi") == ["Phục hồi tóc hư tổn"]
    assert benefit_tags_for_query("phục hồi da sau mụn") == ["Phục hồi da"]
    assert benefit_tags_for_query("bổ sung độ ẩm") == ["Dưỡng ẩm"]
    assert benefit_tags_for_query("mượt tóc") == ["Suôn mượt"]
    # không mẫu nào khớp thì dò từ khoá ngắn; câu nói rõ "tóc" không nhận nhãn của da
    assert benefit_tags_for_query("trị thâm") == ["Mờ thâm"]
    assert benefit_tags_for_query("trắng") == ["Làm sáng da"]
    assert benefit_tags_for_query("tóc rụng nhiều") == ["Ngăn rụng tóc"]
    assert benefit_tags_for_query("sáng bóng tóc") == []


def test_skin_labels_are_not_given_to_oral_or_intimate_care():
    from chatbot.seeding.enrich import benefit_tags

    assert benefit_tags("Giúp răng trắng sáng, làm dịu nướu", name="Kem Đánh Răng X", category="Kem đánh răng",
                        group="Chăm Sóc Cá Nhân") == ["Trắng răng"]


def test_a_product_without_benefits_takes_them_from_the_same_product_in_the_other_catalogue():
    import pandas as pd

    from chatbot.seeding.lamthao import _benefits_of_same_product, _name_key

    hasaki = pd.DataFrame({"brand": ["3CE", "3CE", "Chloé", "Chloé", "Acnes"],
                           "product_name_en": ["Velvet Lip Tint", "Velvet Lip Tint", "Eau De Parfum", "Eau De Parfum", "Wash"],
                           "benefits": ["Lên màu chuẩn; Mềm môi", "Lên màu chuẩn; Mềm môi", "Hương hoa hồng", "Hương gỗ", "Làm sạch"]})
    found = _benefits_of_same_product(hasaki)
    assert found == {_name_key("3ce", "velvet lip tint"): "- Lên màu chuẩn\n- Mềm môi"}      # các màu cùng công dụng -> nhận
    # "Eau De Parfum" gom hai nước hoa khác nhau, "Wash" chỉ một từ -> không đủ chắc là cùng sản phẩm


def test_alcohol_means_drying_alcohol_and_unknown_ingredient_lists_stay_unknown():
    from chatbot.seeding.enrich import avoidable_for_query, contains_flags

    inci = "Water, Cetearyl Alcohol, Glycerin, Dimethicone, Sodium Laureth Sulfate, Methylparaben, Parfum (Fragrance)"
    assert contains_flags(inci) == ["Hương liệu", "Paraben", "Sulfate", "Silicone"]        # cồn béo không phải cồn
    assert contains_flags("Water, Alcohol Denat., Glycerin") == ["Cồn"] and contains_flags("Aqua, Ethanol (5%)") == ["Cồn"]
    assert contains_flags("Water, Glycerin, Niacinamide") == [] and contains_flags(None) is None and contains_flags("nan") is None
    assert avoidable_for_query("cồn") == "Cồn" and avoidable_for_query("không hương liệu") == "Hương liệu"
    assert avoidable_for_query("Niacinamide") is None
    assert avoidable_for_query("Cetyl Alcohol") is None and avoidable_for_query("ethyl alcohol") == "Cồn"


def test_origin_is_filled_from_the_brand_only_when_the_source_agrees_on_two_products():
    from chatbot.seeding.lamthao import _origin_by_brand

    df = pd.DataFrame({"brand": ["A", "a", "B", "B", "C", "D", "D"],
                       "origin": ["Hàn Quốc", "Hàn Quốc", "Đức", "Thái Lan", "Pháp", "Nhật Bản", "Đang cập nhật"]})
    assert _origin_by_brand(df) == {"a": "Hàn Quốc"}        # B: hai nước; C, D: chỉ một sản phẩm ghi xuất xứ


def test_keywords_match_whole_words_and_narrow_needs_are_recognised():
    from chatbot.seeding.enrich import benefit_tags_for_query, narrow_need

    # "tone" không khớp "toner", "ẩm" không khớp "sản phẩm"
    cases = {"toner": [], "sản phẩm": [], "nâng tone": ["Nâng tông"], "độ ẩm": ["Dưỡng ẩm"], "trắng da": ["Làm sáng da"]}
    assert {k: benefit_tags_for_query(k) for k in cases} == cases
    assert narrow_need("Kem trị NÁM rẻ nhất") == ("nám", "tàn nhang")
    assert narrow_need("trị mụn đầu đen ở mũi") == ("mụn đầu đen", "đầu đen")
    assert narrow_need("bị mụn lưng thì dùng gì") == ("mụn lưng", "mụn cơ thể", "mụn ngực")
    assert narrow_need("sản phẩm cho nam") is None and narrow_need("serum mờ thâm") is None and narrow_need("") is None
