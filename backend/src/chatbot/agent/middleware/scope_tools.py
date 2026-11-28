"""Chỉ lộ nhóm tool "việc của tôi" (đơn hàng, đặt lịch) khi hội thoại cần.

Để schema của các tool này không bị gửi kèm ở MỌI request (tốn token cho cả những câu chỉ hỏi sản phẩm), middleware
`scope_tools` chỉ lộ một nhóm khi hội thoại gần đây có ý định tương ứng (khớp regex tất định) và khi đó mới ghép
thêm đoạn quy tắc của nhóm vào system prompt.
"""
from __future__ import annotations

import re
from collections.abc import Callable

from langchain.agents.middleware import ModelRequest, ModelResponse, wrap_model_call
from langchain.messages import SystemMessage

from chatbot.agent.middleware._shared import _norm
from chatbot.agent.prompts import ORDER_RULES, booking_rules
from chatbot.agent.tools.booking import BOOKING_TOOLS
from chatbot.agent.tools.orders import ORDER_TOOLS

BOOKING_INTENT = re.compile(r"dat lich|lich hen|dat hen|hen lich|hen gio|doi lich|huy lich|doi hen|huy hen|doi gio hen|soi da|"
                            r"tu van (truc tiep|tai (cua hang|shop|quay))|(den|ghe|qua|toi) (cua hang|shop|quay)|gap chuyen vien|\blb-?\d{6,}|"
                            r"(lich|buoi|hen) (tu van|soi da)|gio (con )?trong|khung gio|con (gio|lich|cho) trong")
ORDER_INTENT = re.compile(r"don hang|ma don|don (cua )?(toi|minh|em)|\bdh\d{3,}|giao (hang|toi dau|den dau|chua)|van chuyen|"
                          r"trang thai don|kiem tra don|da dat (hang|mua)|tong tien don|(huy|hoan) don|"
                          # "đơn" đi kèm một trạng thái trong cùng câu ("có đơn nào bị huỷ không"); loại trừ "đơn giản"
                          r"\bdon(?! gian)\b.{0,40}(trang thai|gan nhat|dang giao|huy|da giao|hoan thanh)")
GROUPS = {"booking": ({t.name for t in BOOKING_TOOLS}, BOOKING_INTENT), "orders": ({t.name for t in ORDER_TOOLS}, ORDER_INTENT)}
WINDOW = 10      # số message gần nhất được xét: đủ cho một luồng đặt lịch 3-4 lượt, hết thì nhóm tool tự tắt


def active_groups(messages: list, enabled: set[str]) -> set[str]:
    recent = messages[-WINDOW:]
    out = set()
    for group in enabled:
        names, intent = GROUPS[group]
        for m in recent:
            if m.type == "human" and intent.search(_norm(m.text if hasattr(m, "text") else str(m.content))):
                out.add(group)
            elif m.type == "tool" and getattr(m, "name", "") in names:
                out.add(group)
    return out


def make_scope_tools(enabled: set[str]):
    """Middleware lọc tool theo ý định. Đặt SAU personalize_prompt (để thấy system prompt đã cá nhân hoá) và TRƯỚC
    các middleware gọi model khác."""
    gated = set().union(*(GROUPS[g][0] for g in GROUPS))

    @wrap_model_call
    def scope_tools(request: ModelRequest, handler: Callable[[ModelRequest], ModelResponse]) -> ModelResponse:
        active = active_groups(request.messages, enabled)
        allowed = set().union(*(GROUPS[g][0] for g in active)) if active else set()
        tools = [t for t in request.tools if getattr(t, "name", None) not in gated or t.name in allowed]
        extra = (ORDER_RULES if "orders" in active else "") + (booking_rules() if "booking" in active else "")
        if extra:
            base = request.system_message.text if request.system_message is not None else ""
            return handler(request.override(tools=tools, system_message=SystemMessage(base + "\n" + extra)))
        return handler(request.override(tools=tools))

    return scope_tools
