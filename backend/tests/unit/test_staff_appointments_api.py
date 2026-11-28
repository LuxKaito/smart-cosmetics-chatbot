"""/api/v1/staff/appointments: chỉ token nhân viên (`role: "staff"`) được gọi; quy tắc chốt kết quả buổi hẹn; mã lịch hẹn LH-.

Ứng dụng tối giản (router thật + bộ xử lý lỗi thật, KHÔNG chạy lifespan) dựng như production. BookingService
THẬT chạy trên một kết nối giả (`FakeConn`) giữ bảng appointments / customers trong bộ nhớ, nên không chạm PostgreSQL."""
import re
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from chatbot.api.deps import get_booking
from chatbot.api.errors import register_exception_handlers
from chatbot.api.router import build_api_router
from chatbot.booking import service as booking_service
from chatbot.booking.service import APPOINTMENT_ID_RE, BookingError, BookingService
from chatbot.core import security
from chatbot.core.config import get_settings

URL = "/api/v1/staff/appointments"
SECRET = "khoa-ky-thu-nghiem-" + "x" * 40
ISSUER, AUDIENCE = "smart-cosmetics-shop", "luxberry-chatbot"
CFG = get_settings().booking
TZ = CFG.tz
NOW = datetime(2026, 11, 29, 10, 0, tzinfo=TZ)              # Chủ Nhật 29/11/2026, 10:00 giờ Việt Nam


def at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 11, day, hour, minute, tzinfo=TZ)


def appt(appointment_id, customer_id, start, minutes=30, status="confirmed", seat=1, service_code="soi_da", note=None):
    return {"appointment_id": appointment_id, "customer_id": customer_id, "service_code": service_code, "seat": seat,
            "starts_at": start.astimezone(UTC), "ends_at": (start + timedelta(minutes=minutes)).astimezone(UTC),
            "status": status, "note": note, "ics_sequence": 0, "google_event_id": None, "email_status": "sent"}


class FakeConn:
    """Đủ các câu SQL mà BookingService dùng cho phần nhân viên và cho `_next_code`; ghi lại mọi UPDATE."""

    def __init__(self, rows, customers):
        self.rows = {r["appointment_id"]: dict(r) for r in rows}
        self.customers = customers
        self.updates = []

    def _joined(self, row):
        c = self.customers.get(row["customer_id"], {})
        return {**row, "customer_name": c.get("full_name"), "customer_phone": c.get("phone")}

    def execute(self, sql, params=()):
        if sql.startswith("SELECT * FROM appointments WHERE appointment_id = %s FOR UPDATE"):
            row = self.rows.get(params[0])
            return _Result([dict(row)] if row else [])
        if sql.startswith("UPDATE appointments SET status = %s WHERE appointment_id = %s"):
            self.updates.append(params)
            self.rows[params[1]]["status"] = params[0]
            return _Result([])
        if sql.startswith(BookingService._STAFF_SELECT + "WHERE a.appointment_id = %s"):
            row = self.rows.get(params[0])
            return _Result([self._joined(row)] if row else [])
        if sql.startswith(BookingService._STAFF_SELECT + "WHERE a.starts_at >= %s AND a.starts_at < %s"):
            lo, hi = params
            found = [r for r in self.rows.values() if lo <= r["starts_at"] < hi]
            found.sort(key=lambda r: (r["starts_at"], r["seat"], r["appointment_id"]))
            return _Result([self._joined(r) for r in found])
        if "WHERE appointment_id ~ %s" in sql:                 # _next_code: số lớn nhất của ngày, mọi tiền tố

            pattern = re.compile(params[0])
            numbers = [int(i.rsplit("-", 1)[1]) for i in self.rows if pattern.match(i)]
            return _Result([{"n": max(numbers, default=0)}])
        raise AssertionError(f"SQL không lường trước: {sql}")


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return self._rows


def make_service(rows=(), customers=None, now=NOW):
    svc = BookingService(CFG, now_fn=lambda: now)
    conn = FakeConn(rows, customers if customers is not None else CUSTOMERS)

    @contextmanager
    def fake_conn():
        yield conn

    svc._conn = fake_conn
    return svc, conn


CUSTOMERS = {"KH0412": {"full_name": "Nguyễn Thị Lan", "phone": "0901234567"},
             "KH0018": {"full_name": "Trần Minh Anh", "phone": None}}
DAY_ROWS = [
    appt("LH-20261129-003", "KH0018", at(29, 14), status="cancelled", seat=2),
    appt("LB-20261129-001", "KH0412", at(29, 9), note="da nhạy cảm"),
    appt("LH-20261129-002", "KH0018", at(29, 9, 30), minutes=45, seat=2, service_code="tu_van_routine"),
    appt("LH-20261128-001", "KH0412", at(28, 23, 30)),                   # 23:30 hôm trước (giờ VN) -> không thuộc ngày 29
    appt("LH-20261130-001", "KH0412", at(30, 0)),                        # 00:00 hôm sau -> không thuộc ngày 29
]


