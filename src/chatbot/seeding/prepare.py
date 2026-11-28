"""`chatbot prepare-data`: catalog Lâm Thảo + khung đơn hàng cũ -> `data/seed/{products.xlsx, orders.json, customers.json}`.

Nguồn cố định nên chạy lại bao nhiêu lần cũng ra cùng kết quả:
- catalog mới: `data/LamThao_Data.json`;
- đơn hàng / khách / catalog cũ (để biết mỗi dòng hàng cũ thuộc loại gì): `data/seed_hasaki/` — sao lưu MỘT lần từ
  `data/seed/` ở lần chạy đầu, không bao giờ đọc lại `data/seed/` làm nguồn.
"""
from __future__ import annotations

import json
import shutil
from collections import Counter
from datetime import date
from pathlib import Path

import pandas as pd

from chatbot.seeding.lamthao import clean_lamthao, excel_safe, load_lamthao
from chatbot.seeding.lamthao_variants import build_variants, fetch_missing_images, load_variants, needs_image
from chatbot.seeding.products import read_products
from chatbot.seeding.remap_orders import remap

DATA_DIR = Path(__file__).resolve().parents[3] / "data"                # <repo>/data
LAST_ORDER_DAY = date(2026, 11, 10)          # đơn mới nhất sau khi dời ngày (đơn "Đang giao" phải gần hiện tại)
FILES = ("products.xlsx", "orders.json", "customers.json")    # bản Hasaki không có variants.json


def _backup(seed_dir: Path, backup_dir: Path, echo) -> None:
    if backup_dir.exists():
        return
    backup_dir.mkdir(parents=True)
    for name in FILES:
        shutil.copy2(seed_dir / name, backup_dir / name)
    echo(f"Đã sao lưu dữ liệu gốc sang {backup_dir}")


def prepare(source: Path | None = None, data_dir: Path | None = None, echo=print, fetch_images: bool = False) -> dict:
    """`fetch_images`: hỏi web Lâm Thảo ảnh của các biến thể còn thiếu ảnh (kết quả cache trong data/, lần sau không cần)."""
    data_dir = data_dir or DATA_DIR
    seed_dir, old_dir = data_dir / "seed", data_dir / "seed_hasaki"
    source = source or data_dir / "LamThao_Data.json"
    _backup(seed_dir, old_dir, echo)

    old_products = read_products(old_dir / "products.xlsx")
    raw = load_lamthao(source)
    products = clean_lamthao(raw, old_products)
    echo(f"Catalog: {len(raw)} dòng nguồn -> {len(products)} sản phẩm sau làm sạch")

    excel = seed_dir / "products.xlsx"
    excel_safe(products).to_excel(excel, index=False)
    new_products = read_products(excel)                       # cấp SP000001… trên đúng file đã ghi (round-trip)
    assert len(new_products) == len(products), "Excel đọc lại lệch số dòng"

    orders = json.loads((old_dir / "orders.json").read_text(encoding="utf-8"))
    customers = json.loads((old_dir / "customers.json").read_text(encoding="utf-8"))
    shift = (LAST_ORDER_DAY - max(date.fromisoformat(o["order_date"][:10]) for o in orders)).days
    stats: dict = {}
    new_orders, new_customers = remap(orders, customers, old_products, new_products, shift_days=shift, stats=stats)

    by_id = new_products.set_index("product_id")["product_name_vn"]
    for o in new_orders:                                       # mọi dòng hàng trỏ đúng id + tên trong Excel
        for it in o["items"]:
            assert by_id.get(it["product_id"]) == it["product_name"], f"{o['order_id']}: {it['product_id']} lệch tên"
    (seed_dir / "orders.json").write_text(json.dumps(new_orders, ensure_ascii=False, indent=1), encoding="utf-8")
    (seed_dir / "customers.json").write_text(json.dumps(new_customers, ensure_ascii=False, indent=1), encoding="utf-8")

    # Biến thể (màu / dung tích): giá, tồn kho, ảnh riêng — từ sheet `variants` của bản crawl
    variants_raw = load_variants(data_dir / "LamThao_Data.xlsx")
    cache = data_dir / "lamthao_variant_images.json"
    handles = needs_image(variants_raw, new_products)
    extra = (fetch_missing_images(handles, cache, echo) if fetch_images
             else {vid: src for per in (json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}).values()
                   for vid, src in per.items()})
    variants = build_variants(variants_raw, new_products, extra)
    (seed_dir / "variants.json").write_text(json.dumps(variants, ensure_ascii=False, indent=1), encoding="utf-8")
    echo(f"Biến thể cần ảnh riêng: {len(handles)} sản phẩm")
    echo(f"Biến thể: {len(variants)} ({sum(1 for v in variants if not v['image_is_fallback'])} có ảnh riêng, "
         f"{sum(1 for v in variants if v['image_is_fallback'])} dùng ảnh chính) cho "
         f"{len({v['product_id'] for v in variants})} sản phẩm")

    report = _report(new_products, new_orders, new_customers, stats, shift)
    for line in report["lines"]:
        echo(line)
    return report


def _report(products: pd.DataFrame, orders: list[dict], customers: list[dict], stats: dict, shift: int) -> dict:
    buyers = Counter()
    for o in orders:
        if o["status"] == "Hoàn thành":
            for it in o["items"]:
                buyers[(it["product_id"], o["customer_id"])] = 1
    per_product = Counter(pid for pid, _ in buyers)
    fan_in = Counter(stats["fan_in"].values())
    tiers = Counter(c["membership_tier"] for c in customers)
    missing = {c: round(products[c].isna().mean() * 100, 1)
               for c in ("benefits", "volume", "origin", "skin_type", "main_ingredients", "rating")}
    lines = [
        f"Ngành hàng: {products['category_group'].value_counts().to_dict()}",
        f"Số loại sản phẩm: {products['category'].nunique()} · hết hàng: {(products['stock_quantity'] == 0).sum()}",
        f"Tỉ lệ còn thiếu (%): {missing}",
        f"Đơn hàng: {len(orders)} · dời ngày +{shift} · đơn mới nhất {max(o['order_date'] for o in orders)}",
        f"Sản phẩm được mua: {len(stats['fan_in'])} · fan-in (số sp cũ -> 1 sp mới): {dict(sorted(fan_in.items()))}",
        f"Top người mua / sản phẩm: {per_product.most_common(5)}",
        f"Hạng thành viên: {dict(tiers)}",
    ]
    return {"products": len(products), "orders": len(orders), "customers": len(customers), "lines": lines}
