"""Chuẩn hoá chuỗi để so khớp câu trả lời: bỏ dấu, chữ thường, bỏ dấu nghìn trong số ("289.000" -> "289000")."""
import re
import unicodedata


def strip_accents(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def norm(s) -> str:
    s = re.sub(r"(?<=\d)[.,](?=\d)", "", str(s))
    s = re.sub(r"\b([A-Za-z])\.(?=[A-Za-z]\b)", r"\1", s)      # "B.O.M" = "BOM"
    s = re.sub(r"['’`]", "", s)                 # "Tia'm" = "Tiam" (catalog viết không dấu nháy)
    s = re.sub(r"[^a-z0-9]+", " ", strip_accents(s).lower())
    return re.sub(r"\s+", " ", s).strip()
