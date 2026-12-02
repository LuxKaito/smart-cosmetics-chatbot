"""Các hàm làm sạch của seeding và graph_build trên mẫu nhỏ — không cần database."""
import unicodedata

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
from chatbot.seeding.products import clean_text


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


def _write_dataset(root, files: dict[str, bytes], version: str = "v2026.01.01"):
    """Bộ dữ liệu giả trên máy: {đường dẫn: nội dung} + manifest, trong root/<phiên bản>/."""
    import hashlib
    import json

    folder = root / version
    for path, body in files.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_bytes(body)
    manifest = {"version": version, "files": [{"path": p, "sha256": hashlib.sha256(b).hexdigest()} for p, b in files.items()]}
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return folder


def test_full_dataset_uses_the_latest_version_and_checks_sha256(tmp_path, monkeypatch):
    import gzip

    import pytest

    from chatbot.seeding.dataset import ensure_dataset, read_table

    monkeypatch.setenv("SEED_DATA_DIR", str(tmp_path))
    with pytest.raises(RuntimeError, match="chưa có bộ dữ liệu đầy đủ"):  # không tự chuyển sang bộ thử
        ensure_dataset(sample=False)
    body = gzip.compress(b'{"order_id": "DH000001", "items": [{"product_id": "SP000001"}]}\n')
    old = _write_dataset(tmp_path, {"chatbot/orders.ndjson.gz": body}, "v2026.01.02")
    newest = _write_dataset(tmp_path, {"chatbot/orders.ndjson.gz": body}, "v2026.01.10")
    assert ensure_dataset(sample=False) == newest                               # 10 > 02: so theo số, không theo chữ
    assert ensure_dataset(sample=False, version="v2026.01.02") == old
    assert read_table(newest, "chatbot/orders")[0]["order_id"] == "DH000001"

    (newest / "chatbot" / "orders.ndjson.gz").write_bytes(b"hong")              # tệp hỏng -> báo lỗi, không nạp
    with pytest.raises(RuntimeError, match="thiếu hoặc hỏng 1 tệp"):
        ensure_dataset(sample=False)


def test_sample_dataset_in_git_is_complete_and_consistent():
    from chatbot.seeding.dataset import SAMPLE_DIR, describe, ensure_dataset, read_table

    folder = ensure_dataset(sample=True)
    assert folder == SAMPLE_DIR and describe(folder).startswith("Bộ dữ liệu thử")
    products = read_table(folder, "chatbot/products")
    orders = read_table(folder, "chatbot/orders")
    customers = read_table(folder, "chatbot/customers")
    assert len(products) == 30 and len(orders) == 24 and len(customers) == 12
    known = {p["product_id"] for p in products}
    assert all(item["product_id"] in known for order in orders for item in order["items"])
    assert {o["customer_id"] for o in orders} <= {c["customer_id"] for c in customers}


def test_seed_command_requires_exactly_one_of_sample_or_full():
    import pytest
    import typer

    from chatbot.cli import _dataset_choice

    assert _dataset_choice(True, False, None) is True
    assert _dataset_choice(False, True, None) is False
    assert _dataset_choice(False, False, "v2026.12.02.1") is False               # --version = bộ đầy đủ
    for wrong in ((False, False, None), (True, True, None), (True, False, "v2026.12.02.1")):
        with pytest.raises(typer.BadParameter):
            _dataset_choice(*wrong)


def test_dataset_rejects_paths_outside_the_folder_and_bad_versions():
    import pytest

    from chatbot.seeding.dataset import resolve_dataset, safe_relative

    assert safe_relative("chatbot/products.ndjson.gz") == "chatbot/products.ndjson.gz"
    for bad in ("../x", "/etc/passwd", "a/../../b", "a" + chr(92) + "b", ""):
        with pytest.raises(ValueError):
            safe_relative(bad)
    with pytest.raises(ValueError):
        resolve_dataset(sample=False, version="latest")
    with pytest.raises(ValueError):
        resolve_dataset(sample=True, version="v2026.12.02")


def test_order_item_rows_flatten_items_of_each_order():
    from chatbot.seeding.postgres_loader import order_item_rows

    orders = [{"order_id": "DH000001", "items": [{"product_id": "SP000001", "product_name": "Kem A", "quantity": 2,
                                                  "unit_price": 100, "line_total": 200}]},
              {"order_id": "DH000002", "items": []}]
    assert order_item_rows(orders) == [("DH000001", "SP000001", "Kem A", 2, 100, 200)]
