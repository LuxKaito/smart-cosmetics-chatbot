"""Khối thông tin sản phẩm do mã điền: trong câu GỢI Ý sản phẩm, model chỉ viết dòng tên in đậm, mã chèn Giá / Đánh giá / Thành phần
chính / Công dụng lấy từ Neo4j ngay dưới dòng đó. Chỉ áp cho sản phẩm do tool gợi ý của lượt này trả về; lượt khách hỏi chi tiết một
sản phẩm (get_product_details: giá từng phân loại, tồn kho) giữ nguyên câu của model. Bản nháp của model nằm ở
`response_metadata["draft"]` để Evaluator chấm đúng phần model viết."""
from __future__ import annotations

import logging
import re
import unicodedata
from collections.abc import Callable

from langchain.agents.middleware import ModelRequest, ModelResponse, wrap_model_call

from chatbot.agent.middleware._shared import _turn_tool_messages
from chatbot.agent.tools._notes import benefit_highlights
from chatbot.chat.cards import candidate_names

log = logging.getLogger(__name__)

MAX_INGREDIENTS = 4
LIST_BENEFIT_LINES = 1                # nhiều sản phẩm: một ý công dụng mỗi sản phẩm; một sản phẩm: tất cả
_MIN_PARTIAL = 20
VARIANT_WIDTH = 40                    # tên các phân loại dài hơn thì chỉ ghi số phân loại
LIST_TOOLS = {"search_products_semantic", "filter_products", "find_similar_products", "recommend_for_me",
              "suggest_complementary_products", "build_my_routine"}
DETAIL_TOOLS = {"get_product_details"}
BOLD = re.compile(r"\*\*(.+?)\*\*")
NAME_LINE = re.compile(r"^\s*(?:[-*•]|\d+[.)])?\s*\*\*\s*(?:\d+[.)]\s*)?(.+?)\*\*\s*:?\s*$")
# dòng chi tiết model tự viết ngay dưới tên (có hoặc không gạch đầu dòng / in đậm); "Công dụng chính:" là ý so sánh, giữ lại
DETAIL_LINE = re.compile(r"^\s*(?:[-*•]\s*)?(?:\*\*)?\s*(?:Giá(?: bán)?|Đánh giá|Thành phần(?: chính)?|Công dụng)\s*(?:\*\*)?\s*:",
                         re.IGNORECASE)

BLOCK_QUERY = """
MATCH (p:Product) WHERE p.id IN $names
RETURN p.id AS name, p.sale_price AS sale_price, coalesce(p.min_price, p.sale_price) AS from_price, p.volume AS volume, p.variant_names AS variant_names, p.rating AS rating,
       [(p)-[:CONTAINS_INGREDIENT]->(i:Ingredient) | i.id] AS ingredients,
       [(p)-[:HAS_BENEFIT]->(b:Benefit) | b.id] AS benefits, coalesce(p.highlights, []) AS highlights
"""


def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).lower().split())


def _match(bold: str, candidates: list[str]) -> str | None:
    """Tên đầy đủ trong `candidates` ứng với đoạn in đậm: trùng khớp, hoặc đoạn đủ dài nằm trọn trong đúng một tên."""
    key = _norm(bold)
    exact = [c for c in candidates if _norm(c) == key]
    if exact:
        return exact[0]
    partial = [c for c in candidates if len(key) >= _MIN_PARTIAL and key in _norm(c)]
    return partial[0] if len(partial) == 1 else None


def _money(value) -> str:
    return f"{int(value):,}".replace(",", ".") + "đ"


