"""Thư lịch hẹn theo mẫu transactional outbox: chatbot KHÔNG gửi thư.

Đặt / đổi / huỷ lịch ghi một dòng `notification_outbox` trong CÙNG transaction với lịch hẹn, nên lịch đã ghi thì chắc chắn có
dòng thư, lịch không ghi được thì không có thư nào. ai-bridge của cửa hàng đọc các dòng `pending`, phát sự kiện Kafka
`appointment-notification`; dịch vụ `mail` của cửa hàng gửi thư (một người gửi chung cho mọi thư của LuxBerry).

`payload` = sự kiện `AppointmentNotificationEvent` (libs/interfaces/src/lib/queue/events.interface.ts) trừ `outboxId`, tên trường
camelCase. Người nhận là `customers.email` (email tài khoản cửa hàng); khách không có email thì dòng ở `skipped` và lịch hẹn
ghi `email_status = 'skipped'`.
"""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from psycopg.types.json import Jsonb

from chatbot.core.config import SERVICES

KINDS = ("confirmed", "rescheduled", "cancelled")
EMAIL_QUEUED = "queued"                 # đã xếp hàng cho dịch vụ mail của cửa hàng
NO_EMAIL = "no_email_on_file"           # tài khoản không có email: không có thư


def _iso(moment: datetime, tz: ZoneInfo) -> str:
    return moment.astimezone(tz).isoformat()


def build_payload(kind: str, row: dict, contact: dict, tz: ZoneInfo, previous: dict | None = None) -> dict:
    """Nội dung một thư lịch hẹn. `row`: bản ghi appointments SAU khi ghi; `contact`: customer_id, full_name, email của khách;
    `previous`: bản ghi TRƯỚC khi đổi (chỉ dùng cho `rescheduled`). Giờ là ISO 8601 có múi giờ của cửa hàng."""
    if kind not in KINDS:
        raise ValueError(f"loại thư không hợp lệ: {kind!r}")
    svc = SERVICES.get(row["service_code"])
    moved = previous if kind == "rescheduled" and previous is not None else None
    return {
        "kind": kind,
        "appointmentId": row["appointment_id"],
        "customerCode": row["customer_id"],
        "customerName": (contact.get("full_name") or "").strip(),
        "email": (contact.get("email") or "").strip() or None,     # None = không có email: dòng `skipped`, không bao giờ được phát
        "serviceName": svc.name if svc else row["service_code"],
        "startsAt": _iso(row["starts_at"], tz),
        "endsAt": _iso(row["ends_at"], tz),
        "previousStartsAt": _iso(moved["starts_at"], tz) if moved else None,
        "previousEndsAt": _iso(moved["ends_at"], tz) if moved else None,
        "note": (row.get("note") or "").strip() or None,
        "cancelReason": ((row.get("cancel_reason") or "").strip() or None) if kind == "cancelled" else None,
    }


def enqueue(conn, kind: str, row: dict, contact: dict, tz: ZoneInfo, previous: dict | None = None) -> str:
    """Ghi dòng outbox trên `conn` (transaction của lịch hẹn, chưa commit). Trả trạng thái thư cho agent: `queued` | `no_email_on_file`.
    Không dùng RETURNING: role `booking_rw` chỉ có quyền INSERT trên bảng outbox, không đọc lại được."""
    payload = build_payload(kind, row, contact, tz, previous)
    has_email = payload["email"] is not None
    conn.execute("INSERT INTO notification_outbox (appointment_id, kind, payload, status) VALUES (%s, %s, %s, %s)",
                 (row["appointment_id"], kind, Jsonb(payload), "pending" if has_email else "skipped"))
    if not has_email:
        conn.execute("UPDATE appointments SET email_status = 'skipped' WHERE appointment_id = %s", (row["appointment_id"],))
    return EMAIL_QUEUED if has_email else NO_EMAIL


def stored_email_notice(email_status: str | None) -> str:
    """Trạng thái thư của một lịch đã có (gọi lặp, đổi sang đúng giờ cũ): không ghi outbox mới, chỉ đọc lại cột email_status."""
    return NO_EMAIL if email_status == "skipped" else EMAIL_QUEUED