# xác thực
@pytest.fixture()
def settings(monkeypatch):
    cfg = get_settings().model_copy(update={"jwt_secret": SECRET, "jwt_issuer": ISSUER, "jwt_audience": AUDIENCE,
                                            "jwt_customer_claim": "sub"})
    monkeypatch.setattr(security, "get_settings", lambda: cfg)
    return cfg


@pytest.fixture()
def booking():
    svc, conn = make_service(DAY_ROWS)
    svc.calls = []
    real_list = svc.list_for_day

    def list_for_day(day):
        svc.calls.append(day)
        return real_list(day)

    svc.list_for_day = list_for_day
    svc.conn = conn
    return svc


@pytest.fixture()
def client(settings, booking):
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(build_api_router())                  # như production: route vẫn phải có
    app.dependency_overrides[get_booking] = lambda: booking
    return TestClient(app)


def token(secret: str = SECRET, minutes: int = 5, **claims) -> dict:
    """Token như backend cửa hàng cấp: {sub, role?, iss, aud, iat, exp}."""
    now = datetime.now(UTC)
    payload = {"iss": ISSUER, "aud": AUDIENCE, "iat": now, "exp": now + timedelta(minutes=minutes), **claims}
    return {"Authorization": "Bearer " + jwt.encode(payload, secret, algorithm="HS256")}


STAFF = {"sub": "staff:42", "role": "staff"}


def _call(client, method, headers):
    if method == "GET":
        return client.get(URL, params={"date": "2026-11-29"}, headers=headers)
    return client.patch(f"{URL}/LH-20261129-002", json={"status": "completed"}, headers=headers)


@pytest.mark.parametrize("method", ["GET", "PATCH"])
@pytest.mark.parametrize("claims", [
    {"sub": "KH0412"},                                   # token khách của cửa hàng: không có role
    {"sub": "KH0412", "role": "customer"},
    {"sub": "guest:3f2a9c"},                             # khách vãng lai
    {"sub": "service:ai-bridge", "role": "service"},     # token dịch vụ không phải nhân viên
    {"sub": "staff:42", "role": "Staff"},                # so khớp đúng chữ, không nới lỏng
    {"sub": "staff:42", "role": ["staff"]},
    {"sub": "staff:42"},                                 # sub kiểu nhân viên nhưng thiếu role
], ids=["customer-no-role", "customer-role", "guest", "service", "role-case", "role-list", "staff-sub-no-role"])
def test_non_staff_tokens_are_forbidden(client, booking, method, claims):
    r = _call(client, method, token(**claims))
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "FORBIDDEN"
    assert booking.calls == [] and booking.conn.updates == []


@pytest.mark.parametrize("method", ["GET", "PATCH"])
@pytest.mark.parametrize("headers", [
    {},                                                  # thiếu token
    {"Authorization": "Bearer not-a-jwt"},
    token(secret="khoa-khac-" + "y" * 40, **STAFF),      # sai chữ ký
    token(minutes=-1, **STAFF),                          # hết hạn
    token(**{**STAFF, "aud": "another-service"}),        # sai audience
    token(**{**STAFF, "iss": "someone-else"}),           # sai issuer
], ids=["missing", "garbage", "bad-signature", "expired", "wrong-aud", "wrong-iss"])
def test_missing_or_invalid_token_is_401(client, booking, method, headers):
    r = _call(client, method, headers)
    assert r.status_code == 401, r.text
    assert r.headers.get("www-authenticate") == "Bearer"
    assert booking.calls == [] and booking.conn.updates == []


def test_auth_is_checked_before_the_date(client, booking):
    assert client.get(URL, params={"date": "khong-phai-ngay"}).status_code == 401
    assert client.get(URL, params={"date": "khong-phai-ngay"}, headers=token(sub="KH0412")).status_code == 403


def test_staff_token_is_nobodys_customer(settings):
    """Token nhân viên dùng ở route của khách (chat, lịch hẹn của tôi...) không bao giờ mang mã khách `staff:42`."""
    bearer = token(**STAFF)["Authorization"].removeprefix("Bearer ")
    assert security.identity_from_token(bearer) == ("staff:42", None)


