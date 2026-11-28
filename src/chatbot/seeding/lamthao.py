"""Catalog Lâm Thảo (JSON crawl) -> bảng sản phẩm đúng cột của `data/seed/products.xlsx`.

Làm sạch: chuẩn hoá tên, bỏ dòng không tên / không giá / không xếp được ngành hàng / không phải mỹ phẩm, khử trùng theo
tên. Bổ sung CÓ CƠ SỞ (xem `enrich.py`): loại sản phẩm + ngành hàng (`category_map.py`), loại da nêu rõ trong tên,
xuất xứ theo thương hiệu, hoạt chất từ bảng INCI, nhãn công dụng, dung tích. Rating / số đánh giá / số hỏi đáp là
GIẢ LẬP (nguồn không có) từ lượng bán thật, seed cố định.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from random import Random

import pandas as pd

from chatbot.seeding.category_map import map_category
from chatbot.seeding.enrich import (
    benefit_bullets,
    benefit_tags,
    bullet_lines,
    canonical_ingredients,
    contains_flags,
    extract_actives,
    extract_volume,
    highlights,
    infer_skin_types,
    join_benefits,
    labelled_volume,
    split_skin_types,
    synth_reviews,
    water_resistant,
)
from chatbot.seeding.products import clean_text

SEED = 42
BEAUTY = "Sức Khỏe - Làm Đẹp"
MISSING = {"đang cập nhật", "nan", "none", ""}
SEED_COLUMNS = [
    "product_name_vn", "product_name_en", "description", "benefits", "highlights", "volume", "brand", "origin", "skin_type",
    "original_price", "sale_price", "rating", "review_count", "qa_count", "image_url",
    "category_level_1", "category_level_2", "category_level_3", "category_level_4",
    "main_ingredients", "full_ingredients", "contains", "usage_instructions", "category", "category_group",
    "stock_quantity", "is_active", "sold_count", "variant_names", "product_url",
    "image_urls", "source_product_id",      # bộ ảnh đầy đủ; mã sản phẩm của web (nối với sheet biến thể)
]
EXCEL_CELL_LIMIT = 32_000
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_PROMO_PREFIX = re.compile(r"^(?:\[[^\]]{2,120}\]\s*)+")      # "[KHÔNG ÁP DỤNG HTV] ", "[WEB: TẶNG ...] "


def _present(value) -> str | None:
    text = clean_text(value)
    return None if text is None or text.lower() in MISSING else text


def _raw(value) -> str | None:
    """Giữ xuống dòng (mô tả, cách dùng), chỉ bỏ ký tự điều khiển và khoảng trắng thừa ở hai đầu."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = _CONTROL.sub("", str(value)).strip()
    return text or None


def _int(value) -> int:
    try:
        return max(int(float(value)), 0)
    except (TypeError, ValueError):
        return 0


def _origin_by_brand(df: pd.DataFrame) -> dict[str, str]:
    """Xuất xứ điền theo thương hiệu cho sản phẩm nguồn không ghi — chỉ khi nguồn ghi CÙNG một xuất xứ cho từ hai sản phẩm của
    thương hiệu đó. Thương hiệu sản xuất ở nhiều nước, hoặc chỉ có một sản phẩm ghi xuất xứ, thì để trống (không đoán)."""
    known = df[["brand", "origin"]].dropna()
    known = known[~known["origin"].str.lower().isin(MISSING)]
    return {brand: g["origin"].iloc[0] for brand, g in known.groupby(known["brand"].str.lower())
            if len(g) >= 2 and g["origin"].nunique() == 1}


def _name_key(*parts) -> tuple[str, ...]:
    return tuple(" ".join(re.findall(r"[a-z0-9]+", str(p).lower())) for p in parts)


def _benefits_of_same_product(hasaki: pd.DataFrame) -> dict[tuple[str, ...], str]:
    """Công dụng trong catalog Hasaki theo (thương hiệu, tên tiếng Anh) — dùng cho sản phẩm Lâm Thảo KHÔNG ghi công dụng.
    Chỉ nhận khi tên tiếng Anh có từ 2 từ và mọi dòng Hasaki cùng khoá ghi CÙNG một công dụng (các màu của một thỏi son);
    khoá chung chung như "Eau De Parfum" gom nhiều sản phẩm khác nhau thì bị loại. Mỗi câu thành một gạch đầu dòng."""
    found: dict[tuple[str, ...], set[str]] = {}
    for brand, name_en, benefits in zip(hasaki["brand"], hasaki["product_name_en"], hasaki["benefits"], strict=True):
        key = _name_key(brand, name_en)
        if isinstance(benefits, str) and len(key[1].split()) >= 2:
            found.setdefault(key, set()).add(benefits.strip())
    return {key: "\n".join(f"- {line.strip()}" for line in texts.pop().split(";") if line.strip())
            for key, texts in found.items() if len(texts) == 1}


