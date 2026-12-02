"""Chuẩn hoá chữ của dữ liệu sản phẩm (dùng chung cho bước làm sạch catalog Lâm Thảo ở `lamthao.py`).

Tên sản phẩm được chuẩn hoá NFC và gộp khoảng trắng: tên là khoá tự nhiên (`Product.id` trong Neo4j) nên phải duy nhất.
"""
from __future__ import annotations

import re
import unicodedata

import pandas as pd


def clean_text(value):
    if value is None or (isinstance(value, float) and pd.isna(value)) or pd.isna(value):
        return None
    text = re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(value))).strip()
    return text or None
