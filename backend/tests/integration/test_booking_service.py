"""Nghiệp vụ đặt lịch trên PostgreSQL thật (stack docker của chatbot). Chạy:  uv run pytest tests/integration/test_booking_service.py -q

Dùng các khách có sẵn KH0001..KH0004 và KH0007 làm khách thử; mỗi test xoá lịch của họ trước và sau khi chạy.
"""
import re
import threading
from datetime import datetime

import psycopg
import pytest
from tests.shop_sample import SAMPLE_SHOP

from chatbot.booking.service import BookingError, BookingService
from chatbot.core.config import get_settings

ADMIN_URI = get_settings().postgres_uri
TEST_CUSTOMERS = ["KH0001", "KH0002", "KH0003", "KH0004", "KH0007"]
CFG = get_settings().booking
NOW = datetime(2026, 10, 5, 8, 0, tzinfo=CFG.tz)          # Thứ Hai, 08:00 — đồng hồ cố định cho mọi test
DAY = "2026-10-06"                                        # Thứ Ba
CONSULTANTS = SAMPLE_SHOP["booking"]["consultants"]       # cài đặt cửa hàng mẫu (tests/conftest.py)


def _wipe():
    with psycopg.connect(ADMIN_URI) as conn:
        conn.execute("DELETE FROM appointments WHERE customer_id = ANY(%s)", (TEST_CUSTOMERS,))


@pytest.fixture()
def svc():
    _wipe()
    yield BookingService(CFG, now_fn=lambda: NOW)
    _wipe()


def test_slots_follow_opening_hours_and_grid(svc):
    out = svc.find_slots("soi_da", DAY, limit=100)
    starts = [s["start"][11:16] for s in out["slots"]]
    assert starts[0] == "09:00" and starts[-1] == "19:30"          # 30 phút, kết thúc đúng 20:00
    assert out["weekday"] == "Thứ Ba" and all(s["seats_left"] == CONSULTANTS for s in out["slots"])
    assert svc.find_slots("tu_van_routine", DAY, limit=100)["slots"][-1]["start"][11:16] == "19:00"   # 45 phút


def test_slots_respect_lead_time_and_part_of_day(svc):
    today = svc.find_slots("soi_da", "2026-10-05", limit=100)["slots"]
    assert today[0]["start"][11:16] == "10:00"                     # 08:00 + 2 giờ đặt trước
    afternoon = svc.find_slots("soi_da", DAY, part_of_day="chieu", limit=100)["slots"]
    assert {s["start"][11:13] for s in afternoon} == {"12", "13", "14", "15", "16"}


def test_slots_reject_past_and_far_dates(svc):
    with pytest.raises(BookingError) as e:
        svc.find_slots("soi_da", "2026-10-01")
    assert e.value.code == "PAST"
    with pytest.raises(BookingError) as e:
        svc.find_slots("soi_da", "2026-12-01")
    assert e.value.code == "TOO_FAR"


def test_book_is_idempotent_for_same_customer_and_slot(svc):
    first = svc.book("KH0001", "soi_da", f"{DAY}T14:00", "da nhạy cảm")
    again = svc.book("KH0001", "soi_da", f"{DAY}T14:00")
    assert first["created"] is True and again["created"] is False
    assert first["appointment_id"] == again["appointment_id"]
    assert first["when"] == "Thứ Ba, 06/10/2026 · 14:00–14:30"
    assert "email" not in first and "phone" not in first           # không trả dữ liệu liên hệ cho agent
    with psycopg.connect(ADMIN_URI) as conn:                       # đúng một thư trong outbox, ghi cùng transaction với lịch
        rows = conn.execute("SELECT kind, status, payload->>'startsAt' FROM notification_outbox WHERE appointment_id = %s",
                            (first["appointment_id"],)).fetchall()
    assert rows == [("confirmed", "pending" if first["email_notification"] == "queued" else "skipped", "2026-10-06T14:00:00+07:00")]


def test_capacity_and_overlap_are_enforced_by_the_database(svc):
    svc.book("KH0001", "soi_da", f"{DAY}T14:00")
    svc.book("KH0002", "soi_da", f"{DAY}T14:00")                   # ghế thứ hai
    with pytest.raises(BookingError) as e:
        svc.book("KH0003", "soi_da", f"{DAY}T14:00")
    assert e.value.code == "SLOT_TAKEN"
    with pytest.raises(BookingError) as e:
        svc.book("KH0001", "tu_van_routine", f"{DAY}T14:00")       # chính khách đó, trùng giờ
    assert e.value.code == "OVERLAP_SELF"
    assert svc.find_slots("soi_da", DAY, part_of_day="chieu", limit=100)["slots"][4]["start"][11:16] == "14:30"   # 14:00 đã hết chỗ