def clean_lamthao(raw: pd.DataFrame, hasaki: pd.DataFrame | None = None, seed: int = SEED) -> pd.DataFrame:
    """Bảng sản phẩm sạch, cột = `SEED_COLUMNS` (chưa có `product_id`; `read_products` cấp sau khi ghi Excel)."""
    df = raw.copy()
    # Bỏ ghi chú khuyến mãi nội bộ ở đầu tên ("[KHÔNG ÁP DỤNG HTV] ...", "[WEB: TẶNG ...] ...") — không phải tên sản phẩm
    df["product_name_vn"] = df["product_name_vn"].map(clean_text).map(
        lambda n: _PROMO_PREFIX.sub("", n).strip() or n if isinstance(n, str) else n)
    df["brand"] = df["brand"].map(clean_text)
    df = df[df["product_name_vn"].notna() & (df["category_level_1"] == BEAUTY)]
    df = df[pd.to_numeric(df["sale_price"], errors="coerce").fillna(0) >= 1000]
    mapped = [map_category(r.category_level_2, r.category_level_3, r.category_level_4, r.product_name_vn)
              for r in df.itertuples()]
    df = df.assign(category=[m[0] for m in mapped], category_group=[m[1] for m in mapped])
    df = df[df["category"].notna()].drop_duplicates(subset="product_name_vn", keep="first").reset_index(drop=True)

    origin_of = _origin_by_brand(df)
    benefits_elsewhere = _benefits_of_same_product(hasaki) if hasaki is not None else {}
    rng = Random(seed)
    out = []
    for r in df.to_dict("records"):
        name, group = r["product_name_vn"], r["category_group"]
        sale = float(r["sale_price"])
        original = float(r["original_price"]) if pd.notna(r.get("original_price")) else sale
        skins = split_skin_types(r.get("skin_type"))
        if group == "Chăm Sóc Da Mặt":                       # loại da NÊU RÕ trong tên ("Cho Da Dầu Mụn") luôn được bổ sung
            skins += [s for s in infer_skin_types(name) if s not in skins]
        ingredients = canonical_ingredients(r.get("main_ingredients"))
        ingredients += [a for a in extract_actives(r.get("full_ingredients")) if a not in ingredients]
        sold = _int(r.get("sold_count"))
        rating, reviews, qa = synth_reviews(sold, rng)
        variants = _present(r.get("variant_names")) if _int(r.get("variant_count")) > 1 else None
        # Công dụng: của chính Lâm Thảo; nguồn để trống thì lấy của ĐÚNG sản phẩm đó trong catalog Hasaki (nếu có)
        benefits = (r.get("benefits") if _present(r.get("benefits"))
                    else benefits_elsewhere.get(_name_key(r["brand"], r.get("product_name_en"))))
        tags = benefit_tags(bullet_lines(benefits) or f"{str(benefits or '')[:400]} {str(r.get('short_description') or '')[:300]}",
                            name=name, category=r["category"], group=group)
        if water_resistant(name, _raw(r.get("description")), r.get("benefits"), r.get("short_description"),
                           category=r["category"], group=group):
            tags.append("Chống nước")
        out.append({
            "product_name_vn": name,
            "product_name_en": _present(r.get("product_name_en")),
            "description": _raw(r.get("description")),
            "benefits": join_benefits(tags),
            "highlights": highlights(benefit_bullets(benefits), tags, r.get("variant_names")),
            "volume": (_present(r.get("volume")) or extract_volume(name) or labelled_volume(r.get("specs"))
                       or labelled_volume(r.get("description"))),
            "brand": r["brand"],
            "origin": _present(r.get("origin")) or origin_of.get((r["brand"] or "").lower()),
            "skin_type": ", ".join(skins) or None,
            "original_price": max(original, sale),
            "sale_price": sale,
            "rating": rating, "review_count": reviews, "qa_count": qa,
            "image_url": _present(r.get("image_url")),
            "category_level_1": r["category_level_1"], "category_level_2": r["category_level_2"],
            "category_level_3": r["category_level_3"], "category_level_4": r["category_level_4"],
            "main_ingredients": ", ".join(ingredients[:8]) or None,
            "full_ingredients": _raw(r.get("full_ingredients")),
            "contains": "; ".join(contains_flags(r.get("full_ingredients")) or []) or None,
            "usage_instructions": _raw(r.get("usage_instructions")),
            "category": r["category"], "category_group": group,
            "stock_quantity": _int(r.get("total_inventory")),
            "is_active": True,
            "sold_count": sold,
            "variant_names": variants,
            "product_url": _present(r.get("product_url")),
            "image_urls": " | ".join(dict.fromkeys(u.strip() for u in str(r.get("image_urls") or "").split("|") if u.strip()))
                          or _present(r.get("image_url")),
            "source_product_id": r.get("product_id"),
        })
    return pd.DataFrame(out, columns=SEED_COLUMNS)


def load_lamthao(path: str | Path) -> pd.DataFrame:
    return pd.DataFrame(json.loads(Path(path).read_text(encoding="utf-8")))


def excel_safe(df: pd.DataFrame) -> pd.DataFrame:
    """Ô Excel tối đa 32.767 ký tự; chuỗi bắt đầu bằng '=' bị openpyxl hiểu là công thức."""
    def fix(v):
        if isinstance(v, str):
            v = v[:EXCEL_CELL_LIMIT]
            return " " + v if v.startswith("=") else v
        return v
    return df.map(fix)
