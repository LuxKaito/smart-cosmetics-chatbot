"""Retriever B — entity resolution (chỉ nhãn sản phẩm).

Danh sách nhãn cho phép là tham số cứng (`PUBLIC_LABELS`): khách hàng không bao giờ grounding được sang
`Customer` / `City` / `MembershipTier`, dù LLM có truyền `entity_type="Customer"`.
"""
import re
import unicodedata
from difflib import get_close_matches

from chatbot.knowledge.client import get_graph
from chatbot.knowledge.indexing import ENTITY_FULLTEXT_INDEX

LUCENE_SPECIAL = re.compile(r'([+\-!(){}\[\]^"~*?:\\/]|&&|\|\|)')
PUBLIC_LABELS = ["Product", "Brand", "Origin", "SkinType", "Ingredient", "Benefit", "PriceSegment", "Category", "CategoryGroup"]   # = ENTITY_LABELS của indexing.py; không có Customer / City / MembershipTier

def _fuzzy_edits(word: str) -> int:
    return 0 if len(word) <= 2 else (1 if len(word) <= 5 else 2)

def _to_fuzzy_lucene(term: str) -> str:
    cleaned = LUCENE_SPECIAL.sub(r"\\\1", term)
    words = [w for w in cleaned.split() if w]
    return " ".join(f"{w}~{e}" if (e := _fuzzy_edits(w)) else w for w in words)

RESOLVE_QUERY = f"""
CALL db.index.fulltext.queryNodes('{ENTITY_FULLTEXT_INDEX}', $query, {{limit: $raw_limit}})
YIELD node, score
WITH node, score
WHERE any(l IN labels(node) WHERE l IN $labels)
RETURN labels(node)[0] AS label, node.id AS value, score
ORDER BY score DESC
LIMIT $limit
"""

def resolve_entities(term: str, labels: list[str] | None = None, limit: int = 5) -> list[dict]:
    """Ánh xạ cụm từ tự do -> node SẢN PHẨM có thật (fuzzy full-text). Nhãn ngoài PUBLIC_LABELS bị bỏ qua."""
    labels = [l for l in (labels or PUBLIC_LABELS) if l in PUBLIC_LABELS] or PUBLIC_LABELS
    query = _to_fuzzy_lucene(term)
    if not query:
        return []
    for raw_limit in (500, 3000):
        rows = get_graph().query(RESOLVE_QUERY, params={"query": query, "labels": labels, "limit": limit, "raw_limit": raw_limit})
        if rows:
            return rows
    return []


def _words(text: str) -> list[str]:
    """Các từ không dấu, chữ thường ("P:rem" -> ["p", "rem"])."""
    plain = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return re.findall(r"[a-z0-9]+", "".join(c for c in plain if unicodedata.category(c) != "Mn"))


def product_names_like(term: str, limit: int = 2) -> list[str]:
    """Tên sản phẩm có thật gần nhất với cách khách gõ (thiếu chữ, không dấu, sai chính tả), xếp theo điểm dò mờ.
    Chỉ nhận tên chứa ĐỦ mọi từ của `term` (từ dài được sai một hai chữ): "cerave foaming cleanser", "klair supple preperation
    toner" ra đúng sản phẩm, còn "kem dưỡng laneige water bank" (hãng không bán) thì không ra gì thay vì ra một kem dưỡng khác.
    Từ không có trong tên vẫn được nhận nếu nó thuộc tên LOẠI của sản phẩm ("sữa rửa mặt hada labo advanced nourish" — tên trong
    kho là "Kem Rửa Mặt ..."), miễn là có từ hai từ khớp ngay trong tên."""
    asked = [w for w in _words(term) if len(w) > 1]
    if not asked:
        return []
    rows = resolve_entities(term, labels=["Product"], limit=12)
    kind = {r["name"]: set(_words(r["category"] or "")) for r in get_graph().query(
        "MATCH (p:Product)-[:HAS_CATEGORY]->(c:Category) WHERE p.id IN $names RETURN p.id AS name, c.id AS category",
        params={"names": [r["value"] for r in rows]})} if rows else {}
    out = []
    for row in rows:
        have = _words(row["value"])
        joined = set(have) | {a + b for a, b in zip(have, have[1:], strict=False)}            # "p rem" cũng khớp "prem"
        missing = [w for w in asked if not (w in joined or (len(w) > 3 and get_close_matches(w, joined, n=1, cutoff=0.8)))]
        if len(asked) - len(missing) >= min(2, len(asked)) and all(w in kind.get(row["value"], ()) for w in missing):
            out.append(row["value"])
    return out[:limit]

