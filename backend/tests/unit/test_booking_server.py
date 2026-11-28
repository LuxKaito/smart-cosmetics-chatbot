"""Tool của MCP server đặt lịch: thư do dịch vụ mail của cửa hàng gửi (service đã ghi outbox), server chỉ còn đồng bộ Google
Calendar. Bước đồng bộ trục trặc SAU khi lịch hẹn đã ghi thì kết quả vẫn phải nói lịch đã có và mang trạng thái thật.
Dùng BookingService giả — không cần database, không gọi Google."""
import json
import threading

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from chatbot.agent.tools import _shared
from chatbot.booking.service import BookingError
from chatbot.mcp_servers.booking import server

CODE = "LH-20990101-001"


class FakeService:
    def __init__(self, *, created=True, changed=True, email="queued", calendar_status="pending", raw_fails=False):
        self.created, self.changed, self.email, self.calendar_status, self.raw_fails = created, changed, email, calendar_status, raw_fails
        self.marked = []

    def book(self, customer_id, service_code, start, note=""):
        return {"appointment_id": CODE, "status": "confirmed", "when": "Thứ Năm, 01/01/2099 · 10:00–10:30", "created": self.created,
                "email_notification": self.email}

    def reschedule(self, customer_id, appointment_id, new_start):
        return {"appointment_id": CODE, "status": "confirmed", "changed": self.changed, "previous_when": "Thứ Tư, 31/12/2098 · 10:00–10:30",
                "email_notification": self.email}

    def cancel(self, customer_id, appointment_id, reason=""):
        return {"appointment_id": CODE, "status": "cancelled", "email_notification": self.email}

    def raw(self, appointment_id):
        if self.raw_fails:
            raise ConnectionError("database tạm thời không trả lời")
        return {"appointment_id": appointment_id, "calendar_status": self.calendar_status}

    def mark_calendar(self, appointment_id, *, status, google_event_id, error):
        self.marked.append((appointment_id, status, error))
        self.calendar_status = status


@pytest.fixture()
def use(monkeypatch):
    def install(svc, notify):
        monkeypatch.setattr(server, "_svc", lambda: svc)
        monkeypatch.setattr(server, "notify", notify)
        return svc
    return install


def _boom(kind, appointment_id, svc):
    raise OSError("[Errno 30] Read-only file system: '/srv/app/backend/secrets/google/token.json'")


def _synced(kind, appointment_id, svc):
    return {"calendar": "synced"}


def test_the_email_status_comes_from_the_outbox_written_with_the_booking(use):
    use(FakeService(), _synced)
    out = json.loads(server.book_consultation("KH0001", "soi_da", "2099-01-01T10:00"))
    assert out["appointment"]["appointment_id"] == CODE and out["appointment"]["created"] is True
    assert out["notification"] == {"email": "queued", "calendar": "synced"}
    assert "email_notification" not in out["appointment"] and "sent_to" not in json.dumps(out)

    use(FakeService(email="no_email_on_file"), _synced)
    assert json.loads(server.book_consultation("KH0001", "soi_da", "2099-01-01T10:00"))["notification"]["email"] == "no_email_on_file"


def test_a_calendar_failure_after_the_commit_is_not_a_failed_booking(use):
    svc = use(FakeService(), _boom)
    out = json.loads(server.book_consultation("KH0001", "soi_da", "2099-01-01T10:00"))
    assert out["appointment"]["created"] is True and out["notification"] == {"email": "queued", "calendar": "failed"}
    assert "Read-only" not in json.dumps(out, ensure_ascii=False)             # lỗi nội bộ không tới LLM
    assert svc.marked == [(CODE, "failed", "OSError: [Errno 30] Read-only file system: '/srv/app/backend/secrets/google/token.json'")]


def test_a_repeated_call_reports_the_stored_status_without_syncing_again(use):
    calls = []

    def counting(kind, appointment_id, svc):
        calls.append(kind)
        return {"calendar": "synced"}

    for stored in ("pending", "synced", "failed", "skipped"):
        use(FakeService(created=False, calendar_status=stored), counting)
        notification = json.loads(server.book_consultation("KH0001", "soi_da", "2099-01-01T10:00"))["notification"]
        assert notification == {"email": "queued", "calendar": stored}
    assert calls == []
    use(FakeService(created=False, raw_fails=True), counting)                 # không đọc được trạng thái: coi như còn nợ
    assert json.loads(server.book_consultation("KH0001", "soi_da", "2099-01-01T10:00"))["notification"]["calendar"] == "pending"


def test_a_slow_calendar_returns_before_the_callers_timeout(use, monkeypatch):
    release = threading.Event()

    def slow(kind, appointment_id, svc):
        release.wait(30)
        return {"calendar": "synced"}

    svc = use(FakeService(), slow)
    monkeypatch.setattr(server, "NOTIFY_DEADLINE_SECONDS", 0.2)
    try:
        out = json.loads(server.book_consultation("KH0001", "soi_da", "2099-01-01T10:00"))
    finally:
        release.set()
    assert out["appointment"]["created"] is True and out["notification"] == {"email": "queued", "calendar": "pending"}
    assert svc.marked == []                                                   # trạng thái do lần đồng bộ đang chạy tự ghi


def test_reschedule_and_cancel_also_survive_a_calendar_failure(use):
    use(FakeService(), _boom)
    moved = json.loads(server.reschedule_consultation("KH0001", CODE, "2099-01-02T10:00"))
    assert moved["appointment"]["changed"] is True and moved["notification"] == {"email": "queued", "calendar": "failed"}
    gone = json.loads(server.cancel_consultation("KH0001", CODE))
    assert gone["appointment"]["status"] == "cancelled" and gone["notification"]["calendar"] == "failed"
    use(FakeService(changed=False, calendar_status="synced"), _boom)          # đổi sang đúng giờ cũ: không đồng bộ, không thư mới
    assert json.loads(server.reschedule_consultation("KH0001", CODE, "2099-01-01T10:00"))["notification"] == \
        {"email": "queued", "calendar": "synced"}


def test_business_errors_stay_errors(use):
    svc = use(FakeService(), _synced)

    def taken(*args, **kwargs):
        raise BookingError("SLOT_TAKEN", "Khung giờ này vừa có người đặt mất.")
    svc.book = taken
    with pytest.raises(ToolError, match=r"\[SLOT_TAKEN\]"):
        server.book_consultation("KH0001", "soi_da", "2099-01-01T10:00")


def test_a_write_tool_that_gets_no_answer_does_not_claim_nothing_happened(monkeypatch):
    class Dead:
        def call(self, tool, args):
            raise TimeoutError()

    monkeypatch.setattr(_shared, "client", lambda name: Dead())
    read = _shared._mcp("booking", "list_my_consultations", {"customer_id": "KH0001"})
    write = _shared._mcp("booking", "book_consultation", {"customer_id": "KH0001"}, write=True)
    assert read.startswith("LỖI HỆ THỐNG (TimeoutError)") and "chưa thực hiện được" in read
    assert write.startswith("LỖI HỆ THỐNG (TimeoutError)") and "KHÔNG RÕ" in write and "list_my_consultations" in write
    assert "chưa thực hiện được" not in write
