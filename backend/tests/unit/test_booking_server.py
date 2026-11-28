"""Tool của MCP server đặt lịch khi bước thông báo trục trặc SAU khi lịch hẹn đã ghi: kết quả vẫn phải nói lịch đã có và
mang trạng thái thư thật. Dùng BookingService giả — không cần database, không gọi Google."""
import json
import threading

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from chatbot.agent.tools import _shared
from chatbot.booking.service import BookingError
from chatbot.mcp_servers.booking import server

CODE = "LH-20990101-001"


class FakeService:
    def __init__(self, *, created=True, changed=True, email_status="pending", raw_fails=False):
        self.created, self.changed, self.email_status, self.raw_fails = created, changed, email_status, raw_fails
        self.marked = []

    def book(self, customer_id, service_code, start, note=""):
        return {"appointment_id": CODE, "status": "confirmed", "when": "Thứ Năm, 01/01/2099 · 10:00–10:30", "created": self.created}

    def reschedule(self, customer_id, appointment_id, new_start):
        return {"appointment_id": CODE, "status": "confirmed", "changed": self.changed, "previous_when": "Thứ Tư, 31/12/2098 · 10:00–10:30"}

    def cancel(self, customer_id, appointment_id, reason=""):
        return {"appointment_id": CODE, "status": "cancelled"}

    def raw(self, appointment_id):
        if self.raw_fails:
            raise ConnectionError("database tạm thời không trả lời")
        return {"appointment_id": appointment_id, "email_status": self.email_status}

    def mark_notified(self, appointment_id, *, email_status, google_event_id, error):
        self.marked.append((appointment_id, email_status, error))
        self.email_status = email_status


@pytest.fixture()
def use(monkeypatch):
    def install(svc, notify):
        monkeypatch.setattr(server, "_svc", lambda: svc)
        monkeypatch.setattr(server, "notify", notify)
        return svc
    return install


def _boom(kind, appointment_id, svc, previous_when=""):
    raise OSError("[Errno 30] Read-only file system: '/srv/app/backend/var/outbox'")


def test_a_notification_failure_after_the_commit_is_not_a_failed_booking(use):
    svc = use(FakeService(), _boom)
    out = json.loads(server.book_consultation("KH0001", "soi_da", "2099-01-01T10:00"))
    assert out["appointment"]["appointment_id"] == CODE and out["appointment"]["created"] is True
    assert out["notification"]["email"] == "failed" and out["notification"]["calendar"] == "failed"
    assert "ĐÃ được ghi" in out["notification"]["note"] and "sẽ được gửi sau" in out["notification"]["note"]
    assert "Read-only" not in json.dumps(out, ensure_ascii=False)             # lỗi nội bộ không tới LLM
    assert svc.marked == [(CODE, "failed", "OSError: [Errno 30] Read-only file system: '/srv/app/backend/var/outbox'")]


def test_a_repeated_call_reports_the_stored_status_not_already_sent(use):
    svc = use(FakeService(), _boom)
    server.book_consultation("KH0001", "soi_da", "2099-01-01T10:00")
    svc.created = False                                                        # gọi lặp: service trả lịch đã có
    again = json.loads(server.book_consultation("KH0001", "soi_da", "2099-01-01T10:00"))
    assert again["appointment"]["created"] is False and again["notification"]["email"] == "failed"
    assert "ĐÃ được ghi" in again["notification"]["note"]

    for stored, expected in (("pending", "pending"), ("sent", "sent"), ("dry_run", "dry_run")):
        use(FakeService(created=False, email_status=stored), _boom)
        notification = json.loads(server.book_consultation("KH0001", "soi_da", "2099-01-01T10:00"))["notification"]
        assert notification["email"] == expected and ("note" in notification) == (stored == "pending")
    use(FakeService(created=False, raw_fails=True), _boom)                     # không đọc được trạng thái: coi như còn nợ thư
    assert json.loads(server.book_consultation("KH0001", "soi_da", "2099-01-01T10:00"))["notification"]["email"] == "pending"


def test_a_slow_notification_returns_before_the_callers_timeout(use, monkeypatch):
    release = threading.Event()

    def slow(kind, appointment_id, svc, previous_when=""):
        release.wait(30)
        return {"email": "sent", "calendar": "synced"}

    svc = use(FakeService(), slow)
    monkeypatch.setattr(server, "NOTIFY_DEADLINE_SECONDS", 0.2)
    try:
        out = json.loads(server.book_consultation("KH0001", "soi_da", "2099-01-01T10:00"))
    finally:
        release.set()
    assert out["appointment"]["created"] is True and out["notification"]["email"] == "pending"
    assert "ĐÃ được ghi" in out["notification"]["note"] and svc.marked == []   # trạng thái do lần thông báo đang chạy tự ghi


def test_reschedule_and_cancel_also_survive_a_notification_failure(use):
    use(FakeService(), _boom)
    moved = json.loads(server.reschedule_consultation("KH0001", CODE, "2099-01-02T10:00"))
    assert moved["appointment"]["changed"] is True and moved["notification"]["email"] == "failed"
    assert "ĐÃ được đổi sang giờ mới" in moved["notification"]["note"] and "Thư cập nhật" in moved["notification"]["note"]
    gone = json.loads(server.cancel_consultation("KH0001", CODE))
    assert gone["appointment"]["status"] == "cancelled" and gone["notification"]["email"] == "failed"
    note = gone["notification"]["note"]                                        # huỷ xong mà thư lỗi: không được nói "đã ghi lịch"
    assert "ĐÃ được huỷ" in note and "Thư báo huỷ" in note and "được ghi" not in note and "xác nhận" not in note
    use(FakeService(changed=False, email_status="sent"), _boom)                # đổi sang đúng giờ cũ: không gửi thư mới
    assert json.loads(server.reschedule_consultation("KH0001", CODE, "2099-01-01T10:00"))["notification"] == {"email": "sent"}


def test_a_healthy_notification_is_passed_through_and_business_errors_stay_errors(use):
    result = {"mode": "dry_run", "sent_to": "n***@example.com", "email": "dry_run", "calendar": "dry_run"}
    svc = use(FakeService(), lambda kind, appointment_id, svc, previous_when="": result)
    assert json.loads(server.book_consultation("KH0001", "soi_da", "2099-01-01T10:00"))["notification"] == result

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
