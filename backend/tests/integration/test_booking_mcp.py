"""Thư xác nhận + MCP server đặt lịch chạy thật qua stdio ở chế độ dry_run (không gọi Google, không tốn request LLM).
Chạy:  uv run pytest tests/integration/test_booking_mcp.py -q
"""
import asyncio
import json
import os
import re
import sys
from datetime import datetime, timedelta
from email import message_from_bytes

import psycopg
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from chatbot.booking.emails import build_mime, render_email
from chatbot.core.config import get_settings

ADMIN_URI = get_settings().postgres_uri
CFG = get_settings().booking
CUSTOMER, OTHER = "KH0005", "KH0006"


def _appt(seq=0):
    return {"appointment_id": "LB-20261006-001", "customer_id": CUSTOMER, "service_code": "soi_da", "note": "da nhạy cảm, hay đỏ",
            "starts_at": datetime(2026, 10, 6, 14, 0, tzinfo=CFG.tz), "ends_at": datetime(2026, 10, 6, 14, 30, tzinfo=CFG.tz),
            "ics_sequence": seq}


# thư
def _visible(html: str) -> str:
    return re.sub(r"<[^>]+>", " ", html)


def test_confirmation_email_has_every_block_a_customer_needs():
    c = render_email("confirmed", _appt(), "Nguyễn Thị An", CFG)
    assert c.subject.startswith("Xác nhận lịch hẹn · 14:00 Thứ Ba 06/10")
    for needle in ("Đã xác nhận lịch tư vấn", "Hẹn bạn tại buổi tư vấn", "chăm sóc da cùng LuxBerry",
                   "Xin chào Nguyễn Thị An, lịch hẹn của bạn đã được ghi nhận thành công.", "Thông tin lịch hẹn",
                   "Dịch vụ", "Ngày", "Giờ", "Địa điểm", "Mã lịch", "06/10/2026", "14:00 – 14:30", "LB-20261006-001", "Soi da",
                   "da nhạy cảm, hay đỏ", "Xem chi tiết lịch hẹn", "Đến sớm 5–10 phút", "Có thể đổi lịch nếu cần",
                   "Thêm vào Google Calendar", "Chăm sóc làn da bằng sự thấu hiểu.", CFG.shop_address,
                   "Bạn nhận thư này vì", 'lang="vi"', 'alt="LuxBerry Beauty"', 'src="cid:luxberry-logo"'):
        assert needle in c.html or needle in _visible(c.html), needle
    assert f'href="{get_settings().frontend_url}/appointments/LB-20261006-001"' in c.html
    assert "dates=20261006T070000Z%2F20261006T073000Z" in c.gcal_url          # 14:00 giờ VN = 07:00 UTC
    for needle in ("LB-20261006-001", "14:00 – 14:30", "Soi da", c.detail_url, c.gcal_url, CFG.shop_address):
        assert needle in c.text, needle
    assert "<" not in c.text.replace("<3", "")                                # bản text thuần không lẫn thẻ HTML
    assert len(c.html.encode("utf-8")) < 102_000                              # Gmail cắt thư HTML lớn hơn ~102 KB


def test_email_engineering_rules():
    c = render_email("confirmed", _appt(), "An", CFG)
    assert "Georgia" not in c.html and "'Times New Roman'" in c.html          # Georgia vẽ dấu rời với chữ ấ, ề…
    assert 'role="presentation"' in c.html and "max-width:600px" in c.html and 'width="600"' in c.html
    assert "display:none" in c.html and "mso-hide:all" in c.html              # preheader ẩn
    button = re.search(r'<td[^>]*>\s*<a class="btn" href="[^"]*/appointments/[^"]+"[^>]*>([^<]*)</a>', c.html)
    assert button and "Xem chi tiết lịch hẹn" in button.group(1)              # nút = <a> có padding trong <td>, không dùng ảnh
    assert re.search(r'<img [^>]*width="\d+" height="\d+"', c.html)


def test_email_escapes_customer_supplied_text():
    c = render_email("confirmed", {**_appt(), "note": "<script>alert(1)</script>"}, "An <b>", CFG)
    assert "<script>" not in c.html and "&lt;script&gt;" in c.html and "An &lt;b&gt;" in c.html


def test_reschedule_and_cancel_variants():
    moved = render_email("rescheduled", _appt(1), "An", CFG, previous_when="Thứ Hai, 05/10/2026 · 10:00–10:30")
    assert "Đã đổi lịch tư vấn" in moved.html and "Lịch cũ" in moved.html and "10:00–10:30" in moved.html
    assert "Thêm vào Google Calendar" in moved.html and "Lịch cũ" in moved.text and "/appointments/LB-20261006-001" in moved.html
    gone = render_email("cancelled", _appt(2), "An", CFG)
    assert "Đã huỷ lịch tư vấn" in gone.html and "Thêm vào Google Calendar" not in gone.html
    assert "Thêm vào Google Calendar" not in gone.text and "Đến sớm" not in gone.html
    assert "/appointments/LB-20261006-001" in gone.html and "Xem chi tiết lịch hẹn" in gone.html     # vẫn dẫn tới trang chi tiết
    assert "Ghi chú" not in gone.html



