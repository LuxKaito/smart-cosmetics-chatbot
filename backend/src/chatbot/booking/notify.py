"""Đồng bộ lịch hẹn đã ghi vào PostgreSQL lên Google Calendar của shop (sự kiện cho nhân viên xem). Thư cho khách KHÔNG gửi ở
đây: lịch hẹn ghi dòng `notification_outbox` và dịch vụ `mail` của cửa hàng gửi (xem chatbot/booking/outbox.py).

Google lỗi thì lịch hẹn vẫn có hiệu lực; lỗi ghi vào appointments.notify_error, `calendar_status = 'failed'`, đồng bộ bù bằng
`chatbot notify-retry`. Chưa bật lịch (chưa có token Google hoặc BOOKING_NOTIFY_MODE=dry_run): không gọi Google,
`calendar_status = 'skipped'`.
"""
from __future__ import annotations

import logging

from chatbot.booking.service import BookingService
from chatbot.core.config import SERVICES, BookingConfig

log = logging.getLogger(__name__)

_client = None


def _google(cfg: BookingConfig):
    global _client
    if _client is None:
        from chatbot.booking.google_client import GoogleClient  # import muộn: chưa bật lịch thì không cần tài khoản Google
        _client = GoogleClient(cfg)
    return _client


def google_busy(cfg: BookingConfig):
    """busy_fn cho BookingService khi đã bật lịch; None khi chưa bật."""
    if not cfg.live:
        return None

    def busy(start, end):
        try:
            return _google(cfg).busy(start, end)
        except Exception as exc:                          # không đọc được lịch chặn -> vẫn cho đặt theo PostgreSQL
            log.warning(f"[booking] freebusy lỗi ({type(exc).__name__}: {exc}) — bỏ qua lịch chặn")
            return []
    return busy


def notify(kind: str, appointment_id: str, svc: BookingService) -> dict:
    """kind: confirmed | rescheduled | cancelled. Tạo / cập nhật / xoá sự kiện Google Calendar của lịch hẹn, ghi `calendar_status`.
    Trả `{"calendar": synced | failed | skipped}`."""
    cfg = svc.cfg
    if not cfg.live:
        svc.mark_calendar(appointment_id, status="skipped", google_event_id=None, error=None)
        return {"calendar": "skipped"}
    row = svc.raw(appointment_id)
    status, event_id, error = "synced", None, None
    try:
        g = _google(cfg)
        if kind == "cancelled":
            g.delete_event(appointment_id)
        else:
            contact = svc.contact(row["customer_id"])
            service = SERVICES.get(row["service_code"])
            appt = {**row, "service_name": service.name if service else row["service_code"]}
            event_id = g.upsert_event(appt, f"{contact['full_name']} ({row['customer_id']})",
                                      f"Mã lịch hẹn {appointment_id}. Ghi chú của khách: {row.get('note') or '(không)'}")
    except Exception as exc:
        status, error = "failed", f"calendar: {type(exc).__name__}: {exc}"[:300]
    svc.mark_calendar(appointment_id, status=status, google_event_id=event_id, error=error)
    return {"calendar": status}


def retry_pending(svc: BookingService | None = None) -> int:
    """Đồng bộ bù các lịch hẹn có `calendar_status` pending / failed. Chưa bật lịch thì không làm gì (trả 0)."""
    svc = svc or BookingService()
    if not svc.cfg.live:
        log.info("[booking] chưa bật Google Calendar (chưa có token hoặc BOOKING_NOTIFY_MODE=dry_run) — không có gì để đồng bộ")
        return 0
    rows = svc.pending_calendar()
    for r in rows:
        kind = "cancelled" if r["status"] == "cancelled" else ("rescheduled" if r["ics_sequence"] else "confirmed")
        log.info(f"{r['appointment_id']} {kind} {notify(kind, r['appointment_id'], svc)}")
    return len(rows)
