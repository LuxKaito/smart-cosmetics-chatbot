"""Client HTTP tới lịch hẹn của cửa hàng (BFF `/internal/booking/*`): đường gọi, header token, khuôn `{success, data}`, lỗi có
mã, và luật thử lại (GET thử lại lỗi mạng; POST / PATCH chỉ thử lại khi chưa gửi được, không bao giờ gửi lại khi đã có phản hồi).
Dùng httpx.MockTransport — không gọi mạng thật."""
from __future__ import annotations

import json

import httpx
import pytest

from chatbot.booking.shop_client import BookingClient, ShopApiError, ShopUnavailable

BASE = "http://bff:3300/api/v1"
TOKEN = "tok.en.value"
APPT = {"code": "LH-20261202-001", "serviceCode": "soi_da", "serviceName": "Soi da", "durationMinutes": 30,
        "startsAt": "2026-12-02T11:00:00+07:00", "endsAt": "2026-12-02T11:30:00+07:00", "status": "confirmed", "note": None,
        "customerEmail": "a@example.test", "canReschedule": True, "canCancel": True}


def ok(data, status=200):
    return httpx.Response(status, json={"success": True, "message": "OK", "data": data, "statusCode": status})


def fail(status, code, details=None):
    return httpx.Response(status, json={"success": False, "message": "lỗi", "data": {"code": code, "details": details or {}},
                                        "statusCode": status})


class Recorder:
    """Handler giả: trả lần lượt `answers` (Exception thì ném), ghi lại mọi request."""

    def __init__(self, *answers):
        self.answers, self.requests = list(answers), []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return httpx.Response(answer.status_code, content=answer.content, headers=answer.headers)     # bản mới cho mỗi lần


def make(*answers) -> tuple[BookingClient, Recorder]:
    rec = Recorder(*answers)
    return BookingClient(BASE, transport=httpx.MockTransport(rec), sleep=lambda s: None), rec


def test_customer_calls_go_to_the_internal_routes_with_the_forwarded_token():
    client, rec = make(ok({"items": [APPT]}))
    assert client.my(TOKEN) == [APPT]
    req = rec.requests[0]
    assert str(req.url) == f"{BASE}/internal/booking/my" and req.headers["authorization"] == f"Bearer {TOKEN}"


def test_write_bodies_match_the_contract():
    client, rec = make(ok(APPT, 201))
    client.create(TOKEN, "soi_da", "2026-12-02T11:00:00+07:00", "da dầu")
    client.reschedule(TOKEN, "LH-20261202-001", "2026-12-02T13:00:00+07:00")
    client.cancel(TOKEN, "LH-20261202-001", "Khách huỷ qua trợ lý AI")
    client.get(TOKEN, "LH-20261202-001")
    seen = [(r.method, r.url.path, json.loads(r.content) if r.content else None) for r in rec.requests]
    assert seen == [
        ("POST", "/api/v1/internal/booking/create", {"serviceCode": "soi_da", "startsAt": "2026-12-02T11:00:00+07:00", "note": "da dầu"}),
        ("PATCH", "/api/v1/internal/booking/reschedule/LH-20261202-001", {"startsAt": "2026-12-02T13:00:00+07:00"}),
        ("PATCH", "/api/v1/internal/booking/cancel/LH-20261202-001", {"reason": "Khách huỷ qua trợ lý AI"}),
        ("GET", "/api/v1/internal/booking/get/LH-20261202-001", None),
    ]
    client.create(TOKEN, "soi_da", "2026-12-02T11:00:00+07:00")               # không có ghi chú: không gửi trường note
    assert json.loads(rec.requests[-1].content) == {"serviceCode": "soi_da", "startsAt": "2026-12-02T11:00:00+07:00"}


def test_without_a_token_only_the_public_read_routes_are_used():
    client, rec = make(ok({"date": "2026-12-02", "service": {"code": "soi_da"}, "slots": []}))
    client.slots("soi_da", "2026-12-02")
    client.services()
    assert [r.url.path for r in rec.requests] == ["/api/v1/appointments/slots", "/api/v1/appointments/services"]
    assert dict(rec.requests[0].url.params) == {"service": "soi_da", "date": "2026-12-02"}
    assert all("authorization" not in r.headers for r in rec.requests)
    client.slots("soi_da", "2026-12-02", token=TOKEN)
    assert rec.requests[-1].url.path == "/api/v1/internal/booking/slots"


def test_a_coded_error_carries_the_code_and_the_booking_reason():
    client, _ = make(fail(409, "SLOT_UNAVAILABLE", {"reason": "SLOT_TAKEN"}))
    with pytest.raises(ShopApiError) as caught:
        client.create(TOKEN, "soi_da", "2026-12-02T11:00:00+07:00")
    err = caught.value
    assert (err.status, err.code, err.reason) == (409, "SLOT_UNAVAILABLE", "SLOT_TAKEN")
    assert TOKEN not in str(err)

    client, _ = make(fail(422, "BOOKING_LIMIT_REACHED", {"reason": "TOO_MANY", "maxActivePerCustomer": 2}))
    with pytest.raises(ShopApiError) as caught:
        client.create(TOKEN, "soi_da", "2026-12-02T11:00:00+07:00")
    assert caught.value.details["maxActivePerCustomer"] == 2


def test_reads_retry_a_network_error_once():
    client, rec = make(httpx.ReadTimeout("chậm"), ok({"items": []}))
    assert client.my(TOKEN) == [] and len(rec.requests) == 2


def test_a_write_is_resent_only_when_it_never_left():
    client, rec = make(httpx.ConnectError("bff tắt"), ok(APPT, 201))
    assert client.create(TOKEN, "soi_da", "2026-12-02T11:00:00+07:00")["code"] == APPT["code"] and len(rec.requests) == 2

    client, rec = make(httpx.ReadTimeout("đã gửi, chờ quá lâu"))
    with pytest.raises(ShopUnavailable) as caught:
        client.cancel(TOKEN, "LH-20261202-001", "Khách huỷ qua trợ lý AI")
    assert caught.value.maybe_written is True and len(rec.requests) == 1    # không gửi lại: có thể đã huỷ rồi

    client, rec = make(httpx.ConnectError("bff tắt"))
    with pytest.raises(ShopUnavailable) as caught:
        client.create(TOKEN, "soi_da", "2026-12-02T11:00:00+07:00")
    assert caught.value.maybe_written is False and len(rec.requests) == 2   # chưa từng tới BFF: chắc chắn chưa ghi


def test_a_write_is_never_resent_after_a_response():
    client, rec = make(httpx.Response(502, text="Bad Gateway"))
    with pytest.raises(ShopUnavailable) as caught:
        client.create(TOKEN, "soi_da", "2026-12-02T11:00:00+07:00")
    assert len(rec.requests) == 1 and caught.value.maybe_written is True
    client, rec = make(fail(503, "SETTINGS_UNAVAILABLE"))
    with pytest.raises(ShopApiError):
        client.create(TOKEN, "soi_da", "2026-12-02T11:00:00+07:00")
    assert len(rec.requests) == 1


def test_an_unauthorised_token_is_a_coded_401():
    client, _ = make(fail(401, "INVALID_TOKEN"))
    with pytest.raises(ShopApiError) as caught:
        client.my("guest-token")
    assert (caught.value.status, caught.value.code) == (401, "INVALID_TOKEN")
