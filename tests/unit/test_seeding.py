"""Các hàm làm sạch của seeding và graph_build trên mẫu nhỏ — không cần database."""
import unicodedata

import pandas as pd

from chatbot.knowledge.graph_build import (
    CUSTOMER_FIELDS,
    classify_price_segment,
    customer_to_graph_document,
    order_to_graph_document,
    product_to_graph_document,
    split_benefits,
    split_ingredients,
    to_date,
)
from chatbot.knowledge.graph_build import clean_text as kg_clean_text
from chatbot.seeding.postgres_loader import rows, upsert_sql
from chatbot.seeding.postgres_loader import to_date as loader_to_date
from chatbot.seeding.products import clean_products, clean_text, product_records


def test_clean_text_normalises_nfc_and_whitespace():
    decomposed = unicodedata.normalize("NFD", "Sáp  dưỡng\tmôi\n")
    out = clean_text(decomposed)
    assert out == "Sáp dưỡng môi"
    assert unicodedata.is_normalized("NFC", out)


def test_clean_text_missing_values():
    assert clean_text(None) is None
    assert clean_text(float("nan")) is None
    assert clean_text("   ") is None
    assert clean_text("nan") == "nan"            # bản cho Excel chỉ bỏ rỗng; bản của đồ thị mới coi "nan" là thiếu


def test_graph_clean_text_treats_placeholders_as_missing():
    for value in ("", "nan", "None", "Đang cập nhật", "  đang cập nhật "):
        assert kg_clean_text(value) is None
    assert kg_clean_text("  Da   dầu ") == "Da dầu"


def test_clean_products_dedups_by_normalised_name_and_assigns_ids():
    raw = pd.DataFrame({
        "product_name_vn": ["Kem A", "Kem  A", unicodedata.normalize("NFD", "Sữa B"), None, "Sữa B", "Kem C"],
        "brand": ["x", "y", "z", "w", "v", "u"],
    })
    out = clean_products(raw)
    assert out["product_name_vn"].tolist() == ["Kem A", "Sữa B", "Kem C"]
    assert out["product_id"].tolist() == ["SP000001", "SP000002", "SP000003"]
    assert out["brand"].tolist() == ["x", "z", "u"]            # giữ dòng đầu của mỗi nhóm trùng
    assert out.columns[0] == "product_id"


def test_product_records_turns_nan_and_numpy_into_python():
    df = pd.DataFrame({"product_id": ["SP000001", "SP000002"], "sale_price": [100.0, float("nan")], "review_count": [3, 4]})
    recs = product_records(df)
    assert recs[1]["sale_price"] is None
    assert type(recs[0]["review_count"]) is int
    assert type(recs[0]["sale_price"]) is float


def test_split_ingredients_keeps_commas_inside_brackets():
    assert split_ingredients("3 loại Ceramides (1, 3, 6-II), Hyaluronic Acid,  Niacinamide") == [
        "3 loại Ceramides (1, 3, 6-II)", "Hyaluronic Acid", "Niacinamide"]
    assert split_ingredients(None) == []
    assert split_ingredients("Đang cập nhật") == []


def test_split_benefits_uses_semicolon():
    assert split_benefits("Dưỡng ẩm; Làm sáng da ;;") == ["Dưỡng ẩm", "Làm sáng da"]
    assert split_benefits("") == []


def test_price_bounds_are_the_33rd_and_66th_percentiles_of_the_catalog():
    from chatbot.knowledge.graph_build import price_bounds

    assert price_bounds([100, 200, 300, 400]) == (200.0, 300.0)                 # nội suy tuyến tính như pandas.quantile
    assert price_bounds([0, None, float("nan"), 100, 200, 300, 400]) == (200.0, 300.0)   # giá 0 / thiếu không tính
    assert price_bounds([]) is None and price_bounds([0, None]) is None
    prices = list(range(10_000, 1_010_000, 10_000))                            # 100 mức giá đều nhau
    low, high = price_bounds(prices)
    segments = [classify_price_segment(p, (low, high)) for p in prices]
    assert [segments.count(n) for n in ("Giá rẻ", "Tầm trung", "Giá cao")] == [33, 33, 34]   # mỗi phân khúc khoảng một phần ba