def test_mime_has_text_html_inline_logo_and_calendar_parts():
    content = render_email("confirmed", _appt(), "An", CFG)
    msg = message_from_bytes(build_mime(content, "khach@example.com", CFG).as_bytes())
    types = [p.get_content_type() for p in msg.walk()]
    assert types == ["multipart/mixed", "multipart/alternative", "text/plain", "multipart/related", "text/html", "image/png",
                     "text/calendar"]
    logo = next(p for p in msg.walk() if p.get_content_type() == "image/png")
    cid = logo["Content-ID"].strip("<>")
    assert f"cid:{cid}" in content.html and logo.get_payload(decode=True)[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(logo.get_payload(decode=True)) < 60_000
    assert CFG.shop_email in msg["From"] and msg["To"] == "khach@example.com"


# MCP server qua stdio
def _wipe():
    with psycopg.connect(ADMIN_URI) as conn:
        ids = [r[0] for r in conn.execute("DELETE FROM appointments WHERE customer_id = ANY(%s) RETURNING appointment_id",
                                          ([CUSTOMER, OTHER],)).fetchall()]
    for i in ids:
        for f in CFG.outbox_dir.glob(f"{i}-*"):
            f.unlink()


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


VERIFIED = "khach.thu@example.com"         # tên miền dành cho thử nghiệm, không ai nhận thư


def _set_verified_email(email: str | None) -> None:
    """Thư lịch hẹn chỉ gửi tới email khách đã xác minh: test bật / tắt email đó cho khách thử."""
    with psycopg.connect(ADMIN_URI, autocommit=True) as conn:
        conn.execute("UPDATE customers SET notify_email = %s, notify_email_verified_at = CASE WHEN %s::text IS NULL THEN NULL ELSE now() END "
                     "WHERE customer_id = %s", (email, email, CUSTOMER))


def test_mcp_server_full_booking_flow_in_dry_run():
    _wipe()
    _set_verified_email(VERIFIED)
    day = (datetime.now(CFG.tz) + timedelta(days=3)).date().isoformat()

    async def calls(s):
        tools = {t.name: t for t in (await s.list_tools()).tools}
        assert sorted(tools) == ["book_consultation", "cancel_consultation", "find_consultation_slots",
                                 "list_my_consultations", "reschedule_consultation"]
        slots = _text(await s.call_tool("find_consultation_slots", {"service_code": "soi_da", "date": day}))
        assert 1 <= len(slots["slots"]) <= 6
        first, last = slots["slots"][0]["start"], slots["slots"][-1]["start"]

        booked = _text(await s.call_tool("book_consultation", {"customer_id": CUSTOMER, "service_code": "soi_da", "start": first, "note": "da dầu"}))
        assert booked["appointment"]["created"] and booked["notification"]["mode"] == "dry_run"
        appt_id = booked["appointment"]["appointment_id"]
        assert "@" in booked["notification"]["sent_to"] and "*" in booked["notification"]["sent_to"]   # email đã che
        assert VERIFIED not in json.dumps(booked, ensure_ascii=False)                                   # không lộ email thật
        assert (CFG.outbox_dir / f"{appt_id}-confirmed.html").exists()
        assert f"To: {VERIFIED}".encode() in (CFG.outbox_dir / f"{appt_id}-confirmed.eml").read_bytes()   # thư tới email đã xác minh

        again = _text(await s.call_tool("book_consultation", {"customer_id": CUSTOMER, "service_code": "soi_da", "start": first}))
        assert again["appointment"]["appointment_id"] == appt_id and again["appointment"]["created"] is False
        assert again["notification"] == {"email": "dry_run"}                                            # trạng thái thư thật của lịch đã có

        stolen = _text(await s.call_tool("cancel_consultation", {"customer_id": OTHER, "appointment_id": appt_id}))
        assert "[NOT_FOUND]" in stolen["error"]                                                          # khách khác không huỷ được

        moved = _text(await s.call_tool("reschedule_consultation", {"customer_id": CUSTOMER, "appointment_id": appt_id, "new_start": last}))
        assert moved["appointment"]["start"] == last and (CFG.outbox_dir / f"{appt_id}-rescheduled.html").exists()

        mine = _text(await s.call_tool("list_my_consultations", {"customer_id": CUSTOMER}))
        assert [a["appointment_id"] for a in mine["appointments"]] == [appt_id]
        assert _text(await s.call_tool("list_my_consultations", {"customer_id": OTHER}))["appointments"] == []

        gone = _text(await s.call_tool("cancel_consultation", {"customer_id": CUSTOMER, "appointment_id": appt_id, "reason": "bận"}))
        assert gone["appointment"]["status"] == "cancelled"
        bad = _text(await s.call_tool("book_consultation", {"customer_id": CUSTOMER, "service_code": "soi_da", "start": "2020-01-01T10:00"}))
        assert "[PAST]" in bad["error"] and "Hôm nay" in bad["error"]                                     # lỗi có hướng xử lý

    try:
        asyncio.run(_session_calls(calls))
    finally:
        _wipe()
        _set_verified_email(None)
