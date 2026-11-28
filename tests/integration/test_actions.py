"""Luồng đặt lịch phía agent, chạy THẬT qua MCP server (Google Calendar tắt) nhưng thay LLM bằng model kịch bản -> 0 request Gemini.
MCP server là tiến trình con nên đọc cài đặt cửa hàng từ BFF thật (SHOP_API_URL).
Kiểm: lọc tool theo ý định, khách vãng lai, thẻ xác nhận (approve / reject), customer_id lấy từ context.
Chạy:  uv run pytest tests/integration/test_actions.py -q
"""
import json
import os
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import psycopg
import pytest
from langchain.agents import create_agent
from langchain.tools import tool
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver

os.environ["BOOKING_NOTIFY_MODE"] = "dry_run"          # không gọi Google Calendar; MCP server con thừa hưởng biến này

from chatbot.agent.context import CustomerContext
from chatbot.agent.middleware.booking_login_guard import booking_login_guard
from chatbot.agent.middleware.confirmation import decision_from_reply, make_confirmation_middleware
from chatbot.agent.middleware.scope_tools import make_scope_tools
from chatbot.agent.tools.booking import BOOKING_TOOLS
from chatbot.agent.tools.orders import ORDER_TOOLS
from chatbot.chat.service import ChatService
from chatbot.core.config import get_settings

ADMIN_URI = get_settings().postgres_uri
CFG = get_settings().booking
CUSTOMER = "KH0007"
DAY = (datetime.now(CFG.tz) + timedelta(days=4)).date().isoformat()


class ScriptedModel(BaseChatModel):
    """Model giả: mỗi lượt gọi `script(messages)` để lấy AIMessage; ghi lại tool và system prompt nó được thấy."""
    script: Callable[[list], AIMessage]
    seen: list = []

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs: Any):
        return self.bind(_tool_names=[getattr(t, "name", None) or t.get("name") or t.get("function", {}).get("name") for t in tools])

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        self.seen.append({"tools": kwargs.get("_tool_names", []), "system": messages[0].content if messages[0].type == "system" else ""})
        return ChatResult(generations=[ChatGeneration(message=self.script(messages))])


@tool
def search_products_semantic(query: str) -> str:
    """Tìm sản phẩm theo mô tả."""
    return "[score=0.9]\nSản phẩm: Kem A | Giá bán: 100000"


def _call(name, args, i=0):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call-{name}-{i}", "type": "tool_call"}])


def _wipe():
    with psycopg.connect(ADMIN_URI) as conn:                # dòng outbox của các lịch này xoá theo (ON DELETE CASCADE)
        conn.execute("DELETE FROM appointments WHERE customer_id = %s", (CUSTOMER,))


def _appointments():
    with psycopg.connect(ADMIN_URI) as conn:
        return conn.execute("SELECT a.appointment_id, a.status, a.email_status, a.calendar_status, "
                            "(SELECT count(*) FROM notification_outbox o WHERE o.appointment_id = a.appointment_id) "
                            "FROM appointments a WHERE a.customer_id = %s", (CUSTOMER,)).fetchall()


def _agent(script):
    model = ScriptedModel(script=script, seen=[])
    agent = create_agent(model=model, tools=[search_products_semantic, *ORDER_TOOLS, *BOOKING_TOOLS],
                         middleware=[booking_login_guard, make_scope_tools({"orders", "booking"}), make_confirmation_middleware()],
                         context_schema=CustomerContext, checkpointer=InMemorySaver(), system_prompt="Bạn là trợ lý.")
    service = ChatService(agent, config_tag="test")

    def chat(question, customer_id, thread_id, show_tools=False):
        return service.run_turn(question, customer_id, thread_id).answer

    return model, chat


