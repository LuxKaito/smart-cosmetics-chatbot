"""Hai middleware của Evaluator agent.

  (a) grade_retrieval: quanh tool truy hồi — relevant -> chỉ giữ mục khớp; unclear -> giữ nguyên; irrelevant -> chạy lại tool
      MỘT lần với truy vấn viết lại.
  (b) critique_answer: quanh câu trả lời cuối có nêu sản phẩm / giá — có claim không được output tool chống đỡ -> sinh lại MỘT
      lần kèm feedback; vẫn vậy -> giữ bản ít claim vô căn cứ hơn.

Evaluator hỏng (timeout, hết quota, parse lỗi) thì fail-open: trả nguyên kết quả, không chặn câu trả lời. Ràng buộc nghiệp vụ
(ngân sách, giá khớp output tool…) do `grounding_guard` lo.
"""
from __future__ import annotations

import logging
import re
from collections.abc import Callable

from langchain.agents.middleware import ModelRequest, ModelResponse, wrap_model_call, wrap_tool_call
from langchain.messages import SystemMessage, ToolMessage

from chatbot.agent.middleware._shared import _turn_tool_messages, emit, stage
from chatbot.evaluator.service import Evaluator, fit_tool_data, stats
from chatbot.memory.queries import open_facts

log = logging.getLogger(__name__)


# Chỉ chấm retriever "mờ" (hybrid vector + BM25). filter_products / find_similar_products / tool cá nhân hoá chạy template
# Cypher tất định theo đúng tiêu chí nên chấm lại bằng LLM là thừa — và mỗi lần chấm là một request tính tiền.
RETRIEVAL_TOOLS = {"search_products_semantic"}
PRODUCT_TOOLS = {"recommend_for_me", "filter_products", "suggest_complementary_products", "build_my_routine",
                 "search_products_semantic", "find_similar_products", "get_product_details", "get_my_purchases",
                 "get_my_skin_profile"}       # routine đã lưu lúc soi da: tên + giá sản phẩm có căn cứ
PRICE = re.compile(r"\d{1,3}(?:[.,]\d{3})+\s*(?:đ|₫|vnđ|vnd)", re.IGNORECASE)
REWRITE_MARK = "(evaluator: truy vấn đã được viết lại"
SEP = "\n\n---\n\n"


def _text(msg) -> str:
    return (msg.text if hasattr(msg, "text") else str(getattr(msg, "content", msg))) or ""


def _last_human(messages) -> str:
    return next((_text(m) for m in reversed(messages) if m.type == "human"), "")


def _turn_tools(messages) -> list:
    """ToolMessage của lượt hiện tại, theo thứ tự thời gian."""
    return _turn_tool_messages(messages)[::-1]


def split_results(output: str) -> tuple[str, list[str]]:
    """Tách output của search_products_semantic thành (dòng '(truy vấn: …)', các khối sản phẩm ngăn bằng '---')."""
    head, _, body = output.partition("\n\n") if output.startswith("(truy vấn:") else ("", "", output)
    return head, ([b for b in body.split(SEP) if b.strip()] if "[score=" in body else [])


def make_grade_retrieval(ev: Evaluator, min_results: int = 2):
    @wrap_tool_call
    def grade_retrieval(request, handler):
        result = handler(request)
        name = request.tool_call["name"]
        if name not in RETRIEVAL_TOOLS or not isinstance(result, ToolMessage):
            return result
        messages = (request.state or {}).get("messages") or []
        question, output = _last_human(messages), str(result.content)
        head, items = split_results(output)
        if len(items) < min_results or not question:          # 0-1 kết quả: không có gì để lọc; để guard tất định xử lý
            stats["grade_skipped"] += 1
            return result
        try:
            stats["grade"] += 1
            with stage("grade"):
                g = ev.grade(question, items)
        except Exception as exc:                              # FAIL-OPEN
            stats["error"] += 1
            log.warning(f"⚖️  evaluator lỗi khi chấm truy hồi ({type(exc).__name__}) — dùng nguyên kết quả")
            return result
        emit({"type": "evaluator", "kind": "grade", "verdict": g.verdict})
        log.info(f"⚖️  grade {name}: {g.verdict}" + (f" · giữ {g.keep}" if g.keep else ""))
        if g.verdict == "relevant":
            keep = [i for i in g.keep if 1 <= i <= len(items)]
            if keep and len(keep) < len(items):               # không bao giờ trả rỗng khi tool có kết quả
                return result.model_copy(update={"content": (head + "\n\n" if head else "") + SEP.join(items[i - 1] for i in keep)})
            return result
        already = any(REWRITE_MARK in str(m.content) for m in _turn_tools(messages))
        if g.verdict == "irrelevant" and g.rewrite_query.strip() and not already:
            stats["rewrite"] += 1
            retry = handler(request.override(tool_call={**request.tool_call, "args": {**request.tool_call["args"], "query": g.rewrite_query.strip()}}))
            if isinstance(retry, ToolMessage):
                return retry.model_copy(update={"content": f"{REWRITE_MARK}: \"{g.rewrite_query.strip()}\" vì lần tìm đầu không đúng loại sản phẩm)\n\n{retry.content}"})
        return result                                         # unclear / đã viết lại một lần -> giữ nguyên

    return grade_retrieval