# GET: danh sách lịch trong ngày
def test_lists_every_status_of_the_vietnam_day_sorted_by_start(client, booking):
    r = client.get(URL, params={"date": "2026-11-29"}, headers=token(**STAFF))
    assert r.status_code == 200, r.text
    items = r.json()
    assert [i["appointment_id"] for i in items] == ["LB-20261129-001", "LH-20261129-002", "LH-20261129-003"]
    assert [i["status"] for i in items] == ["confirmed", "confirmed", "cancelled"]
    first = items[0]
    assert set(first) == {"appointment_id", "status", "service_code", "service", "start", "end", "date_label", "time_label",
                          "minutes", "location", "note", "seat", "customer_id", "customer_name", "customer_phone"}
    assert first == {
        "appointment_id": "LB-20261129-001", "status": "confirmed", "service_code": "soi_da",
        "service": "Soi da & tư vấn chăm sóc da 1:1", "start": "2026-11-29T09:00+07:00", "end": "2026-11-29T09:30+07:00",
        "date_label": "29/11/2026", "time_label": "09:00 – 09:30", "minutes": 30,
        "location": "LuxBerry Beauty — 225 Đường Phạm Văn Chiêu, An Hội Tây, Hồ Chí Minh, Vietnam", "note": "da nhạy cảm", "seat": 1,
        "customer_id": "KH0412", "customer_name": "Nguyễn Thị Lan", "customer_phone": "0901234567"}
    assert items[1]["minutes"] == 45 and items[1]["customer_phone"] is None and items[1]["note"] == ""


def test_date_defaults_to_today_in_vietnam(client, booking):
    booking._now = lambda: datetime(2026, 11, 29, 0, 30, tzinfo=TZ).astimezone(UTC)   # 17:30 UTC ngày 28 = 00:30 VN ngày 29
    r = client.get(URL, headers=token(**STAFF))
    assert r.status_code == 200, r.text
    assert booking.calls == [date(2026, 11, 29)] and len(r.json()) == 3


def test_a_day_without_appointments_is_an_empty_list(client, booking):
    r = client.get(URL, params={"date": "2026-12-25"}, headers=token(**STAFF))
    assert r.status_code == 200 and r.json() == []


@pytest.mark.parametrize("value", ["29-11-2026", "2026/11/29", "2026-11-29T09:00", "20261129", "2026-02-30", "2026-13-01",
                                   "2026-11-٢٩", "", "hom-nay"])
def test_bad_dates_are_422(client, booking, value):
    r = client.get(URL, params={"date": value}, headers=token(**STAFF))
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "VALIDATION_ERROR" and booking.calls == []


# PATCH: chốt kết quả buổi hẹn (qua HTTP)
def test_patch_completes_a_started_appointment(client, booking):
    r = client.patch(f"{URL}/LH-20261129-002", json={"status": "completed"}, headers=token(**STAFF))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "completed" and r.json()["customer_name"] == "Trần Minh Anh" and r.json()["seat"] == 2
    assert booking.conn.updates == [("completed", "LH-20261129-002")]


def test_patch_accepts_legacy_and_lowercase_ids(client, booking):
    r = client.patch(f"{URL}/lb-20261129-001", json={"status": "no_show"}, headers=token(**STAFF))
    assert r.status_code == 200, r.text
    assert r.json()["appointment_id"] == "LB-20261129-001" and r.json()["status"] == "no_show"


@pytest.mark.parametrize("body", [{"status": "cancelled"}, {"status": "confirmed"}, {"status": "COMPLETED"}, {"status": ""}, {}])
def test_patch_bad_body_is_422(client, booking, body):
    r = client.patch(f"{URL}/LH-20261129-002", json=body, headers=token(**STAFF))
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR" and booking.conn.updates == []


@pytest.mark.parametrize("appointment_id", ["LH-20261129-999", "LB-20990101-001", "khong-co"])
def test_patch_unknown_id_is_404(client, booking, appointment_id):
    r = client.patch(f"{URL}/{appointment_id}", json={"status": "completed"}, headers=token(**STAFF))
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND" and booking.conn.updates == []


def test_patch_cancelled_is_409_invalid_status(client, booking):
    r = client.patch(f"{URL}/LH-20261129-003", json={"status": "completed"}, headers=token(**STAFF))
    assert r.status_code == 409 and r.json()["code"] == "INVALID_STATUS"
    assert "đã huỷ" in r.json()["message"] and booking.conn.updates == []


def test_patch_before_start_is_409_too_early(client, booking):
    r = client.patch(f"{URL}/LH-20261130-001", json={"status": "no_show"}, headers=token(**STAFF))
    assert r.status_code == 409 and r.json()["code"] == "TOO_EARLY"
    assert "00:00 ngày 30/11/2026" in r.json()["message"] and booking.conn.updates == []


