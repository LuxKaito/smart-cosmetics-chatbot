"""`notify` chỉ còn đồng bộ Google Calendar và ghi `calendar_status`; `notify-retry` không làm gì khi chưa bật lịch.
BookingService và Google giả — không cần database, không gọi Google."""
from __future__ import annotations

from dataclasses import replace

import pytest

from chatbot.booking import notify
from chatbot.core.config import get_settings

CODE = "LH-20990101-001"


class FakeService:
    def __init__(self, live: bool, rows=()):
        mode = "live" if live else "dry_run"
        self.cfg = replace(get_settings().booking, notify_mode=mode)
        self.rows, self.marked = list(rows), []

    def raw(self, appointment_id):
        return {"appointment_id": appointment_id, "customer_id": "KH0001", "service_code": "soi_da", "note": None,
                "status": "confirmed", "ics_sequence": 0}

    def contact(self, customer_id):
        return {"customer_id": customer_id, "full_name": "Nguyễn Thị Thử", "email": "khach@example.test"}

    def mark_calendar(self, appointment_id, *, status, google_event_id, error):
        self.marked.append((appointment_id, status, google_event_id, error))

    def pending_calendar(self):
        return self.rows


class FakeGoogle:
    def __init__(self, fail=False):
        self.fail, self.calls = fail, []

    def upsert_event(self, appt, label, description):
        self.calls.append(("upsert", appt["appointment_id"], appt["service_name"]))
        if self.fail:
            raise RuntimeError("invalid_grant")
        return "event-1"

    def delete_event(self, appointment_id):
        self.calls.append(("delete", appointment_id))


@pytest.fixture()
def google(monkeypatch):
    def install(fake):
        monkeypatch.setattr(notify, "_google", lambda cfg: fake)
        return fake
    return install


def test_without_google_the_calendar_is_skipped_and_google_is_never_called(google):
    g = google(FakeGoogle())
    svc = FakeService(live=False)
    assert notify.notify("confirmed", CODE, svc) == {"calendar": "skipped"}
    assert svc.marked == [(CODE, "skipped", None, None)] and g.calls == []


def test_live_sync_marks_synced_or_failed_and_cancel_deletes_the_event(google):
    g = google(FakeGoogle())
    svc = FakeService(live=True)
    assert notify.notify("confirmed", CODE, svc) == {"calendar": "synced"}
    assert notify.notify("cancelled", CODE, svc) == {"calendar": "synced"}
    assert g.calls == [("upsert", CODE, "Soi da & tư vấn chăm sóc da 1:1"), ("delete", CODE)]
    assert svc.marked[0] == (CODE, "synced", "event-1", None)

    google(FakeGoogle(fail=True))
    failed = FakeService(live=True)
    assert notify.notify("rescheduled", CODE, failed) == {"calendar": "failed"}
    assert failed.marked == [(CODE, "failed", None, "calendar: RuntimeError: invalid_grant")]


def test_retry_does_nothing_until_google_is_connected_then_syncs_pending_rows(google):
    g = google(FakeGoogle())
    assert notify.retry_pending(FakeService(live=False, rows=[{"appointment_id": CODE, "status": "confirmed", "ics_sequence": 0}])) == 0
    rows = [{"appointment_id": CODE, "status": "cancelled", "ics_sequence": 1},
            {"appointment_id": "LH-20990101-002", "status": "confirmed", "ics_sequence": 2}]
    assert notify.retry_pending(FakeService(live=True, rows=rows)) == 2
    assert g.calls == [("delete", CODE), ("upsert", "LH-20990101-002", "Soi da & tư vấn chăm sóc da 1:1")]