def _lines(row: dict, wanted: str, single: bool) -> list[str]:
    out = []
    if row.get("sale_price") is not None:
        variants = row.get("variant_names") or ""
        if "|" in variants:
            options = [v.strip() for v in variants.split("|") if v.strip()]
            shown = " | ".join(options) if len(" | ".join(options)) <= VARIANT_WIDTH else f"{len(options)} phân loại"
            out.append(f"- Giá: từ {_money(row.get('from_price') or row['sale_price'])} ({shown})")
        else:
            out.append(f"- Giá: {_money(row['sale_price'])}" + (f" ({row['volume']})" if row.get("volume") else ""))
    if row.get("rating"):
        out.append(f"- Đánh giá: {float(row['rating']):g}/5")
    if row.get("ingredients"):
        out.append(f"- Thành phần chính: {', '.join(row['ingredients'][:MAX_INGREDIENTS])}")
    ideas = benefit_highlights(row.get("highlights") or [], row["name"], row.get("benefits") or [], wanted,
                               limit=None if single else LIST_BENEFIT_LINES)
    if ideas or row.get("benefits"):
        out.append(f"- Công dụng: {'; '.join(ideas) if ideas else ', '.join(row['benefits'])}")
    return out


def _squash(text: str) -> str:
    return "".join(_norm(text).split())


def exact_names(answer: str, candidates: list[str]) -> str:
    """Đoạn in đậm chỉ lệch tên sản phẩm của tool ở khoảng trắng / hoa thường ("3CEBlur" cho "3CE Blur") -> đúng tên dữ liệu."""
    by_key = {_squash(c): c for c in candidates}
    return BOLD.sub(lambda m: f"**{by_key.get(_squash(m.group(1)), m.group(1))}**", answer)


def render_blocks(answer: str, messages, fetch: Callable[[list[str]], list[dict]]) -> str:
    """Chuẩn hoá mỗi dòng tên in đậm (sản phẩm do tool gợi ý của lượt này trả về) thành `**<tên đầy đủ>**` và chèn khối dữ liệu
    dưới nó; các dòng Giá / Đánh giá / Thành phần / Công dụng model tự viết NGAY dưới tên (tới dòng trống đầu tiên) bị thay.
    Ở mọi lượt có tool, tên in đậm viết lệch khoảng trắng / hoa thường được sửa về đúng tên trong dữ liệu."""
    tools = _turn_tool_messages(messages)
    answer = exact_names(answer, candidate_names(m.text if hasattr(m, "text") else str(m.content) for m in tools))
    if any(getattr(m, "name", "") in DETAIL_TOOLS for m in tools):
        return answer
    listed = [m for m in tools if getattr(m, "name", "") in LIST_TOOLS]
    candidates = candidate_names(m.text if hasattr(m, "text") else str(m.content) for m in listed)
    if not candidates:
        return answer
    lines = answer.split("\n")
    names = {}
    for i, line in enumerate(lines):
        if (m := NAME_LINE.match(line)) and (name := _match(m.group(1), candidates)):
            names[i] = name
    if not names:
        return answer
    rows = {r["name"]: r for r in fetch(list(dict.fromkeys(names.values())))}
    wanted = next((m.text for m in reversed(messages) if m.type == "human"), "")
    single = len(names) == 1

    out: list[str] = []
    i = 0
    while i < len(lines):
        if i not in names:
            out.append(lines[i])
            i += 1
            continue
        if out and out[-1].strip():
            out.append("")
        out.append(f"**{names[i]}**")
        if names[i] in rows:
            out.extend(_lines(rows[names[i]], wanted, single))
        i += 1
        while i < len(lines) and lines[i].strip() and i not in names and DETAIL_LINE.match(lines[i]):
            i += 1
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out))


def _fetch_from_graph(names: list[str]) -> list[dict]:
    from chatbot.knowledge.client import get_graph
    return get_graph().query(BLOCK_QUERY, params={"names": names})


def make_product_blocks(fetch: Callable[[list[str]], list[dict]] = _fetch_from_graph):
    @wrap_model_call
    def product_blocks(request: ModelRequest, handler: Callable[[ModelRequest], ModelResponse]) -> ModelResponse:
        response = handler(request)
        last = response.result[-1] if response.result else None
        if last is None or last.type != "ai" or getattr(last, "tool_calls", None):
            return response
        try:
            text = render_blocks(last.text, request.messages, fetch)
        except Exception:
            log.exception("Không điền được khối sản phẩm — giữ nguyên câu trả lời")
            return response
        if text == last.text:
            return response
        metadata = {**(last.response_metadata or {}), "draft": last.text}
        return ModelResponse(result=[*response.result[:-1], last.model_copy(update={"content": text, "response_metadata": metadata})])
    return product_blocks
