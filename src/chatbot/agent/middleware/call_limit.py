"""Giới hạn số lần gọi model trong một câu hỏi, báo cho khách bằng tiếng Việt.

`ModelCallLimitMiddleware(exit_behavior="end")` của LangChain kết thúc lượt bằng một AIMessage tiếng Anh ("Model call limits
exceeded: ...") — câu đó sẽ hiện nguyên cho khách. Lớp con này giữ nguyên cách đếm và cách dừng, chỉ thay nội dung tin nhắn.
"""
from __future__ import annotations

from typing import Any

from langchain.agents.middleware import ModelCallLimitMiddleware
from langchain.agents.middleware.types import hook_config
from langchain_core.messages import AIMessage

LIMIT_REPLY = ("Xin lỗi, câu hỏi này cần tra cứu nhiều bước hơn mức mình được phép trong một lượt. Bạn hỏi ngắn gọn hơn "
               "hoặc tách thành từng ý giúp mình nhé.")


def _vietnamese(update: dict[str, Any] | None) -> dict[str, Any] | None:
    if update and update.get("messages"):
        return {**update, "messages": [AIMessage(content=LIMIT_REPLY)]}
    return update


class CallLimit(ModelCallLimitMiddleware):
    @hook_config(can_jump_to=["end"])
    def before_model(self, state, runtime) -> dict[str, Any] | None:
        return _vietnamese(super().before_model(state, runtime))

    @hook_config(can_jump_to=["end"])
    async def abefore_model(self, state, runtime) -> dict[str, Any] | None:
        return _vietnamese(await super().abefore_model(state, runtime))
