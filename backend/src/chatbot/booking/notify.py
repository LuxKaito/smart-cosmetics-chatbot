"""Thông báo sau khi lịch hẹn đã ghi vào PostgreSQL: sự kiện trên Google Calendar của shop + thư cho khách.

Google lỗi thì lịch hẹn vẫn có hiệu lực; lỗi ghi vào appointments.notify_error và gửi bù bằng `chatbot notify-retry`.
Thư chỉ gửi tới email khách đã xác minh; chưa có thì trạng thái `skipped` (không phải lỗi, không thử lại).
Chế độ dry_run (chưa có token Google hoặc BOOKING_NOTIFY_MODE=dry_run): không gọi Google, ghi thư ra backend/var/outbox/.
"""
from __future__ import annotations

import logging

from chatbot.booking.emails import build_mime, render_email
from chatbot.booking.service import BookingService, mask_email
from chatbot.core.config import SERVICES, BookingConfig

log = logging.getLogger(__name__)

_client = None


def _google(cfg: BookingConfig):
    global _client
    if _client is None:
        from chatbot.booking.google_client import GoogleClient  # import muộn: dry_run không cần tài khoản Google
        _client = GoogleClient(cfg)
    return _client


def google_busy(cfg: BookingConfig):
    """busy_fn cho BookingService khi chạy thật; None ở dry_run."""
    if not cfg.live:
        return None

    def busy(start, end):
        try:
            return _google(cfg).busy(start, end)
        except Exception as exc:                          # không đọc được lịch chặn -> vẫn cho đặt theo PostgreSQL
            log.warning(f"[booking] freebusy lỗi ({type(exc).__name__}: {exc}) — bỏ qua lịch chặn")
            return []
    return busy


def notify(kind: str, appointment_id: str, svc: BookingService, previous_when: str = "") -> dict:
    """kind: confirmed | rescheduled | cancelled. Trả về trạng thái THẬT của từng kênh để agent nói đúng với khách."""
    cfg = svc.cfg
    row = svc.raw(appointment_id)
    contact = svc.contact(row["customer_id"])
    service = SERVICES.get(row["service_code"])
    content = render_email(kind, row, contact["full_name"], cfg, previous_when)
    result = {"mode": "live" if cfg.live else "dry_run", "sent_to": mask_email(contact["email"]), "email": "", "calendar": ""}
    to_email = contact["email"] or ""
    if not to_email:
        result["email"] = "no_email_on_file"

    if not cfg.live:
        cfg.outbox_dir.mkdir(parents=True, exist_ok=True)
        stem = cfg.outbox_dir / f"{appointment_id}-{kind}"
        stem.with_suffix(".html").write_text(content.html, encoding="utf-8")
        if to_email:
            stem.with_suffix(".eml").write_bytes(build_mime(content, to_email, cfg).as_bytes())
        svc.mark_notified(appointment_id, email_status="dry_run" if to_email else "skipped", google_event_id=None, error=None)
        result.update(email=result["email"] or "dry_run", calendar="dry_run", preview=str(stem.with_suffix(".html")))
        return result

    errors, event_id = [], None
    appt = {**row, "service_name": service.name if service else row["service_code"]}
    try:
        g = _google(cfg)
        if kind == "cancelled":
            g.delete_event(appointment_id)
        else:
            event_id = g.upsert_event(appt, f"{contact['full_name']} ({row['customer_id']})",
                                      f"Mã lịch hẹn {appointment_id}. Ghi chú của khách: {row.get('note') or '(không)'}")
        result["calendar"] = "synced"
    except Exception as exc:
        result["calendar"] = "failed"
        errors.append(f"calendar: {type(exc).__name__}: {exc}"[:300])
    if to_email:
        try:
            _google(cfg).send(build_mime(content, to_email, cfg))
            result["email"] = "sent"
        except Exception as exc:
            result["email"] = "failed"
            errors.append(f"email: {type(exc).__name__}: {exc}"[:300])
    status = "failed" if errors else ("sent" if result["email"] == "sent" else "skipped")
    svc.mark_notified(appointment_id, google_event_id=event_id, error=" | ".join(errors) or None, email_status=status)
    return result


def retry_pending(svc: BookingService | None = None) -> int:
    svc = svc or BookingService()
    rows = svc.pending_notifications(include_dry_run=svc.cfg.live)   # đã nối Google: gửi luôn các thư trước đó mới ghi ra file
    for r in rows:
        kind = "cancelled" if r["status"] == "cancelled" else ("rescheduled" if r["ics_sequence"] else "confirmed")
        log.info(f"{r['appointment_id']} {kind} {notify(kind, r['appointment_id'], svc)}")
    return len(rows)
