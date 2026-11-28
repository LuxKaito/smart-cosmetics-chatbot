"""Excel + JSON -> PostgreSQL. Idempotent: UPSERT theo khoá nghiệp vụ, chạy lại bao nhiêu lần cũng ra một trạng thái.

Khách hàng và đơn hàng KHÔNG sinh lại: đọc từ `customers.json` / `orders.json` (kết quả đã lưu của bộ sinh dữ liệu
tất định). Sản phẩm đọc và làm sạch từ file Excel gốc.
"""
from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import psycopg
from psycopg import sql

from chatbot.core.config import get_settings
from chatbot.seeding.products import product_records, read_products

SEED_DIR = Path(__file__).resolve().parents[3] / "data" / "seed"      # <repo>/data/seed
EXCEL_NAME, CUSTOMERS_NAME, ORDERS_NAME = "products.xlsx", "customers.json", "orders.json"
VARIANTS_NAME = "variants.json"          # tuỳ chọn: biến thể (màu / dung tích) của catalog Lâm Thảo

PRODUCT_COLS = ["product_id", "product_name_vn", "product_name_en", "brand", "origin", "category_group", "category",
                "category_level_1", "category_level_2", "category_level_3", "category_level_4", "skin_type",
                "main_ingredients", "benefits", "highlights", "volume", "original_price", "sale_price", "rating", "review_count",
                "qa_count", "usage_instructions", "description", "full_ingredients", "contains", "image_url",
                "stock_quantity", "is_active", "sold_count", "variant_names", "product_url", "image_urls"]
PRODUCT_DEFAULTS = {"stock_quantity": 0, "is_active": True, "sold_count": 0}     # cột NOT NULL khi file nguồn không có
CUSTOMER_COLS = ["customer_id", "full_name", "gender", "date_of_birth", "phone", "email", "address", "city",
                 "joined_at", "membership_tier", "total_spent", "order_count", "last_order_date"]
ORDER_COLS = ["order_id", "customer_id", "order_date", "status", "channel", "payment_method", "shipping_address",
              "item_count", "subtotal", "voucher_code", "discount", "shipping_fee", "total"]
DATE_COLS = {"date_of_birth", "joined_at", "last_order_date", "order_date"}
TABLES = ("products", "product_variants", "customers", "orders", "order_items")
VARIANT_COLS = ["variant_id", "product_id", "variant_title", "option1", "option2", "option3", "sale_price",
                "original_price", "available", "inventory_quantity", "barcode", "sku", "image_url",
                "image_is_fallback", "variant_url"]


def to_date(v):
    """Chuỗi ISO / datetime -> date (schema dùng DATE cho ngày nghiệp vụ)."""
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        return date.fromisoformat(v[:10])
    return None


def upsert_sql(table: str, cols: list[str], pk: str) -> sql.Composed:
    """INSERT ... ON CONFLICT (pk) DO UPDATE cho một bảng; tên bảng và tên cột ghép bằng `psycopg.sql`, giá trị là tham số."""
    updates = sql.SQL(", ").join(sql.SQL("{c} = EXCLUDED.{c}").format(c=sql.Identifier(c)) for c in cols if c != pk)
    return sql.SQL("INSERT INTO {table} ({cols}) VALUES ({values}) ON CONFLICT ({pk}) DO UPDATE SET {updates}").format(
        table=sql.Identifier(table), cols=sql.SQL(", ").join(map(sql.Identifier, cols)),
        values=sql.SQL(", ").join(sql.Placeholder() * len(cols)), pk=sql.Identifier(pk), updates=updates)


def rows(docs, cols):
    out = []
    for doc in docs:
        r = []
        for c in cols:
            v = doc.get(c)
            if c in DATE_COLS:
                v = to_date(v)
            elif isinstance(v, float) and v != v:   # NaN
                v = None
            r.append(v)
        out.append(tuple(r))
    return out


def seed(database_url: str | None = None, seed_dir: str | Path | None = None, echo=print) -> dict[str, int]:
    """Nạp sản phẩm, khách hàng, đơn hàng và dòng hàng; trả về số dòng của từng bảng sau khi nạp."""
    url = database_url or get_settings().postgres_uri
    folder = Path(seed_dir) if seed_dir else SEED_DIR

    products = [{**PRODUCT_DEFAULTS, **{k: v for k, v in p.items() if v is not None}}
                for p in product_records(read_products(folder / EXCEL_NAME))]
    for p in products:
        p["is_active"] = bool(p["is_active"])
    customers = json.loads((folder / CUSTOMERS_NAME).read_text(encoding="utf-8"))
    orders = json.loads((folder / ORDERS_NAME).read_text(encoding="utf-8"))
    echo(f"Seed: products={len(products)} customers={len(customers)} orders={len(orders)}")
    assert products and customers and orders, f"Thiếu dữ liệu mẫu trong {folder}"

    with psycopg.connect(url) as pg:
        with pg.cursor() as cur:
            # Catalog thay toàn bộ: dòng hàng là bảng DUY NHẤT tham chiếu products, nên xoá dòng hàng rồi xoá products
            # trong cùng transaction (tránh trùng UNIQUE(product_name_vn) giữa catalog cũ và mới, không để sót sản phẩm
            # cũ). Khách / đơn / lịch hẹn vẫn upsert như trước nên lịch hẹn của khách không mất.
            cur.execute("DELETE FROM order_items")
            cur.execute("DELETE FROM products")
            cur.executemany(upsert_sql("products", PRODUCT_COLS, "product_id"), rows(products, PRODUCT_COLS))
            echo(f"  products   : {len(products)} (thay toàn bộ catalog)")

            variants_file = folder / VARIANTS_NAME
            variants = json.loads(variants_file.read_text(encoding="utf-8")) if variants_file.exists() else []
            if variants:                                   # biến thể xoá theo sản phẩm (ON DELETE CASCADE) ở trên
                cur.executemany(upsert_sql("product_variants", VARIANT_COLS, "variant_id"), rows(variants, VARIANT_COLS))
            echo(f"  variants   : {len(variants)}")

            cur.executemany(upsert_sql("customers", CUSTOMER_COLS, "customer_id"), rows(customers, CUSTOMER_COLS))
            echo(f"  customers  : {len(customers)} upsert")

            cur.executemany(upsert_sql("orders", ORDER_COLS, "order_id"), rows(orders, ORDER_COLS))
            echo(f"  orders     : {len(orders)} upsert")

            items = [(o["order_id"], it["product_id"], it.get("product_name"), int(it["quantity"]),
                      int(it["unit_price"]), int(it["line_total"]))
                     for o in orders for it in o.get("items", [])]
            cur.executemany(
                "INSERT INTO order_items (order_id, product_id, product_name, quantity, unit_price, line_total) "
                "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (order_id, product_id) DO UPDATE SET "
                "quantity = order_items.quantity + EXCLUDED.quantity, line_total = order_items.line_total + EXCLUDED.line_total",
                items)
            echo(f"  order_items: {len(items)} dòng")
        pg.commit()

        counts: dict[str, int] = {}
        with pg.cursor() as cur:
            for t in TABLES:
                cur.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(t)))
                counts[t] = cur.fetchone()[0]
                echo(f"  PostgreSQL {t:<18} {counts[t]}")
    return counts
