"""Gửi cho model bản lịch sử gọn: kết quả tool của các LƯỢT TRƯỚC được thay bằng một dòng ngắn.

Kết quả tool dài vài nghìn ký tự mỗi lần; câu trả lời cũ của trợ lý (tên, giá sản phẩm đã giới thiệu) vẫn được giữ nên model
vẫn hiểu "cái đầu tiên", "sản phẩm khác", cần chi tiết thì gọi lại tool. `ContextEditingMiddleware` chỉ sửa bản sao tin nhắn gửi
cho model; state của hội thoại không đổi (thẻ sản phẩm, `exclude_shown`, Evaluator vẫn đọc đủ kết quả tool).
"""
from __future__ import annotations

from dataclasses import dataclass

from langchain.agents.middleware import ContextEditingMiddleware
from langchain_core.messages import AnyMessage, ToolMessage

PLACEHOLDER = "[đã lược kết quả tool của lượt trước — cần chi tiết thì gọi lại tool]"


@dataclass(slots=True)
class ClearPreviousTurns:
    """Thay nội dung ToolMessage nằm TRƯỚC tin nhắn khách cuối cùng; giữ nguyên kết quả tool của lượt hiện tại."""

    placeholder: str = PLACEHOLDER

    def apply(self, messages: list[AnyMessage], *, count_tokens) -> None:
        last_human = max((i for i, m in enumerate(messages) if m.type == "human"), default=-1)
        for i in range(last_human):
            m = messages[i]
            if isinstance(m, ToolMessage) and m.content != self.placeholder:
                messages[i] = m.model_copy(update={"content": self.placeholder, "artifact": None})


def make_context_trim() -> ContextEditingMiddleware:
    return ContextEditingMiddleware(edits=[ClearPreviousTurns()])
