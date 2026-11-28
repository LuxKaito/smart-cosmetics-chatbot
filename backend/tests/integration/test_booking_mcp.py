"""MCP server đặt lịch chạy thật qua stdio, Google Calendar tắt (dry_run), không tốn request LLM. Thư lịch hẹn là dòng
`notification_outbox` (dịch vụ mail của cửa hàng gửi), nên test kiểm outbox thay vì nội dung thư.
MCP server là tiến trình con: nó đọc cài đặt cửa hàng từ BFF thật ở SHOP_API_URL (BFF phải đang chạy).
Chạy:  uv run pytest tests/integration/test_booking_mcp.py -q
"""
import asyncio
import json
import os
import sys
from datetime import datetime, timedelta

import psycopg
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from chatbot.core.config import get_settings

ADMIN_URI = get_settings().postgres_uri
CFG = get_settings().booking
CUSTOMER, OTHER = "KH0005", "KH0006"


# MCP server qua stdio
def _wipe():
    with psycopg.connect(ADMIN_URI) as conn:
        conn.execute("DELETE FROM appointments WHERE customer_id = ANY(%s)", ([CUSTOMER, OTHER],))   # outbox xoá theo (CASCADE)


async def _session_calls(calls):
    params = StdioServerParameters(command=sys.executable, args=["-m", "chatbot.mcp_servers.booking.server"],
                                   env={**os.environ, "BOOKING_NOTIFY_MODE": "dry_run", "PYTHONIOENCODING": "utf-8"})
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            return await calls(s)


def _text(res) -> dict:
    """Kết quả thường -> dict JSON; lỗi nghiệp vụ (isError) -> {"error": "<thông báo có mã lỗi trong ngoặc vuông>"}."""
    text = "".join(c.text for c in res.content if getattr(c, "type", "") == "text")
    return {"error": text} if getattr(res, "isError", False) or getattr(res, "is_error", False) else json.loads(text)


def _outbox(appointment_id: str) -> list[tuple]:
    with psycopg.connect(ADMIN_URI) as conn:
        return conn.execute("SELECT kind, status, payload FROM notification_outbox WHERE appointment_id = %s ORDER BY id",
                            (appointment_id,)).fetchall()


def _account_email() -> str | None:
    with psycopg.connect(ADMIN_URI) as conn:
        return conn.execute("SELECT email FROM customers WHERE customer_id = %s", (CUSTOMER,)).fetchone()[0]


def test_mcp_server_full_booking_flow_in_dry_run():
    _wipe()
    email = _account_email()                    # email tài khoản cửa hàng (dữ liệu mẫu: @example.test)
    expected = "queued" if email else "no_email_on_file"
    day = (datetime.now(CFG.tz) + timedelta(days=3)).date().isoformat()

    async def calls(s):
        tools = {t.name: t for t in (await s.list_tools()).tools}
        assert sorted(tools) == ["book_consultation", "cancel_consultation", "find_consultation_slots",
                                 "list_my_consultations", "reschedule_consultation"]
        slots = _text(await s.call_tool("find_consultation_slots", {"service_code": "soi_da", "date": day}))
        assert 1 <= len(slots["slots"]) <= 6
        first, last = slots["slots"][0]["start"], slots["slots"][-1]["start"]

        booked = _text(await s.call_tool("book_consultation", {"customer_id": CUSTOMER, "service_code": "soi_da", "start": first, "note": "da dầu"}))
        assert booked["appointment"]["created"] and booked["notification"] == {"email": expected, "calendar": "skipped"}
        appt_id = booked["appointment"]["appointment_id"]
        assert not email or email not in json.dumps(booked, ensure_ascii=False)                         # không lộ email cho LLM
        (kind, status, payload), = _outbox(appt_id)                                                     # thư ghi cùng transaction
        assert kind == "confirmed" and status == ("pending" if email else "skipped") and payload["email"] == email
        assert payload["note"] == "da dầu" and payload["startsAt"].startswith(first[:16])

        again = _text(await s.call_tool("book_consultation", {"customer_id": CUSTOMER, "service_code": "soi_da", "start": first}))
        assert again["appointment"]["appointment_id"] == appt_id and again["appointment"]["created"] is False
        assert again["notification"] == {"email": expected, "calendar": "skipped"} and len(_outbox(appt_id)) == 1   # không thư thứ hai

        stolen = _text(await s.call_tool("cancel_consultation", {"customer_id": OTHER, "appointment_id": appt_id}))
        assert "[NOT_FOUND]" in stolen["error"]                                                          # khách khác không huỷ được

        moved = _text(await s.call_tool("reschedule_consultation", {"customer_id": CUSTOMER, "appointment_id": appt_id, "new_start": last}))
        assert moved["appointment"]["start"] == last
        assert _outbox(appt_id)[-1][0] == "rescheduled" and _outbox(appt_id)[-1][2]["previousStartsAt"].startswith(first[:16])

        mine = _text(await s.call_tool("list_my_consultations", {"customer_id": CUSTOMER}))
        assert [a["appointment_id"] for a in mine["appointments"]] == [appt_id]
        assert _text(await s.call_tool("list_my_consultations", {"customer_id": OTHER}))["appointments"] == []

        gone = _text(await s.call_tool("cancel_consultation", {"customer_id": CUSTOMER, "appointment_id": appt_id, "reason": "bận"}))
        assert gone["appointment"]["status"] == "cancelled"
        assert _outbox(appt_id)[-1][0] == "cancelled" and _outbox(appt_id)[-1][2]["cancelReason"] == "bận"
        bad = _text(await s.call_tool("book_consultation", {"customer_id": CUSTOMER, "service_code": "soi_da", "start": "2020-01-01T10:00"}))
        assert "[PAST]" in bad["error"] and "Hôm nay" in bad["error"]                                     # lỗi có hướng xử lý

    try:
        asyncio.run(_session_calls(calls))
    finally:
        _wipe()
