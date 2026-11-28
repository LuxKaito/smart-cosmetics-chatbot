"""Thư lịch hẹn qua `notification_outbox`: payload đúng hợp đồng `appointment-notification` của cửa hàng, ghi CÙNG kết nối
(transaction) với lịch hẹn, chỉ khi lịch thật sự được tạo / đổi / huỷ; khách không có email -> dòng `skipped`. Kết nối giả, không
chạm PostgreSQL."""
from __future__ import annotations

from contextlib import contextmanager, nullcontext
from datetime import UTC, datetime, timedelta

import pytest
from psycopg.types.json import Jsonb

from chatbot.booking import outbox
from chatbot.booking.service import BookingService
from chatbot.core.config import get_settings

CFG = get_settings().booking
TZ = CFG.tz
NOW = datetime(2026, 11, 29, 10, 0, tzinfo=TZ)
EVENT_FIELDS = {"kind", "appointmentId", "customerCode", "customerName", "email", "serviceName", "startsAt", "endsAt",
                "previousStartsAt", "previousEndsAt", "note", "cancelReason"}       # AppointmentNotificationEvent trừ outboxId


def row(appointment_id="LH-20261130-001", start=datetime(2026, 11, 30, 14, 0, tzinfo=TZ), minutes=30, **extra):
    return {"appointment_id": appointment_id, "customer_id": "KH0001", "service_code": "soi_da", "seat": 1,
            "starts_at": start.astimezone(UTC), "ends_at": (start + timedelta(minutes=minutes)).astimezone(UTC), "status": "confirmed",
            "note": None, "cancel_reason": None, "ics_sequence": 0, "email_status": "pending", "calendar_status": "pending", **extra}


CONTACT = {"customer_id": "KH0001", "full_name": "Nguyễn Thị Thử", "email": "khach@example.test"}


def test_the_payload_has_exactly_the_fields_of_the_shop_event_in_local_time():
    p = outbox.build_payload("confirmed", row(note="  da dầu  "), CONTACT, TZ)
    assert set(p) == EVENT_FIELDS
    assert p == {"kind": "confirmed", "appointmentId": "LH-20261130-001", "customerCode": "KH0001", "customerName": "Nguyễn Thị Thử",
                 "email": "khach@example.test", "serviceName": "Soi da & tư vấn chăm sóc da 1:1",
                 "startsAt": "2026-11-30T14:00:00+07:00", "endsAt": "2026-11-30T14:30:00+07:00",
                 "previousStartsAt": None, "previousEndsAt": None, "note": "da dầu", "cancelReason": None}


def test_reschedule_carries_the_old_time_and_cancel_carries_the_reason():
    old = row(start=datetime(2026, 11, 30, 9, 0, tzinfo=TZ))
    moved = outbox.build_payload("rescheduled", row(), CONTACT, TZ, previous=old)
    assert (moved["previousStartsAt"], moved["previousEndsAt"]) == ("2026-11-30T09:00:00+07:00", "2026-11-30T09:30:00+07:00")
    gone = outbox.build_payload("cancelled", row(status="cancelled", cancel_reason="bận việc"), CONTACT, TZ, previous=old)
    assert gone["cancelReason"] == "bận việc" and gone["previousStartsAt"] is None
    with pytest.raises(ValueError):
        outbox.build_payload("reminder", row(), CONTACT, TZ)


class Recorder:
    def __init__(self):
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))


def test_enqueue_marks_a_customer_without_email_as_skipped():
    conn = Recorder()
    assert outbox.enqueue(conn, "confirmed", row(), CONTACT, TZ) == "queued"
    (sql, params), = conn.calls
    assert sql.startswith("INSERT INTO notification_outbox") and "RETURNING" not in sql      # booking_rw không có quyền SELECT
    assert params[0] == "LH-20261130-001" and params[1] == "confirmed" and params[3] == "pending"
    assert isinstance(params[2], Jsonb) and params[2].obj["email"] == "khach@example.test"

    conn = Recorder()
    assert outbox.enqueue(conn, "confirmed", row(), {**CONTACT, "email": "  "}, TZ) == "no_email_on_file"
    (insert, params), (update, update_params) = conn.calls
    assert params[3] == "skipped" and params[2].obj["email"] is None
    assert update.startswith("UPDATE appointments SET email_status = 'skipped'") and update_params == ("LH-20261130-001",)
    assert outbox.stored_email_notice("skipped") == "no_email_on_file"
    assert outbox.stored_email_notice("pending") == outbox.stored_email_notice("queued") == "queued"


