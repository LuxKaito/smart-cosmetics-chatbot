"""Làm sạch bảng sản phẩm từ file Excel gốc (giữ toàn bộ cột) và cấp `product_id`.

Tên sản phẩm được chuẩn hoá NFC, gộp khoảng trắng rồi khử trùng: tên là khoá tự nhiên (`Product.id` trong Neo4j) nên phải duy
nhất từ nguồn. `product_id` dạng `SP000001` cấp theo thứ tự xuất hiện; đơn hàng tham chiếu sản phẩm qua mã này.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import pandas as pd


def clean_text(value):
    if value is None or (isinstance(value, float) and pd.isna(value)) or pd.isna(value):
        return None
    text = re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(value))).strip()
    return text or None


def clean_products(raw: pd.DataFrame) -> pd.DataFrame:
    """Chuẩn hoá tên, bỏ dòng thiếu tên, khử trùng theo tên (giữ dòng đầu), chèn `product_id` ở cột đầu."""
    raw = raw.drop(columns=["product_id"], errors="ignore")     # nguồn có mã riêng (vd. id của web) -> cấp lại mã SP
    raw["product_name_vn"] = raw["product_name_vn"].map(clean_text)
    raw = raw.dropna(subset=["product_name_vn"])
    products_df = raw.drop_duplicates(subset="product_name_vn", keep="first").reset_index(drop=True)
    products_df.insert(0, "product_id", [f"SP{i + 1:06d}" for i in range(len(products_df))])
    return products_df


def read_products(excel_path: str | Path) -> pd.DataFrame:
    return clean_products(pd.read_excel(excel_path))


def python_value(value):
    """Giá trị ô pandas -> kiểu Python thuần: NaN thành None, số numpy thành int / float."""
    if isinstance(value, float) and pd.isna(value):
        return None
    if hasattr(value, "item") and not isinstance(value, (list, dict, str)):   # numpy scalar -> python
        return value.item()
    return value


def product_records(products_df: pd.DataFrame) -> list[dict]:
    return [{k: python_value(v) for k, v in row.items()} for row in products_df.to_dict("records")]
