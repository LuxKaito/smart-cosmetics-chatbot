"""MCP server đặt lịch chạy thật qua stdio, không tốn request LLM: gọi lịch hẹn của cửa hàng ở BFF thật (SHOP_API_URL) bằng
token khách (tests/shop_booking.py). BFF phải đang chạy; thư lịch hẹn đi Mailpit (MAIL_HOST trống).
Chạy:  uv run pytest tests/integration/test_booking_mcp.py -q
"""
import asyncio
import json
import os
import sys
from datetime import datetime, timedelta

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from tests.shop_booking import appointments_of, cancel_all, token_for

from chatbot.core.config import get_settings

CFG = get_settings().booking
CUSTOMER, OTHER = "KH0005", "KH0006"


async def _session_calls(calls):
    params = StdioServerParameters(command=sys.executable, args=["-m", "chatbot.mcp_servers.booking.server"],
                                   env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            return await calls(s)


def _text(res) -> dict:
    """Kết quả thường -> dict JSON; lỗi nghiệp vụ (isError) -> {"error": "<thông báo có mã lỗi trong ngoặc vuông>"}."""
    text = "".join(c.text for c in res.content if getattr(c, "type", "") == "text")
    return {"error": text} if getattr(res, "isError", False) or getattr(res, "is_error", False) else json.loads(text)


def test_mcp_server_full_booking_flow_against_the_shop():
    cancel_all([CUSTOMER, OTHER])
    me, other = token_for(CUSTOMER), token_for(OTHER)
    day = (datetime.now(CFG.tz) + timedelta(days=10)).date().isoformat()

    async def calls(s):
        tools = {t.name: t for t in (await s.list_tools()).tools}
        assert sorted(tools) == ["book_consultation", "cancel_consultation", "find_consultation_slots",
                                 "list_my_consultations", "reschedule_consultation"]
        public = _text(await s.call_tool("find_consultation_slots", {"service_code": "soi_da", "date": day}))
        slots = _text(await s.call_tool("find_consultation_slots", {"service_code": "soi_da", "date": day, "customer_token": me}))
        assert 1 <= len(slots["slots"]) <= 6 and public["date"] == slots["date"]
        first, last = slots["slots"][0]["start"], slots["slots"][-1]["start"]

        booked = _text(await s.call_tool("book_consultation", {"customer_token": me, "service_code": "soi_da", "start": first,
                                                                "note": "da dầu"}))
        appt_id = booked["appointment"]["appointment_id"]
        assert booked["appointment"]["start"] == first and booked["notification"]["email"] in ("queued", "no_email_on_file")
        text = json.dumps(booked, ensure_ascii=False)
        assert "@" not in text and me not in text                                      # không lộ email / token cho LLM

        again = _text(await s.call_tool("book_consultation", {"customer_token": me, "service_code": "soi_da", "start": first}))
        assert again["appointment"]["appointment_id"] == appt_id                       # cửa hàng không tạo trùng

        stolen = _text(await s.call_tool("cancel_consultation", {"customer_token": other, "appointment_id": appt_id}))
        assert "[NOT_FOUND]" in stolen["error"]                                         # khách khác không huỷ được

        moved = _text(await s.call_tool("reschedule_consultation", {"customer_token": me, "appointment_id": appt_id, "new_start": last}))
        assert moved["appointment"]["start"] == last and moved["appointment"]["changed"] is True

        mine = _text(await s.call_tool("list_my_consultations", {"customer_token": me}))
        assert [a["appointment_id"] for a in mine["appointments"]] == [appt_id]
        assert _text(await s.call_tool("list_my_consultations", {"customer_token": other}))["appointments"] == []

        gone = _text(await s.call_tool("cancel_consultation", {"customer_token": me, "appointment_id": appt_id}))
        assert gone["appointment"]["status"] == "cancelled"
        bad = _text(await s.call_tool("book_consultation", {"customer_token": me, "service_code": "soi_da", "start": "2020-01-01T10:00"}))
        assert "[PAST]" in bad["error"] and "Hôm nay" in bad["error"]                   # lỗi có hướng xử lý
        guest = _text(await s.call_tool("list_my_consultations", {"customer_token": "not-a-token"}))
        assert "[LOGIN_REQUIRED]" in guest["error"]

    try:
        asyncio.run(_session_calls(calls))
        assert appointments_of(CUSTOMER) == []
    finally:
        cancel_all([CUSTOMER, OTHER])