def test_concurrent_bookings_never_exceed_capacity(svc):
    results = []

    def go(cid):
        try:
            results.append(svc.book(cid, "soi_da", f"{DAY}T16:00")["appointment_id"])
        except BookingError as exc:
            results.append(exc.code)

    threads = [threading.Thread(target=go, args=(c,)) for c in TEST_CUSTOMERS[:4]]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(r for r in results if not r.startswith("LH-")) == ["SLOT_TAKEN", "SLOT_TAKEN"]
    assert len([r for r in results if r.startswith("LH-")]) == CONSULTANTS


@pytest.mark.parametrize("start, code", [
    ("2026-10-04T10:00", "PAST"), ("2026-10-05T09:00", "TOO_SOON"), (f"{DAY}T08:30", "OUTSIDE_HOURS"),
    (f"{DAY}T19:45", "OUTSIDE_HOURS"), (f"{DAY}T14:10", "OUTSIDE_HOURS"), ("2026-11-20T10:00", "TOO_FAR"), ("mai 2h", "BAD_TIME"),
])
def test_invalid_start_times_are_rejected_with_a_code(svc, start, code):
    with pytest.raises(BookingError) as e:
        svc.book("KH0001", "soi_da", start)
    assert e.value.code == code


def test_unknown_service_and_customer(svc):
    with pytest.raises(BookingError) as e:
        svc.book("KH0001", "massage", f"{DAY}T10:00")
    assert e.value.code == "UNKNOWN_SERVICE"
    with pytest.raises(BookingError) as e:
        svc.book("KH9999", "soi_da", f"{DAY}T10:00")
    assert e.value.code == "UNKNOWN_CUSTOMER"


def test_max_active_appointments_per_customer(svc):
    svc.book("KH0001", "soi_da", f"{DAY}T10:00")
    svc.book("KH0001", "soi_da", f"{DAY}T11:00")
    with pytest.raises(BookingError) as e:
        svc.book("KH0001", "soi_da", f"{DAY}T12:00")
    assert e.value.code == "TOO_MANY"


def test_reschedule_and_cancel_only_touch_own_appointment(svc):
    appt = svc.book("KH0001", "soi_da", f"{DAY}T10:00")
    with pytest.raises(BookingError) as e:
        svc.cancel("KH0002", appt["appointment_id"])                # khách khác
    assert e.value.code == "NOT_FOUND"
    moved = svc.reschedule("KH0001", appt["appointment_id"], f"{DAY}T15:30")
    assert moved["changed"] and moved["when"].endswith("15:30–16:00") and moved["previous_when"].endswith("10:00–10:30")
    assert svc.raw(appt["appointment_id"])["ics_sequence"] == 1
    cancelled = svc.cancel("KH0001", appt["appointment_id"], "bận đột xuất")
    assert cancelled["status"] == "cancelled" and svc.list_for_customer("KH0001") == []
    assert svc.raw(appt["appointment_id"])["ics_sequence"] == 2
    with pytest.raises(BookingError) as e:
        svc.cancel("KH0001", appt["appointment_id"])
    assert e.value.code == "NOT_ACTIVE"
    assert svc.book("KH0001", "soi_da", f"{DAY}T10:00")["created"]   # giờ cũ được giải phóng


def test_cannot_change_within_lead_time(svc):
    appt = svc.book("KH0001", "soi_da", "2026-10-05T10:00")
    late = BookingService(CFG, now_fn=lambda: datetime(2026, 10, 5, 9, 0, tzinfo=CFG.tz))
    with pytest.raises(BookingError) as e:
        late.cancel("KH0001", appt["appointment_id"])
    assert e.value.code == "TOO_LATE"


# mã lịch hẹn mới LH-YYYYMMDD-NNN (mã LB-... cũ vẫn dùng được)
LH = re.compile(r"^LH-[0-9]{8}-[0-9]{3}$")


