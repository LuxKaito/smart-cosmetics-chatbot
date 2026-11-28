"""Bộ test API: ứng dụng thật (lifespan chạy) + model kịch bản + InMemorySaver -> 0 request Gemini.

PostgreSQL / Neo4j / Redis / MCP đặt lịch là dịch vụ THẬT (docker compose); thư xác nhận luôn ở chế độ dry-run (tests/conftest.py).
Test đặt lịch chỉ dùng khách KH0010–KH0015 và ngày cách hôm nay >= 10 ngày, rồi xoá lịch của chính các khách đó
cùng các file thư dry-run của những lịch ấy trong backend/var/outbox/.
"""
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver

from chatbot.core.config import get_settings
from chatbot.main import create_app

TEST_CUSTOMERS = ("KH0010", "KH0011", "KH0012", "KH0013", "KH0014", "KH0015")
USAGE = {"input_tokens": 1000, "output_tokens": 100, "total_tokens": 1100, "input_token_details": {"cache_read": 200}}


class ScriptedModel(BaseChatModel):
    """Model giả: mỗi lượt gọi `script(messages)` để lấy AIMessage."""
    script: Callable[[list], AIMessage]

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs: Any):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self.script(messages))])


def call(name: str, args: dict) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call-{name}", "type": "tool_call"}])


def say(text: str) -> AIMessage:
    """Câu trả lời cuối của model giả, có usage để kiểm phần tính tiền."""
    return AIMessage(text, usage_metadata=USAGE, response_metadata={"model_name": "gemini-3.5-flash-lite"})


def slot(days: int = 11, hour: int = 10) -> str:
    """Giờ bắt đầu (ISO, giờ cửa hàng) cách hôm nay `days` ngày — luôn >= 10 ngày, trong giới hạn 14 ngày của cửa hàng."""
    tz = get_settings().booking.tz
    day = (datetime.now(tz) + timedelta(days=days)).replace(hour=hour, minute=0, second=0, microsecond=0)
    return day.isoformat(timespec="minutes")


def scenario(messages: list) -> AIMessage:
    """Kịch bản chung: câu của khách chứa từ khoá nào thì model làm việc đó."""
    last = messages[-1]
    if last.type == "human":
        text = last.text
        if "[profile]" in text:
            return call("get_my_profile", {})
        if "[book]" in text:
            return call("book_consultation", {"service_code": "soi_da", "start": slot(11, 10)})
        if "[book2]" in text:
            return call("book_consultation", {"service_code": "soi_da", "start": slot(12, 15)})
        return say("Mình có thể tư vấn kem chống nắng phù hợp cho bạn.")
    if last.type == "tool" and "CHƯA xác nhận" in last.content:             # khách từ chối thẻ: thao tác không chạy
        return say("Mình giữ nguyên, bạn muốn đổi sang giờ khác không?")
    if last.type == "tool" and last.name == "book_consultation":
        return say("Đã xử lý yêu cầu đặt lịch." if "KHÔNG THỰC HIỆN" not in last.content else "Chưa đặt được lịch.")
    if last.type == "tool":
        return say("Đã xem hồ sơ của bạn.")
    return say("Mình giữ nguyên, bạn muốn đổi sang giờ khác không?")


@pytest.fixture(scope="session")
def settings():
    return get_settings().model_copy(update={"warmup": False, "app_env": "dev"})


@pytest.fixture(scope="session")
def client(settings):
    app = create_app(settings, model=ScriptedModel(script=scenario), checkpointer=InMemorySaver(), features={"booking", "orders"})
    with TestClient(app) as c:
        yield c


def _purge_appointments() -> None:
    with psycopg.connect(get_settings().postgres_uri, autocommit=True) as conn:
        codes = [row[0] for row in conn.execute("DELETE FROM appointments WHERE customer_id = ANY(%s) RETURNING appointment_id",
                                                (list(TEST_CUSTOMERS),)).fetchall()]
    outbox = get_settings().booking.outbox_dir
    for code in codes:                                   # chỉ file của đúng các lịch vừa xoá
        for file in outbox.glob(f"{code}-*"):
            file.unlink()


@pytest.fixture(autouse=True)
def clean_appointments():
    _purge_appointments()
    yield
    _purge_appointments()


@pytest.fixture(scope="session")
def kit():
    """Các hàm dựng model kịch bản cho test ở mức service (chế độ importlib không cho import chéo giữa các file test)."""
    from types import SimpleNamespace
    return SimpleNamespace(ScriptedModel=ScriptedModel, call=call, say=say, scenario=scenario, slot=slot)
