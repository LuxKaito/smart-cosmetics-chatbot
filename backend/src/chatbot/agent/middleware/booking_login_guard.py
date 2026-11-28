"""Khách vãng lai hỏi về lịch tư vấn: phần đặt lịch luôn do câu soạn sẵn "mời đăng nhập" trả lời, không để model tự nói."""
from __future__ import annotations

import re
from typing import Any

from langchain.agents.middleware import AgentMiddleware, AgentState, hook_config
from langchain.messages import AIMessage
from langgraph.runtime import Runtime

from chatbot.agent.middleware._shared import GUEST_BOOKING, _norm, emit
from chatbot.agent.middleware.personalize_prompt import mentions_category

GUEST_BOOKING_REPLY = ("Để đặt lịch tư vấn trực tiếp tại cửa hàng, bạn vui lòng **đăng nhập tài khoản** trước nhé — "
                       "lịch hẹn và thư xác nhận sẽ gắn với tài khoản của bạn. Đăng nhập xong bạn chỉ cần nhắn "
                       "\"đặt lịch soi da\" là mình tìm giờ trống ngay. Trong lúc đó, mình vẫn tư vấn sản phẩm cho bạn được!")
# Đổi / huỷ / xem lịch đã đặt: lịch gắn với tài khoản đã đặt -> mời đăng nhập ĐÚNG tài khoản đó
# ("xem lịch trống", "kiểm tra lịch soi da", "lịch hẹn em muốn đặt" là ĐẶT lịch mới)
MANAGE_BOOKING = re.compile(r"\b(doi|huy|lui)\s+(lai\s+)?(lich|hen|buoi)|\b(xem|kiem tra)\s+(lai\s+)?lich hen\b|lich hen cua (minh|toi|em)")
GUEST_MANAGE_REPLY = ("Để xem, đổi hoặc huỷ lịch hẹn, bạn vui lòng **đăng nhập đúng tài khoản đã đặt lịch** nhé — lịch hẹn gắn với "
                      "tài khoản đó. Đăng nhập xong bạn nhắn lại (ví dụ \"huỷ lịch hẹn của mình\") là mình kiểm tra ngay. Trong lúc "
                      "đó, mình vẫn tư vấn sản phẩm cho bạn được!")


def _guest_booking_question(state: AgentState, runtime: Runtime) -> str | None:
    """Câu (đã chuẩn hoá) của khách VÃNG LAI nếu nó hỏi về lịch tư vấn; không thì None."""
    if getattr(runtime.context, "customer_id", None):
        return None
    human = next((m for m in reversed(state.get("messages") or []) if m.type == "human"), None)
    text = _norm(human.text if hasattr(human, "text") else str(human.content)) if human is not None else ""
    return text if GUEST_BOOKING.search(text) else None


def _reply(text: str) -> str:
    return GUEST_MANAGE_REPLY if MANAGE_BOOKING.search(text) else GUEST_BOOKING_REPLY


class BookingLoginGuard(AgentMiddleware):
    """Câu ngắn chỉ hỏi lịch -> trả lời soạn sẵn ngay, 0 request LLM (cùng kiểu tầng 2).
    Câu còn hỏi cả sản phẩm ("gợi ý kem chống nắng, với lại shop có đặt lịch soi da không?") -> trợ lý trả lời phần sản phẩm, rồi
    câu soạn sẵn được nối vào cuối: model nhỏ tự trả lời phần lịch thì lúc xin ngày giờ, lúc bảo chưa có dịch vụ."""

    name = "booking_login_guard"

    @hook_config(can_jump_to=["end"])
    def before_agent(self, state: AgentState, runtime: Runtime) -> dict[str, Any] | None:
        msgs = state.get("messages") or []
        text = _guest_booking_question(state, runtime) if msgs and msgs[-1].type == "human" else None
        if text and len(text.split()) <= 16 and not mentions_category(text):
            emit({"type": "guard", "tier": 2, "group": "booking_login"})
            return {"messages": [AIMessage(_reply(text))], "jump_to": "end"}
        return None

    def after_agent(self, state: AgentState, runtime: Runtime) -> dict[str, Any] | None:
        text = _guest_booking_question(state, runtime)
        last = (state.get("messages") or [None])[-1]
        if not text or last is None or last.type != "ai" or getattr(last, "tool_calls", None) or _reply(text) in last.text:
            return None
        return {"messages": [AIMessage(content=f"{last.text.rstrip()}\n\n{_reply(text)}", id=last.id)]}   # cùng id: thay câu cũ


booking_login_guard = BookingLoginGuard()