def test_codes_run_per_day_and_restart_each_day(svc):
    a = svc.book("KH0001", "soi_da", "2026-10-16T10:00")
    b = svc.book("KH0002", "soi_da", "2026-10-16T15:00")
    c = svc.book("KH0001", "soi_da", "2026-10-17T10:00")
    assert (a["appointment_id"], b["appointment_id"]) == ("LH-20261016-001", "LH-20261016-002")
    assert c["appointment_id"] == "LH-20261017-001" and LH.match(c["appointment_id"])
    assert svc.raw(a["appointment_id"])["appointment_id"] == "LH-20261016-001"


def test_cancelled_rows_still_count_and_reschedule_keeps_code(svc):
    a = svc.book("KH0001", "soi_da", "2026-10-16T10:00")
    svc.cancel("KH0001", a["appointment_id"])
    b = svc.book("KH0001", "soi_da", "2026-10-16T10:00")
    assert b["appointment_id"] == "LH-20261016-002"
    moved = svc.reschedule("KH0001", b["appointment_id"], "2026-10-17T11:00")
    assert moved["appointment_id"] == "LH-20261016-002"          # mã không đổi khi đổi giờ


def test_code_collision_is_retried_with_next_number(svc):
    with psycopg.connect(ADMIN_URI) as conn:                      # lịch cũ LB-...-002 (ngày đó chưa có lịch nào khác)
        conn.execute("INSERT INTO appointments (appointment_id, customer_id, service_code, seat, starts_at, ends_at, status) "
                     "VALUES ('LB-20261016-002', 'KH0007', 'soi_da', 2, %s, %s, 'cancelled')",
                     (datetime(2026, 10, 16, 18, 0, tzinfo=CFG.tz), datetime(2026, 10, 16, 18, 30, tzinfo=CFG.tz)))
    got = svc.book("KH0001", "soi_da", "2026-10-16T10:00")        # số lớn nhất của ngày (mọi tiền tố) = 2 -> -003
    assert got["appointment_id"] == "LH-20261016-003"


# get_for_customer
def test_get_for_customer_returns_detail_fields(svc):
    a = svc.book("KH0001", "soi_da", "2026-10-16T14:00", "da khô")
    d = svc.get_for_customer("KH0001", a["appointment_id"].lower())
    assert set(d) == {"appointment_id", "status", "service_code", "service", "date_label", "weekday", "time_label", "start", "end",
                      "minutes", "location", "customer_name", "note", "gcal_url", "maps_url", "stage"}
    assert d["date_label"] == "16/10/2026" and d["weekday"] == "Thứ Sáu" and d["time_label"] == "14:00 – 14:30"
    assert d["minutes"] == 30 and d["note"] == "da khô" and d["stage"] == "confirmed" and d["status"] == "confirmed"
    assert d["start"] == "2026-10-16T14:00+07:00" and d["customer_name"] and "calendar.google.com" in d["gcal_url"]
    assert SAMPLE_SHOP["shop"]["name"] in d["location"] and d["maps_url"].startswith("http")
    item = svc.list_for_customer("KH0001")[0]
    assert item["date_label"] == "16/10/2026" and item["time_label"] == "14:00 – 14:30"


def test_get_for_customer_hides_other_customers_and_unknown_ids(svc):
    a = svc.book("KH0001", "soi_da", "2026-10-16T14:00")
    for cid, aid in (("KH0002", a["appointment_id"]), ("KH0001", "LB-20990101-999")):
        with pytest.raises(BookingError) as e:
            svc.get_for_customer(cid, aid)
        assert e.value.code == "NOT_FOUND"


def test_get_for_customer_stages(svc):
    a = svc.book("KH0001", "soi_da", "2026-10-16T14:00")
    aid = a["appointment_id"]
    assert svc.get_for_customer("KH0001", aid)["stage"] == "confirmed"
    same_day = BookingService(CFG, now_fn=lambda: datetime(2026, 10, 16, 8, 0, tzinfo=CFG.tz))
    assert same_day.get_for_customer("KH0001", aid)["stage"] == "upcoming"
    for status, stage in (("completed", "completed"), ("no_show", "cancelled")):
        with psycopg.connect(ADMIN_URI) as conn:
            conn.execute("UPDATE appointments SET status = %s WHERE appointment_id = %s", (status, aid))
        assert svc.get_for_customer("KH0001", aid)["stage"] == stage
    with psycopg.connect(ADMIN_URI) as conn:
        conn.execute("UPDATE appointments SET status = 'confirmed' WHERE appointment_id = %s", (aid,))
    svc.cancel("KH0001", aid)
    assert svc.get_for_customer("KH0001", aid)["stage"] == "cancelled"
