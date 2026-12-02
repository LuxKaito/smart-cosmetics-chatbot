"""Công dụng của sản phẩm trong kết quả tool: các ý của `highlights` nói đúng công dụng (khớp nhãn `benefits`), xếp theo nhu cầu
của khách. Chỉ chọn câu có sẵn trong dữ liệu, không viết thêm."""
from __future__ import annotations

import re
import unicodedata

from chatbot.seeding.enrich import BENEFIT_RULES

MAX_BENEFIT_LINES = 2
BENEFIT_WIDTH = 160
_MIN_LENGTH = 15
_RULES = {tag: re.compile(pattern, re.IGNORECASE) for tag, pattern, _ in BENEFIT_RULES}

EXTRAS = """
MATCH (p:Product) WHERE p.id IN $names
RETURN p.id AS product, coalesce(p.highlights, []) AS highlights, p.min_price AS min_price,
       [(p)-[:HAS_BENEFIT]->(b:Benefit) | b.id] AS benefits
"""


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFD", (text or "").lower().replace("đ", "d"))
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"\w+", _plain(text)) if len(w) > 2}


def _shorten(text: str, width: int) -> str:
    if len(text) <= width:
        return text
    cut = text[:width]
    return cut[:cut.rfind(" ")].rstrip(",;:") + "…"


def benefit_highlights(highlights: list[str], name: str, benefits: list[str], wanted: str,
                       limit: int | None = MAX_BENEFIT_LINES) -> list[str]:
    """Các ý trong `highlights` khớp mẫu của ít nhất một nhãn trong `benefits`, xếp theo số chữ chung với nhu cầu `wanted` (hoà thì
    giữ thứ tự nguồn), tối đa `limit` ý (None = tất cả). Ý mở đầu bằng tên sản phẩm thì bỏ phần tên."""
    rules = [_RULES[b] for b in benefits if b in _RULES]
    if not rules:
        return []
    ideas = []
    for raw in highlights:
        for idea in raw.split(";"):
            idea = idea.strip()
            if idea.lower().startswith(name.lower()):
                idea = idea[len(name):].lstrip(" ,:-–")
            if len(idea) >= _MIN_LENGTH and any(rule.search(idea) for rule in rules):
                ideas.append(idea)
    need = _words(wanted)
    ranked = sorted(enumerate(dict.fromkeys(ideas)), key=lambda pair: (-len(_words(pair[1]) & need), pair[0]))
    picked = sorted(ranked if limit is None else ranked[:limit])
    return [_shorten(idea, BENEFIT_WIDTH) for _, idea in picked]


def fetch_extras(graph, names: list[str]) -> dict[str, dict]:
    return {r["product"]: r for r in graph.query(EXTRAS, params={"names": names})} if names else {}


def use_from_price(rows: list[dict], extras: dict[str, dict]) -> None:
    """Sản phẩm nhiều phân loại: `sale_price` thành giá thấp nhất của các phân loại đang bán (`min_price`) và đánh dấu
    `from_price` — giá ở cấp sản phẩm là của phân loại làm nguồn giá (sửa tại chỗ)."""
    for row in rows:
        if "sale_price" in row and (price := (extras.get(row.get("product")) or {}).get("min_price")):
            row["sale_price"], row["from_price"] = price, True


def add_details(graph, rows: list[dict], wanted: str) -> None:
    """Thay `highlights` của từng hàng sản phẩm bằng `benefit_highlights`, giá nhiều phân loại thành giá "từ" (sửa tại chỗ)."""
    extras = fetch_extras(graph, [r["product"] for r in rows if r.get("product")])
    use_from_price(rows, extras)
    for row in rows:
        row.pop("highlights", None)
        extra = extras.get(row.get("product"))
        if extra and (picked := benefit_highlights(extra["highlights"], row["product"], extra["benefits"], wanted)):
            row["benefit_highlights"] = picked