# quy tắc chuyển trạng thái (BookingService.set_outcome, đồng hồ cố định)
@pytest.mark.parametrize("status", ["completed", "no_show"])
def test_confirmed_becomes_the_outcome_from_the_start_time(status):
    svc, conn = make_service([appt("LH-20261129-001", "KH0412", at(29, 10))])           # bắt đầu đúng lúc NOW
    out = svc.set_outcome("LH-20261129-001", status)
    assert out["status"] == status and conn.updates == [(status, "LH-20261129-001")]
    assert conn.rows["LH-20261129-001"]["ics_sequence"] == 0                            # không đụng thứ gì khác


def test_one_minute_before_the_start_is_too_early():
    svc, conn = make_service([appt("LH-20261129-001", "KH0412", at(29, 10, 1))])
    with pytest.raises(BookingError) as e:
        svc.set_outcome("LH-20261129-001", "completed")
    assert e.value.code == "TOO_EARLY" and conn.updates == []


@pytest.mark.parametrize("status", ["completed", "no_show"])
def test_setting_the_same_outcome_again_is_idempotent(status):
    svc, conn = make_service([appt("LH-20261129-001", "KH0412", at(29, 9), status=status)])
    assert svc.set_outcome("LH-20261129-001", status)["status"] == status
    assert conn.updates == []


def test_same_outcome_is_idempotent_even_with_a_clock_before_the_start():
    svc, conn = make_service([appt("LH-20261129-001", "KH0412", at(29, 9), status="completed")], now=at(29, 8))
    assert svc.set_outcome("LH-20261129-001", "completed")["status"] == "completed" and conn.updates == []


@pytest.mark.parametrize(("current", "wanted"), [
    ("cancelled", "completed"), ("cancelled", "no_show"), ("completed", "no_show"), ("no_show", "completed")])
def test_final_statuses_cannot_change(current, wanted):
    svc, conn = make_service([appt("LH-20261129-001", "KH0412", at(29, 9), status=current)])
    with pytest.raises(BookingError) as e:
        svc.set_outcome("LH-20261129-001", wanted)
    assert e.value.code == "INVALID_STATUS" and conn.updates == []


def test_invalid_status_wins_over_too_early():
    svc, _ = make_service([appt("LH-20261130-001", "KH0412", at(30, 9), status="cancelled")])
    with pytest.raises(BookingError) as e:
        svc.set_outcome("LH-20261130-001", "completed")
    assert e.value.code == "INVALID_STATUS"


@pytest.mark.parametrize("status", ["cancelled", "confirmed", ""])
def test_only_the_two_outcomes_are_allowed(status):
    svc, conn = make_service([appt("LH-20261129-001", "KH0412", at(29, 9))])
    with pytest.raises(BookingError) as e:
        svc.set_outcome("LH-20261129-001", status)
    assert e.value.code == "BAD_STATUS" and conn.updates == []


# mã lịch hẹn LH- (Task B)
def _code(rows, day=date(2026, 11, 29), skip=0):
    svc, conn = make_service(rows)
    return svc._next_code(conn, day, skip)


def test_new_codes_use_the_lh_prefix():
    assert booking_service.CODE_PREFIX == "LH"
    assert _code([]) == "LH-20261129-001"


def test_numbers_continue_after_legacy_lb_codes_of_the_same_day():
    assert _code([appt("LB-20261129-001", "KH0412", at(29, 9))]) == "LH-20261129-002"
    mixed = [appt("LB-20261129-001", "KH0412", at(29, 9)), appt("LH-20261129-002", "KH0018", at(29, 11), status="cancelled")]
    assert _code(mixed) == "LH-20261129-003"


def test_numbers_follow_the_highest_code_not_the_row_count():
    """Mã ghi lẻ ngoài service để lại khoảng trống (001, 005): số mới là 006, không cấp lại 003 — với tiền tố nào cũng vậy."""
    rows = [appt("LB-20261129-001", "KH0412", at(29, 9)), appt("LB-20261129-005", "KH0018", at(29, 11))]
    assert _code(rows) == "LH-20261129-006"
    assert _code(rows, skip=1) == "LH-20261129-007"                     # va chạm UNIQUE -> thử số kế tiếp


def test_other_days_and_other_prefixes_do_not_count():
    rows = [appt("LB-20261128-007", "KH0412", at(28, 9)), appt("LH-20261130-004", "KH0412", at(30, 9)),
            appt("XX-20261129-009", "KH0412", at(29, 9))]
    assert _code(rows) == "LH-20261129-001"


@pytest.mark.parametrize(("value", "ok"), [
    ("LH-20261129-001", True), ("LB-20261129-001", True), ("LH-20261129-1000", True),
    ("LX-20261129-001", False), ("LB-2026112-001", False), ("lh-20261129-001", False), ("LH-20261129-01", False),
    ("LB000123", False), ("LH-٢٠٢٦١١٢٩-001", False)])
def test_appointment_id_pattern_accepts_both_prefixes(value, ok):
    assert bool(APPOINTMENT_ID_RE.match(value)) is ok