class BookingConn:
    """Đủ các câu SQL của BookingService.book / reschedule / cancel; mọi câu ghi đi qua MỘT kết nối như trong transaction thật."""

    def __init__(self, email, existing=None):
        self.email, self.rows, self.log = email, {r["appointment_id"]: r for r in (existing or [])}, []

    def transaction(self):
        return nullcontext()

    def execute(self, sql, params=()):
        self.log.append((sql, params))
        if sql.startswith("SELECT customer_id, full_name, email FROM customers"):
            return _Result([{"customer_id": params[0], "full_name": "Nguyễn Thị Thử", "email": self.email}])
        if sql.startswith("SELECT * FROM appointments WHERE customer_id = %s AND service_code = %s AND starts_at = %s"):
            return _Result([r for r in self.rows.values() if r["starts_at"] == params[2] and r["status"] == "confirmed"])
        if sql.startswith("SELECT count(*) AS n FROM appointments"):
            return _Result([{"n": 0}])
        if sql.startswith("SELECT 1 FROM appointments WHERE customer_id = %s AND status = 'confirmed'"):
            return _Result([])
        if sql.startswith("SELECT pg_advisory_xact_lock"):
            return _Result([])
        if "WHERE appointment_id ~ %s" in sql:
            return _Result([{"n": 0}])
        if sql.startswith("INSERT INTO appointments"):
            code, customer_id, service_code, seat, starts_at, ends_at, note = params
            new = row(code, starts_at.astimezone(TZ), seat=seat, note=note)
            self.rows[code] = new
            return _Result([new])
        if sql.startswith("SELECT * FROM appointments WHERE appointment_id = %s AND customer_id = %s FOR UPDATE"):
            return _Result([dict(self.rows[params[0]])] if params[0] in self.rows else [])
        if sql.startswith("UPDATE appointments SET seat = %s, starts_at = %s, ends_at = %s"):
            seat, starts_at, ends_at, code = params
            self.rows[code] = {**self.rows[code], "seat": seat, "starts_at": starts_at, "ends_at": ends_at, "ics_sequence": 1}
            return _Result([dict(self.rows[code])])
        if sql.startswith("UPDATE appointments SET status = 'cancelled'"):
            reason, code = params
            self.rows[code] = {**self.rows[code], "status": "cancelled", "cancel_reason": reason}
            return _Result([dict(self.rows[code])])
        if sql.startswith(("INSERT INTO notification_outbox", "UPDATE appointments SET email_status")):
            return _Result([])
        raise AssertionError(f"SQL không lường trước: {sql}")

    def outbox(self):
        return [params for sql, params in self.log if sql.startswith("INSERT INTO notification_outbox")]


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return self._rows


def service(conn) -> BookingService:
    svc = BookingService(CFG, now_fn=lambda: NOW)

    @contextmanager
    def fake_conn():
        yield conn

    svc._conn = fake_conn
    return svc


def test_book_writes_one_outbox_row_on_the_booking_connection_and_none_for_a_repeat():
    conn = BookingConn("khach@example.test")
    svc = service(conn)
    booked = svc.book("KH0001", "soi_da", "2026-11-30T14:00")
    assert booked["created"] is True and booked["email_notification"] == "queued"
    (appointment_id, kind, payload, status), = conn.outbox()
    assert (appointment_id, kind, status) == (booked["appointment_id"], "confirmed", "pending")
    assert payload.obj["startsAt"] == "2026-11-30T14:00:00+07:00" and payload.obj["email"] == "khach@example.test"

    again = svc.book("KH0001", "soi_da", "2026-11-30T14:00")                  # gọi lặp: không thư thứ hai
    assert again["created"] is False and again["email_notification"] == "queued" and len(conn.outbox()) == 1


def test_book_for_a_customer_without_email_is_skipped_and_said_so():
    conn = BookingConn(None)
    booked = service(conn).book("KH0001", "soi_da", "2026-11-30T14:00")
    assert booked["email_notification"] == "no_email_on_file"
    assert conn.outbox()[0][3] == "skipped"
    assert any(sql.startswith("UPDATE appointments SET email_status = 'skipped'") for sql, _ in conn.log)


def test_reschedule_records_the_old_time_and_resets_the_calendar_and_cancel_records_the_reason():
    old = row(start=datetime(2026, 11, 30, 14, 0, tzinfo=TZ))
    conn = BookingConn("khach@example.test", [old])
    svc = service(conn)
    same = svc.reschedule("KH0001", old["appointment_id"], "2026-11-30T14:00")
    assert same["changed"] is False and conn.outbox() == []                  # đúng giờ cũ: không thư
    moved = svc.reschedule("KH0001", old["appointment_id"], "2026-11-30T16:00")
    assert moved["changed"] is True and moved["email_notification"] == "queued"
    (_, kind, payload, _), = conn.outbox()
    assert kind == "rescheduled" and payload.obj["previousStartsAt"] == "2026-11-30T14:00:00+07:00"
    assert payload.obj["startsAt"] == "2026-11-30T16:00:00+07:00"
    update = next(sql for sql, _ in conn.log if sql.startswith("UPDATE appointments SET seat"))
    assert "calendar_status = 'pending'" in update and "email_status = 'pending'" in update   # notify-retry đồng bộ lại lịch

    gone = svc.cancel("KH0001", old["appointment_id"], "bận việc")
    assert gone["status"] == "cancelled" and gone["email_notification"] == "queued"
    assert conn.outbox()[-1][1] == "cancelled" and conn.outbox()[-1][2].obj["cancelReason"] == "bận việc"
    cancel_sql = next(sql for sql, _ in conn.log if sql.startswith("UPDATE appointments SET status = 'cancelled'"))
    assert "calendar_status = 'pending'" in cancel_sql
