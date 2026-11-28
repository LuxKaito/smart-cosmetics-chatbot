"""Biến thể của catalog Lâm Thảo (màu / dung tích / quy cách): giá, tồn kho, mã vạch và ẢNH RIÊNG của từng biến thể.

Nguồn chính là sheet `variants` của `data/LamThao_Data.xlsx` (crawl bằng JSON API công khai của Haravan — `LamThao_crawl.py`),
ảnh biến thể lấy theo `image_id` của biến thể. Một số ít biến thể không gắn `image_id` -> `fetch_missing_images` hỏi
`/products/{handle}.js` (trường `featured_image` của biến thể) và LƯU CACHE vào `data/lamthao_variant_images.json`, nên
`prepare-data` chạy lại không cần mạng. Biến thể vẫn không có ảnh thì dùng ảnh chính của sản phẩm (`image_is_fallback`).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd
import requests

BASE_URL = "https://lamthaocosmetics.vn"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; LuxBerry-catalog-sync/1.0)"}
REQUEST_DELAY = 0.5                    # giây nghỉ giữa hai request (lịch sự với web của cửa hàng)
VARIANT_COLUMNS = ["variant_id", "source_product_id", "variant_title", "option1", "option2", "option3", "sale_price",
                   "original_price", "available", "inventory_quantity", "barcode", "sku", "image_url", "image_is_fallback",
                   "variant_url"]


def load_variants(xlsx: Path) -> pd.DataFrame:
    v = pd.read_excel(xlsx, sheet_name="variants")
    return v.rename(columns={"product_id": "source_product_id", "product_url": "variant_url"})


def _src(img) -> str | None:
    if isinstance(img, dict):
        img = img.get("src")
    if not img:
        return None
    return "https:" + img if str(img).startswith("//") else str(img)


def fetch_missing_images(handles: list[str], cache_path: Path, echo=print) -> dict[str, str]:
    """{variant_id: ảnh} cho các biến thể chưa có ảnh, hỏi `/products/{handle}.js` (cache theo handle)."""
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    todo = [h for h in handles if h not in cache]
    for i, handle in enumerate(todo, 1):
        try:
            r = requests.get(f"{BASE_URL}/products/{handle}.js", headers=HEADERS, timeout=20)
            data = r.json() if r.ok else {}
        except (requests.RequestException, ValueError):
            data = {}
        cache[handle] = {str(v["id"]): _src(v.get("featured_image")) for v in data.get("variants", []) if _src(v.get("featured_image"))}
        if i % 10 == 0 or i == len(todo):
            echo(f"   ảnh biến thể: {i}/{len(todo)} sản phẩm")
        time.sleep(REQUEST_DELAY)
    cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return {vid: src for per in cache.values() for vid, src in per.items()}


def needs_image(variants: pd.DataFrame, products: pd.DataFrame) -> list[str]:
    """Handle web của các sản phẩm nhiều biến thể có biến thể chưa có ảnh riêng (trống hoặc trùng ảnh chính)."""
    main = products.dropna(subset=["source_product_id"]).set_index("source_product_id")
    multi = variants[variants["source_product_id"].map(variants["source_product_id"].value_counts()) > 1]
    lacking = multi[multi.apply(lambda r: r["source_product_id"] in main.index and (
        not isinstance(r["image_url"], str) or r["image_url"] == main.at[r["source_product_id"], "image_url"]), axis=1)]
    urls = main.loc[main.index.isin(lacking["source_product_id"]), "product_url"].dropna()
    return sorted({u.rstrip("/").rsplit("/products/", 1)[-1].split("?")[0] for u in urls})


def build_variants(variants: pd.DataFrame, products: pd.DataFrame, extra_images: dict[str, str]) -> list[dict]:
    """Biến thể của các sản phẩm còn lại sau làm sạch, gắn `product_id` (SP…) mới; ảnh thiếu -> ảnh chính (đánh dấu)."""
    by_source = products.dropna(subset=["source_product_id"]).set_index("source_product_id")
    count = variants["source_product_id"].value_counts()
    out = []
    for r in variants.to_dict("records"):
        src = r["source_product_id"]
        if src not in by_source.index:
            continue
        p = by_source.loc[src]
        image = r.get("image_url") if isinstance(r.get("image_url"), str) else None
        # Crawler gốc điền ẢNH CHÍNH khi biến thể không gắn image_id -> với sản phẩm nhiều biến thể, ảnh trùng ảnh chính
        # nghĩa là chưa có ảnh riêng; ảnh `featured_image` lấy thêm từ web (nếu có) luôn được ưu tiên.
        if count.get(src, 0) > 1 and image == p.get("image_url"):
            image = None
        image = extra_images.get(str(r["variant_id"])) or image
        fallback = image is None
        rec = {k: r.get(k) for k in VARIANT_COLUMNS if k in r}
        rec.update(product_id=p["product_id"], image_url=image or p.get("image_url"), image_is_fallback=fallback,
                   variant_title=str(r.get("variant_title") or "").strip() or "Mặc định")
        for k, val in list(rec.items()):
            if isinstance(val, float) and pd.isna(val):
                rec[k] = None
        rec["variant_id"] = int(rec["variant_id"])
        rec["available"] = bool(rec.get("available"))
        rec["inventory_quantity"] = max(int(rec.get("inventory_quantity") or 0), 0)
        for k in ("barcode", "sku"):
            if rec.get(k) is not None:
                rec[k] = str(rec[k]).removesuffix(".0")
        out.append(rec)
    return out