def test_price_segments_boundaries():
    bounds = (150_000.0, 500_000.0)
    assert classify_price_segment(149_999, bounds) == "Giá rẻ"
    assert classify_price_segment(150_000, bounds) == "Tầm trung"
    assert classify_price_segment(499_999, bounds) == "Tầm trung"
    assert classify_price_segment(500_000, bounds) == "Giá cao"
    assert classify_price_segment(None, bounds) is None
    assert classify_price_segment(float("nan"), bounds) is None
    assert classify_price_segment(0, bounds) is None
    assert classify_price_segment(120_000, None) is None                        # catalog không có giá: không có phân khúc


def test_bounds_round_trip_through_the_price_segment_nodes():
    from chatbot.knowledge.graph_build import bounds_from_segments, segment_rows

    rows = segment_rows((123_000.0, 456_000.0))
    assert [r["id"] for r in rows] == ["Giá rẻ", "Tầm trung", "Giá cao"]
    assert bounds_from_segments(rows) == (123_000.0, 456_000.0) and bounds_from_segments([]) is None


def test_to_date_variants():
    from datetime import date, datetime

    assert to_date(datetime(2026, 1, 2, 3, 4)) == date(2026, 1, 2)
    assert to_date(date(2026, 1, 2)) == date(2026, 1, 2)
    assert to_date(None) is None
    assert loader_to_date("2026-01-02") == date(2026, 1, 2)
    assert loader_to_date(None) is None


def test_loader_rows_convert_dates_and_nan():
    from datetime import date

    docs = [{"order_id": "DH1", "order_date": "2026-03-04", "total": float("nan"), "status": "Hoàn thành"}]
    (row,) = rows(docs, ["order_id", "order_date", "total", "status", "channel"])
    assert row == ("DH1", date(2026, 3, 4), None, "Hoàn thành", None)


def test_upsert_sql_shape():
    sql = upsert_sql("orders", ["order_id", "status", "total"], "order_id").as_string()
    assert sql == ('INSERT INTO "orders" ("order_id", "status", "total") VALUES (%s, %s, %s) '
                   'ON CONFLICT ("order_id") DO UPDATE SET "status" = EXCLUDED."status", "total" = EXCLUDED."total"')


def _product_row(**over):
    row = {"product_id": "SP000001", "product_name_vn": "Kem A", "product_name_en": None, "benefits": "Dưỡng ẩm; Làm sáng",
           "volume": "50ml", "brand": "CeraVe", "origin": "Mỹ", "skin_type": "Da khô", "original_price": 200000,
           "sale_price": 180000, "rating": 4.5, "main_ingredients": "Ceramide, Niacinamide", "usage_instructions": None,
           "category": "Kem dưỡng da mặt", "category_group": "Chăm Sóc Da Mặt"}
    return {**row, **over}


def test_product_document_nodes_and_relationships():
    doc = product_to_graph_document(_product_row(), (150_000.0, 500_000.0))
    rels = sorted(r.type for r in doc.relationships)
    assert rels == sorted(["HAS_BRAND", "HAS_ORIGIN", "ORIGINATES_FROM", "SUITABLE_FOR", "IN_PRICE_SEGMENT", "HAS_CATEGORY",
                           "IN_GROUP", "CONTAINS_INGREDIENT", "CONTAINS_INGREDIENT", "HAS_BENEFIT", "HAS_BENEFIT"])
    product = doc.nodes[0]
    assert (product.id, product.type) == ("Kem A", "Product")
    assert product.properties == {"product_id": "SP000001", "volume": "50ml", "original_price": 200000,
                                  "sale_price": 180000, "rating": 4.5}


def test_product_document_skips_missing_fields():
    doc = product_to_graph_document(_product_row(brand=None, origin="nan", skin_type=None, sale_price=None, category=None,
                                                 main_ingredients=None, benefits=None))
    assert [r.type for r in doc.relationships] == ["IN_GROUP"]


