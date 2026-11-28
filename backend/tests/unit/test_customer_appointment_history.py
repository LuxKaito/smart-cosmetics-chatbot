"""Trang "Lịch hẹn" của cửa hàng: khách thấy cả lịch sử (đã qua, đã huỷ, nhân viên chốt đã đến / không đến),
còn trợ lý (mặc định) chỉ thấy lịch sắp tới còn hiệu lực."""
from __future__ import annotations

from contextlib import contextmanager

from tests.unit.test_staff_appointments_api import CFG, NOW, _Result, appt, at

from chatbot.booking.service import BookingService

ROWS = [
    appt("LH-20261127-001", "KH0001", at(27, 19), status="completed"),
    appt("LB-20261125-001", "KH0001", at(25, 10), status="no_show"),
    appt("LB-20261126-001", "KH0001", at(26, 15), status="cancelled"),
    appt("LH-20261130-001", "KH0001", at(30, 9)),
    appt("LH-20261130-002", "KH0412", at(30, 10)),                      # của khách khác
]


class HistoryConn:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, sql, params=()):
        customer_id = params[0]
        mine = [r for r in self.rows if r["customer_id"] == customer_id]
        if "status = 'confirmed' AND ends_at > %s" in sql:
            now = params[1]
            found = sorted((r for r in mine if r["status"] == "confirmed" and r["ends_at"] > now), key=lambda r: r["starts_at"])
            return _Result(found)
        if "ORDER BY starts_at DESC" in sql:
            return _Result(sorted(mine, key=lambda r: r["starts_at"], reverse=True))
        raise AssertionError(f"SQL không lường trước: {sql}")


def service():
    svc = BookingService(CFG, now_fn=lambda: NOW)

    @contextmanager
    def fake_conn():
        yield HistoryConn(ROWS)

    svc._conn = fake_conn
    return svc


def test_default_is_upcoming_only_for_the_assistant():
    ids = [a["appointment_id"] for a in service().list_for_customer("KH0001")]
    assert ids == ["LH-20261130-001"]


def test_include_past_adds_history_newest_first_without_duplicates():
    items = service().list_for_customer("KH0001", include_past=True)
    assert [a["appointment_id"] for a in items] == [
        "LH-20261130-001",                                                 # sắp tới trước
        "LH-20261127-001", "LB-20261126-001", "LB-20261125-001",            # lịch sử, mới nhất lên đầu
    ]
    assert {a["appointment_id"]: a["status"] for a in items}["LH-20261127-001"] == "completed"


def test_history_never_includes_other_customers():
    assert all(a["appointment_id"] != "LH-20261130-002" for a in service().list_for_customer("KH0001", include_past=True))
