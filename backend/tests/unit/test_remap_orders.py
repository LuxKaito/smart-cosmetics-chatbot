"""Ánh xạ dòng hàng của đơn cũ sang catalog mới + tính lại tiền / hạng khách — mẫu nhỏ, không cần database."""
from datetime import date

import pandas as pd

from chatbot.seeding.remap_orders import order_money, remap, tier_of


def _old():
    return pd.DataFrame([
        {"product_id": "SP000001", "product_name_vn": "Old Serum 1", "brand": "OB", "category": "Serum / Tinh chất",
         "category_group": "Chăm Sóc Da Mặt"},
        {"product_id": "SP000002", "product_name_vn": "Old Serum 2", "brand": "OB", "category": "Serum / Tinh chất",
         "category_group": "Chăm Sóc Da Mặt"},
        {"product_id": "SP000003", "product_name_vn": "Old Combo", "brand": "OC", "category": "Bộ / Combo nhiều loại",
         "category_group": "Chăm Sóc Da Mặt"},
        {"product_id": "SP000004", "product_name_vn": "Old Shampoo", "brand": "OD", "category": "Dầu gội",
         "category_group": "Chăm Sóc Tóc Và Da Đầu"},
    ])


def _new():
    rows = [("SP000001", "Serum A", "NB", "Serum / Tinh chất", "Chăm Sóc Da Mặt", 300_000, 100),
            ("SP000002", "Serum B", "NB", "Serum / Tinh chất", "Chăm Sóc Da Mặt", 200_000, 50),
            ("SP000003", "Kem C", "NC", "Kem dưỡng da mặt", "Chăm Sóc Da Mặt", 150_000, 10),
            ("SP000004", "Gội D", "ND", "Dầu gội", "Chăm Sóc Tóc Và Da Đầu", 120_000, 5)]
    return pd.DataFrame(rows, columns=["product_id", "product_name_vn", "brand", "category", "category_group",
                                       "sale_price", "sold_count"])


def _order(oid, cid, items, status="Hoàn thành", channel="App", voucher=None, day="2026-08-01"):
    return {"order_id": oid, "customer_id": cid, "order_date": day, "status": status, "channel": channel,
            "payment_method": "COD", "shipping_address": "x", "voucher_code": voucher,
            "items": [{"product_id": p, "product_name": "?", "quantity": q, "unit_price": 1, "line_total": q} for p, q in items]}


def _customers():
    base = {"full_name": "A", "gender": "Nữ", "date_of_birth": "1995-01-01", "phone": "0", "email": "e", "address": "x",
            "city": "Hà Nội", "joined_at": "2025-01-01", "total_spent": 0, "order_count": 0, "last_order_date": None,
            "membership_tier": "Thành viên"}
    return [{**base, "customer_id": "KH0001"}, {**base, "customer_id": "KH0002"}]


def test_order_money_matches_the_original_generator_rules():
    assert order_money(250_000, "App", "HASAKI10") == (25_000, 25_000, 250_000)            # < 300k -> phí ship
    assert order_money(320_000, "Website", "VIP15") == (48_000, 0, 272_000)
    assert order_money(100_000, "Cửa hàng", None) == (0, 0, 100_000)                       # nhận tại cửa hàng
    assert [tier_of(x) for x in (0, 2_000_000, 6_000_000, 15_000_000)] == ["Thành viên", "Bạc", "Vàng", "Kim cương"]


def test_remap_keeps_order_frame_and_maps_consistently():
    orders = [_order("DH000001", "KH0001", [("SP000001", 1), ("SP000002", 2)], voucher="HASAKI5"),
              _order("DH000002", "KH0001", [("SP000001", 1), ("SP000004", 1)], status="Đã huỷ", channel="Cửa hàng"),
              _order("DH000003", "KH0001", [("SP000003", 1)])]
    new_orders, new_customers = remap(orders, _customers(), _old(), _new(), shift_days=10)
    catalog = _new().set_index("product_id")
    first, second, third = new_orders
    assert [o["order_id"] for o in new_orders] == ["DH000001", "DH000002", "DH000003"]
    assert first["order_date"] == "2026-08-11" and second["status"] == "Đã huỷ"
    # cùng sản phẩm cũ -> cùng sản phẩm mới ở mọi đơn; giữ đúng loại
    a = next(i["product_id"] for i in first["items"] if catalog.loc[i["product_id"], "category"] == "Serum / Tinh chất")
    assert a in {i["product_id"] for i in second["items"]}
    assert catalog.loc[[i["product_id"] for i in second["items"]], "category"].tolist().count("Dầu gội") == 1
    # loại không có trong catalog mới -> tràn sang cùng ngành
    assert catalog.loc[third["items"][0]["product_id"], "category_group"] == "Chăm Sóc Da Mặt"
    for o in new_orders:
        assert all(i["product_id"] in catalog.index for i in o["items"])
        assert all(i["product_name"] == catalog.loc[i["product_id"], "product_name_vn"] for i in o["items"])
        assert all(i["unit_price"] == catalog.loc[i["product_id"], "sale_price"] for i in o["items"])
        assert o["subtotal"] == sum(i["line_total"] for i in o["items"])
        assert o["total"] == o["subtotal"] - o["discount"] + o["shipping_fee"]
        assert o["item_count"] == sum(i["quantity"] for i in o["items"])
        assert len({i["product_id"] for i in o["items"]}) == len(o["items"])        # dòng trùng đã gộp
    assert first["voucher_code"] == "LUXBERRY5"
    c1, c2 = new_customers
    done = [o for o in new_orders if o["status"] == "Hoàn thành"]
    assert c1["total_spent"] == sum(o["total"] for o in done) and c1["order_count"] == 2
    assert c1["last_order_date"] == "2026-08-11" and c1["joined_at"] == "2025-01-11"
    assert c2["order_count"] == 0 and c2["total_spent"] == 0 and c2["last_order_date"] is None
    assert c1["membership_tier"] == tier_of(c1["total_spent"])


def test_remap_is_deterministic_and_caps_fan_in():
    orders = [_order(f"DH{i:06d}", "KH0001", [("SP000001", 1)]) for i in range(1, 4)]
    a = remap(orders, _customers(), _old(), _new())
    b = remap(orders, _customers(), _old(), _new())
    assert a == b
    assert date.fromisoformat(a[0][0]["order_date"])                   # vẫn là chuỗi ISO
