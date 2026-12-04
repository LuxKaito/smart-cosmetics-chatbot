"""Dị ứng / kích ứng khách đã kể với trợ lý (trí nhớ dài hạn trong graph) -> thứ routine phân tích da phải tránh.

Ghi nhớ `UserFact {kind: 'allergy'}` còn hiệu lực có thể gắn (`ABOUT`) vào một THÀNH PHẦN (tránh mọi sản phẩm chứa nó), một SẢN
PHẨM (loại đúng sản phẩm đó), hoặc không gắn được vào đâu (chỉ có câu chữ) — loại cuối không lọc được nên phải báo cho khách.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from chatbot.seeding.enrich import avoidable_for_query

ALLERGY_TARGETS = """
MATCH (:Customer {id: $customer_id})-[:HAS_EPISODE]->(:Episode)-[:MENTIONS]->(f:UserFact {kind: 'allergy'})
WHERE f.valid_to IS NULL
RETURN f.text AS text, [(f)-[:ABOUT]->(i:Ingredient) | i.id] AS ingredients,
       [(f)-[:ABOUT]->(p:Product) | {product_id: p.product_id, name: p.id}] AS products
"""


@dataclass(frozen=True)
class Allergies:
    ingredients: list[str] = field(default_factory=list)       # tên thành phần trong graph
    product_ids: list[str] = field(default_factory=list)
    product_names: list[str] = field(default_factory=list)
    unfiltered: list[str] = field(default_factory=list)        # câu ghi nhớ không gắn được vào thành phần / sản phẩm nào
    flags: list[str] = field(default_factory=list)             # nhóm thành phần (Cồn, Hương liệu...) nêu trong các câu `unfiltered`

    def __bool__(self) -> bool:
        return bool(self.ingredients or self.product_ids or self.unfiltered or self.flags)


def load(graph, customer_id: str | None) -> Allergies:
    """Khách vãng lai (`customer_id=None`) không có ghi nhớ."""
    if not customer_id:
        return Allergies()
    ingredients, product_ids, product_names, unfiltered, flags = [], [], [], [], []
    for row in graph.query(ALLERGY_TARGETS, params={"customer_id": customer_id}):
        if not row["ingredients"] and not row["products"]:
            unfiltered.append(row["text"])
        if (tag := avoidable_for_query(row["text"])) and tag not in flags:          # "dị ứng cồn": lọc được theo cột `contains`
            flags.append(tag)
        for i in row["ingredients"]:
            tag = avoidable_for_query(i)            # nút "Không chứa cồn" mà ghi nhớ cũ nối nhầm: lọc theo nhóm, không theo nút
            if tag and tag not in flags:
                flags.append(tag)
            elif not tag and i not in ingredients:
                ingredients.append(i)
        for p in row["products"]:
            if p["product_id"] and p["product_id"] not in product_ids:
                product_ids.append(p["product_id"])
                product_names.append(p["name"])
    return Allergies(ingredients, product_ids, product_names, unfiltered, flags)


def notes(found: Allergies) -> list[str]:
    """Các dòng lưu ý nói rõ đã tránh gì và CHƯA tránh được gì."""
    out = []
    if found.ingredients:
        out.append(f"Đã bỏ qua mọi sản phẩm có {', '.join(found.ingredients)} vì bạn từng báo dị ứng. Routine chỉ gồm sản phẩm đã "
                   "biết bảng thành phần; bạn vẫn nên đọc lại bảng thành phần trên bao bì trước khi dùng.")
    if found.product_names:
        out.append(f"Đã bỏ qua {', '.join(found.product_names)} vì bạn từng báo không hợp sản phẩm này.")
    if found.unfiltered:
        quoted = "; ".join(f"“{t}”" for t in found.unfiltered[:3])
        out.append(f"Chưa lọc được theo ghi nhớ: {quoted}. Bạn kiểm tra bảng thành phần trước khi dùng nhé.")
    return out