def test_customer_document_never_carries_contact_data():
    row = {"customer_id": "KH0001", "full_name": "Nguyễn  Thị An", "gender": "Nữ", "date_of_birth": "1995-03-02", "phone": "0901234567",
           "email": "an@example.com", "address": "1 Đường A, Quận 1", "city": "TP. Hồ Chí Minh", "joined_at": "2025-01-05",
           "membership_tier": "Vàng", "total_spent": 1500000, "order_count": 3, "last_order_date": "2026-06-01"}
    doc = customer_to_graph_document(row)
    customer = doc.nodes[0]
    assert (customer.id, customer.type) == ("KH0001", "Customer")
    assert set(customer.properties) == {"name", "gender", "joined_at", "total_spent", "order_count", "last_order_date"}
    assert customer.properties["name"] == "Nguyễn Thị An"
    for node in doc.nodes:                                         # không node nào của tài liệu mang dữ liệu liên hệ
        assert not {"email", "phone", "address", "date_of_birth"} & set(node.properties or {})
        assert not any(secret in str(node.properties) for secret in ("an@example.com", "0901234567", "Đường A", "1995"))
    assert sorted(r.type for r in doc.relationships) == ["HAS_TIER", "LIVES_IN"]
    # các cột đọc từ PostgreSQL cho đồ thị cũng không có dữ liệu liên hệ
    assert not {"email", "phone", "address", "date_of_birth"} & set(CUSTOMER_FIELDS)


def test_order_document_links_items_by_product_name():
    order = {"order_id": "DH000001", "customer_id": "KH0001", "order_date": "2026-01-01", "status": "Hoàn thành", "total": 10,
             "items": [{"product_id": "SP000001", "quantity": 2, "unit_price": 5, "line_total": 10}]}
    doc = order_to_graph_document(order, {"SP000001": "Kem A"})
    contains = [r for r in doc.relationships if r.type == "CONTAINS"]
    assert contains[0].target.id == "Kem A"
    assert contains[0].properties == {"quantity": 2, "unit_price": 5, "line_total": 10}
    assert any(r.type == "PLACED" and r.source.id == "KH0001" for r in doc.relationships)


def test_order_document_unknown_product_fails_loudly():
    import pytest

    order = {"order_id": "DH2", "customer_id": "KH1", "items": [{"product_id": "SP9", "quantity": 1, "unit_price": 1, "line_total": 1}]}
    with pytest.raises(KeyError):
        order_to_graph_document(order, {})


def test_product_document_splits_skin_types_and_keeps_store_fields():
    doc = product_to_graph_document(_product_row(skin_type="Da dầu/Hỗn hợp dầu, Da mụn, Da dầu/Hỗn hợp dầu",
                                                 stock_quantity=0, sold_count=1200, variant_names="01 Đỏ | 02 Hồng",
                                                 product_url="https://shop/x"))
    skins = sorted(r.target.id for r in doc.relationships if r.type == "SUITABLE_FOR")
    assert skins == ["Da dầu/Hỗn hợp dầu", "Da mụn"]
    props = doc.nodes[0].properties
    assert props["in_stock"] is False and props["sold_count"] == 1200
    assert props["variant_names"] == "01 Đỏ | 02 Hồng" and props["product_url"] == "https://shop/x"


def test_variant_labels_carry_price_and_stock_into_the_graph():
    from chatbot.knowledge.graph_build import variant_label

    assert variant_label({"variant_title": "88ml", "sale_price": 144000, "available": True}) == "88ml: 144.000đ, còn hàng"
    assert variant_label({"variant_title": "7ml", "sale_price": None, "available": False}) == "7ml: chưa có giá, tạm hết"
    doc = product_to_graph_document(_product_row(variants=["88ml: 144.000đ, còn hàng", "7ml: 29.000đ, tạm hết"]))
    assert doc.nodes[0].properties["variants"] == ["88ml: 144.000đ, còn hàng", "7ml: 29.000đ, tạm hết"]


def test_product_document_keeps_highlights_as_a_property_not_as_benefit_nodes():
    doc = product_to_graph_document(_product_row(benefits="Dưỡng ẩm", highlights="Kết cấu gel mỏng nhẹ; Không chứa cồn"))
    assert doc.nodes[0].properties["highlights"] == ["Kết cấu gel mỏng nhẹ", "Không chứa cồn"]
    assert [n.id for n in doc.nodes if n.type == "Benefit"] == ["Dưỡng ẩm"]