def _author(message) -> str | None:
    """Model đã viết câu trả lời (tên trong phản hồi của nhà cung cấp)."""
    return (getattr(message, "response_metadata", None) or {}).get("model_name")


def _draft(message) -> str:
    """Phần model tự viết: bỏ các khối dữ liệu do mã điền từ Neo4j (product_blocks) — những dòng đó không cần chấm."""
    return (getattr(message, "response_metadata", None) or {}).get("draft") or _text(message)


def needs_critique(answer: str, messages) -> bool:
    """Chỉ chấm câu trả lời CUỐI có nêu giá hoặc tên sản phẩm in đậm, và lượt này có tool sản phẩm trả dữ liệu."""
    if not any(getattr(m, "name", "") in PRODUCT_TOOLS for m in _turn_tools(messages)):
        return False
    return bool(PRICE.search(answer)) or len(re.findall(r"\*\*[^*\n]{12,}\*\*", answer)) >= 1


def make_critique_answer(ev: Evaluator):
    """Đặt TRƯỚC `grounding_guard` trong danh sách (= bọc NGOÀI): evaluator chỉ thấy câu trả lời đã qua guard tất định,
    và bản sinh lại cũng đi qua guard đó."""

    @wrap_model_call
    def critique_answer(request: ModelRequest, handler: Callable[[ModelRequest], ModelResponse]) -> ModelResponse:
        response = handler(request)
        last = response.result[-1] if response.result else None
        if last is None or getattr(last, "tool_calls", None):
            return response
        answer = _draft(last)
        if not needs_critique(answer, request.messages):
            return response
        question = _last_human(request.messages)
        blocks = [f"[{m.name}]\n{m.content}" for m in _turn_tools(request.messages)]
        ctx = request.runtime.context if request.runtime else None
        if facts := open_facts(getattr(ctx, "customer_id", None)):      # ghi nhớ trong lời dặn cũng là căn cứ của câu trả lời
            blocks.append("[ghi nhớ về khách]\n" + "\n".join(facts))
        tool_data = fit_tool_data(blocks)
        try:
            stats["critique"] += 1
            with stage("critique"):
                c = ev.critique(question, tool_data, answer, _author(last))
        except Exception as exc:                              # FAIL-OPEN
            stats["error"] += 1
            log.warning(f"⚖️  evaluator lỗi khi chấm câu trả lời ({type(exc).__name__}) — trả lời bình thường")
            return response
        # "no" mà không chỉ ra claim nào thì câu trả lời được giữ nguyên: báo "unclear" thay vì "chưa đạt" trong Luồng xử lý
        verdict = "unclear" if c.faithful == "no" and not c.unsupported_claims else c.faithful
        emit({"type": "evaluator", "kind": "critique", "verdict": verdict})
        log.info(f"⚖️  critique: faithful={c.faithful}" + (f" · {len(c.unsupported_claims)} claim vô căn cứ" if c.unsupported_claims else ""))
        if c.faithful != "no" or not c.unsupported_claims:     # "no" mà không chỉ ra claim nào: không có gì để sửa
            return response
        stats["regenerate"] += 1
        nudge = ("Bản nháp vừa rồi có thông tin KHÔNG có trong dữ liệu tool: " + "; ".join(c.unsupported_claims[:5])
                 + f". {c.feedback} Viết lại câu trả lời, chỉ dùng dữ liệu tool đã trả về trong lượt này; thiếu thì nói là chưa có thông tin.")
        with stage("regenerate"):
            second = handler(request.override(messages=[*request.messages, SystemMessage(nudge)]))
        last2 = second.result[-1] if second.result else None
        if last2 is None or getattr(last2, "tool_calls", None):
            return second                                     # model chọn gọi thêm tool để có căn cứ -> để vòng lặp chạy tiếp
        try:
            with stage("critique"):
                c2 = ev.critique(question, tool_data, _draft(last2), _author(last2))
            better = c2.faithful != "no" or len(c2.unsupported_claims) <= len(c.unsupported_claims)
            if c2.faithful == "no":
                log.info("⚖️  vẫn chưa trung thực sau 1 lần sinh lại — giữ bản ít claim vô căn cứ hơn (needs_review)")
            return second if better else response
        except Exception:
            stats["error"] += 1
            return second

    return critique_answer
