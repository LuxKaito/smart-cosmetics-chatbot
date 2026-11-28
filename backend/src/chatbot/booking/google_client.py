"""Google Calendar của tài khoản shop (OAuth người dùng): sự kiện cho mỗi lịch hẹn + đọc bận / rảnh của lịch chính.
Thư cho khách không gửi từ đây: dịch vụ `mail` của cửa hàng gửi (chatbot.booking.outbox).

Token do lệnh `chatbot google-auth` tạo MỘT LẦN (đăng nhập trên trình duyệt) rồi tự làm mới bằng refresh token.
Quyền xin ở mức hẹp nhất đủ dùng — xem SCOPES.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from chatbot.core import shop_settings
from chatbot.core.config import BookingConfig

SCOPES = [
    "https://www.googleapis.com/auth/calendar.app.created",   # tạo lịch phụ + quản lý sự kiện CHỈ trên lịch do app tạo
    "https://www.googleapis.com/auth/calendar.freebusy",      # đọc bận/rảnh (không đọc nội dung sự kiện) của lịch chính
    "https://www.googleapis.com/auth/userinfo.email", "openid",   # biết đang đăng nhập tài khoản nào (chặn đăng nhập nhầm)
]
CALENDAR_NAME = "Lịch tư vấn tại cửa hàng"
CALENDAR_API = ("calendar", "v3")        # tên + phiên bản của Google Calendar API


def google_event_id(appointment_id: str) -> str:
    """ID sự kiện do client tự đặt (chỉ ký tự base32hex a-v, 0-9): cùng một lịch hẹn luôn ra cùng một ID, nên gọi lại
    events.insert sau khi mạng rớt sẽ nhận 409 thay vì tạo sự kiện thứ hai."""
    return hashlib.sha1(f"luxberry-appointment:{appointment_id}".encode()).hexdigest()


class GoogleClient:
    def __init__(self, cfg: BookingConfig):
        self.cfg = cfg
        creds = Credentials.from_authorized_user_file(str(cfg.token_file), SCOPES)
        if not creds.valid:
            creds.refresh(Request())                       # refresh token hết hạn / bị thu hồi -> RefreshError, tầng gọi ghi lại lỗi
            cfg.token_file.write_text(creds.to_json(), encoding="utf-8")
        self.calendar = build(*CALENDAR_API, credentials=creds, cache_discovery=False)
        meta = cfg.token_file.with_name("calendar.json")
        self.calendar_id = cfg.calendar_id or (json.loads(meta.read_text(encoding="utf-8"))["calendar_id"] if meta.exists() else "primary")

    # Calendar
    def _event_body(self, appt: dict, customer_label: str, description: str) -> dict:
        tz = str(self.cfg.tz)
        settings = shop_settings.current()             # chưa đọc được cài đặt: sự kiện không ghi địa điểm
        return {
            "id": google_event_id(appt["appointment_id"]),
            "summary": f"{appt['service_name']} · {customer_label} · {appt['appointment_id']}",
            "location": f"{settings.shop.name}, {settings.shop.address}" if settings else "",
            "description": description,
            "start": {"dateTime": appt["starts_at"].isoformat(), "timeZone": tz},
            "end": {"dateTime": appt["ends_at"].isoformat(), "timeZone": tz},
            "status": "confirmed",
            "reminders": {"useDefault": False, "overrides": [{"method": "popup", "minutes": 30}]},
            "extendedProperties": {"private": {"appointment_id": appt["appointment_id"], "customer_id": appt["customer_id"]}},
        }

    def upsert_event(self, appt: dict, customer_label: str, description: str) -> str:
        """Tạo hoặc cập nhật sự kiện của lịch hẹn. ID tất định nên gọi lặp không sinh sự kiện trùng (409 -> cập nhật)."""
        body = self._event_body(appt, customer_label, description)
        events = self.calendar.events()
        try:
            events.insert(calendarId=self.calendar_id, body=body, sendUpdates="none").execute()
        except HttpError as exc:
            if exc.resp.status != 409:
                raise
            events.update(calendarId=self.calendar_id, eventId=body["id"], body=body, sendUpdates="none").execute()
        return body["id"]

    def delete_event(self, appointment_id: str) -> None:
        try:
            self.calendar.events().delete(calendarId=self.calendar_id, eventId=google_event_id(appointment_id),
                                          sendUpdates="none").execute()
        except HttpError as exc:
            if exc.resp.status not in (404, 410):          # đã xoá / chưa từng tạo -> coi như xong
                raise

    def busy(self, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
        """Khoảng bận trên lịch CHÍNH của shop (sự kiện nhân viên tự tạo: nghỉ lễ, đóng cửa sớm…) — chặn mọi ghế tư vấn."""
        res = self.calendar.freebusy().query(body={"timeMin": start.isoformat(), "timeMax": end.isoformat(),
                                                   "timeZone": str(self.cfg.tz), "items": [{"id": "primary"}]}).execute()
        return [(datetime.fromisoformat(b["start"]), datetime.fromisoformat(b["end"]))
                for b in res["calendars"]["primary"].get("busy", [])]

