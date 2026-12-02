"""Evaluator: gọi model chấm qua hàm `invoke(schema, messages)` do tầng ghép agent cung cấp."""
from __future__ import annotations

import atexit
import time
from collections.abc import Callable
from functools import lru_cache

from pydantic import BaseModel

from chatbot.core.config import get_settings
from chatbot.evaluator.prompts import CRITIQUE_PROMPT, GRADE_PROMPT
from chatbot.evaluator.schemas import AnswerCritique, RetrievalGrade
from chatbot.llm.key_pool import is_overload_error

stats = {"grade": 0, "grade_skipped": 0, "rewrite": 0, "critique": 0, "regenerate": 0, "error": 0}   # đếm cho bảng ablation


@lru_cache
def report_stats_at_exit() -> None:
    """CHATBOT_STATS=1: in bộ đếm khi tiến trình (bộ đánh giá) kết thúc. Gọi nhiều lần vẫn chỉ đăng ký một lần."""
    if get_settings().chatbot_stats:
        atexit.register(lambda: print(f"[evaluator] {stats}"))


class EvaluatorPaused(RuntimeError):
    """Model chấm vừa quá tải: bỏ qua lượt chấm này (middleware fail-open) thay vì bắt khách chờ thêm một lần quá hạn."""


class Evaluator:
    """`invoke(schema, messages)` do tầng ghép agent cung cấp (đã gồm xoay key + structured output).

    Cầu dao: Google quá tải (503 / 504 / quá hạn) thì key nào cũng hỏng như nhau và mỗi lần chấm tốn trọn `evaluator_timeout`
    giây của khách. Sau một lỗi như vậy Evaluator NGHỈ `evaluator_pause` giây — các lượt trong lúc đó trả lời ngay, không chấm."""

    def __init__(self, invoke: Callable[[type[BaseModel], list], BaseModel], model_name: str, pause: float | None = None):
        self._invoke, self.model_name = invoke, model_name
        self._pause = get_settings().evaluator_pause if pause is None else pause
        self._paused_until = 0.0

    def _call(self, schema: type[BaseModel], messages: list, author: str | None = None) -> BaseModel:
        if time.monotonic() < self._paused_until:
            raise EvaluatorPaused(f"{self.model_name} đang nghỉ sau lỗi quá tải")
        try:
            return self._invoke(schema, messages, avoid=author) if author else self._invoke(schema, messages)
        except Exception as exc:
            if self._pause > 0 and is_overload_error(exc):
                self._paused_until = time.monotonic() + self._pause
            raise

    def grade(self, question: str, items: list[str]) -> RetrievalGrade:
        listing = "\n\n".join(f"[{i}] {item[:700]}" for i, item in enumerate(items, 1))
        return self._call(RetrievalGrade, [("system", GRADE_PROMPT),
                                           ("human", f"KHÁCH HỎI: {question}\n\n<results>\n{listing}\n</results>")])

    def critique(self, question: str, tool_data: str, answer: str, author: str | None = None) -> AnswerCritique:
        """`tool_data` đã được `fit_tool_data` cắt vừa TOOL_DATA_BUDGET. `author`: model đã viết câu trả lời (không dùng để chấm)."""
        return self._call(AnswerCritique, [("system", CRITIQUE_PROMPT),
                                           ("human", f"KHÁCH HỎI: {question}\n\n<tool_data>\n{tool_data}\n</tool_data>\n\n<answer>\n{answer}\n</answer>")],
                          author)


TOOL_DATA_BUDGET = 12000          # ký tự dữ liệu đưa cho bước chấm câu trả lời


def fit_tool_data(blocks: list[str], budget: int = TOOL_DATA_BUDGET) -> str:
    """Ghép dữ liệu cho bước chấm, ưu tiên khối MỚI NHẤT: câu trả lời dựa trên kết quả tool cuối cùng, nên khi quá dài thì khối
    cũ bị cắt bớt trước."""
    kept: list[str] = []
    left = budget
    for block in reversed(blocks):
        if left <= 0:
            break
        kept.append(block[:left])
        left -= len(kept[-1]) + 2
    return "\n\n".join(reversed(kept))