def test_booking_and_order_tools_are_hidden_until_the_conversation_needs_them():
    model, chat = _agent(lambda msgs: AIMessage("ok"))
    chat("kem chống nắng cho da dầu", CUSTOMER, "t-scope-1", show_tools=False)
    assert model.seen[-1]["tools"] == ["search_products_semantic"] and "BẢNG NGÀY" not in model.seen[-1]["system"]
    chat("mình muốn đặt lịch soi da cuối tuần", CUSTOMER, "t-scope-2", show_tools=False)
    assert {"find_consultation_slots", "book_consultation"} <= set(model.seen[-1]["tools"]) and "get_my_orders" not in model.seen[-1]["tools"]
    assert "BẢNG NGÀY" in model.seen[-1]["system"] and "(ngày mai)" in model.seen[-1]["system"]
    chat("đơn DH000945 của tôi giao tới đâu rồi", CUSTOMER, "t-scope-3", show_tools=False)
    assert "get_my_order_detail" in model.seen[-1]["tools"] and "book_consultation" not in model.seen[-1]["tools"]


def test_guest_asking_to_book_gets_a_canned_login_reply_without_calling_the_model():
    model, chat = _agent(lambda msgs: AIMessage("không được gọi"))
    answer = chat("cho mình đặt lịch soi da", None, "t-guest", show_tools=False)
    assert "đăng nhập" in answer and model.seen == []


def test_tool_schemas_never_expose_customer_id():
    for t in [*BOOKING_TOOLS, *ORDER_TOOLS]:
        assert "customer_id" not in t.args and "runtime" not in t.args, t.name


@pytest.mark.parametrize("text, kind", [("xác nhận", "approve"), ("ok nhé", "approve"), ("Đồng ý", "approve"), ("đặt luôn", "approve"),
                                        ("đổi sang 3 giờ chiều được không", "reject"), ("không", "reject"), ("ok nhưng đổi sang thứ 7", "reject"),
                                        ("để mình nghĩ thêm", "reject")])
def test_only_a_short_clear_yes_counts_as_confirmation(text, kind):
    assert decision_from_reply(text)["type"] == kind


def _booking_script(msgs):
    """find slots -> book khung đầu tiên -> tóm tắt kết quả."""
    last = msgs[-1]
    if last.type == "human":
        return _call("find_consultation_slots", {"service_code": "soi_da", "date": DAY})
    if last.type == "tool" and last.name == "find_consultation_slots":
        return _call("book_consultation", {"service_code": "soi_da", "start": json.loads(last.content)["slots"][0]["start"], "note": "da dầu"})
    return AIMessage(f"KẾT QUẢ TOOL: {last.content}")


def test_booking_waits_for_customer_confirmation_then_books_for_the_logged_in_customer():
    _wipe()
    try:
        model, chat = _agent(_booking_script)
        card = chat("đặt lịch soi da giúp mình", CUSTOMER, "t-book-ok", show_tools=False)
        assert "xác nhận đặt lịch" in card and "Soi da" in card and "Trả lời" in card
        assert "email" not in card              # thẻ xác nhận không đoán hay đọc email của khách
        assert _appointments() == []                                    # CHƯA ghi gì trước khi khách đồng ý
        answer = chat("xác nhận", CUSTOMER, "t-book-ok", show_tools=False)
        rows = _appointments()
        assert len(rows) == 1 and rows[0][1] == "confirmed" and rows[0][2] in ("pending", "skipped")   # thư nằm trong outbox
        assert rows[0][3] == "skipped" and rows[0][4] == 1                                          # lịch tắt; đúng một thư
        assert rows[0][0] in answer and '"created": true' in answer
    finally:
        _wipe()


def test_anything_other_than_yes_cancels_the_pending_action_and_goes_back_to_the_model():
    _wipe()
    try:
        model, chat = _agent(_booking_script)
        chat("đặt lịch soi da giúp mình", CUSTOMER, "t-book-no", show_tools=False)
        answer = chat("khoan, đổi sang buổi tối được không", CUSTOMER, "t-book-no", show_tools=False)
        assert _appointments() == []
        assert "CHƯA xác nhận" in answer and "buổi tối" in answer      # ý khách được trả về cho model xử lý tiếp
    finally:
        _wipe()
