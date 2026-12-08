"""Tool của MCP server đặt lịch: gọi lịch hẹn của cửa hàng (client giả) rồi trả đúng dạng agent đã quen đọc, không lộ dữ liệu liên
hệ của khách, và đổi lỗi của BFF sang mã + câu tiếng Việt cũ (PAST, TOO_SOON, SLOT_TAKEN, TOO_MANY, NOT_ACTIVE…).
Không gọi mạng."""
from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from chatbot.agent.tools import _shared
from chatbot.booking import views
from chatbot.booking.shop_client import ShopApiError, ShopUnavailable
from chatbot.core.config import get_settings
from chatbot.mcp_servers.booking import server

TZ = get_settings().booking.tz
TOKEN = "tok.en.value"
DAY = (datetime.now(TZ) + timedelta(days=3)).date()
CODE = f"LH-{DAY:%Y%m%d}-001"


def at(hour: int, minute: int = 0) -> str:
    return datetime(DAY.year, DAY.month, DAY.day, hour, minute, tzinfo=TZ).isoformat(timespec="seconds")


def dto(start_hour=11, *, status="confirmed", email="kh@example.test", code=CODE, minutes=30) -> dict:
    start = datetime(DAY.year, DAY.month, DAY.day, start_hour, tzinfo=TZ)
    return {"code": code, "serviceCode": "soi_da", "serviceName": "Soi da & tư vấn chăm sóc da 1:1", "durationMinutes": minutes,
            "startsAt": start.isoformat(), "endsAt": (start + timedelta(minutes=minutes)).isoformat(), "status": status,
            "note": "da dầu", "cancelReason": None, "cancelledBy": None, "source": "chatbot", "customerName": "Nguyễn Văn A",
            "customerEmail": email, "customerPhone": "0900000000", "createdAt": start.isoformat(),
            "canReschedule": status == "confirmed", "canCancel": status == "confirmed"}


class FakeClient:
    def __init__(self, **answers):
        self.answers, self.calls = answers, []

    def _answer(self, name, *args):
        self.calls.append((name, *args))
        answer = self.answers[name]
        if isinstance(answer, Exception):
            raise answer
        return answer(*args) if callable(answer) else answer

    def slots(self, service, date, token=None):
        return self._answer("slots", service, date, token)

    def create(self, token, service_code, starts_at, note=""):
        return self._answer("create", token, service_code, starts_at, note)

    def my(self, token):
        return self._answer("my", token)

    def get(self, token, code):
        return self._answer("get", token, code)

    def reschedule(self, token, code, starts_at):
        return self._answer("reschedule", token, code, starts_at)

    def cancel(self, token, code, reason):
        return self._answer("cancel", token, code, reason)


@pytest.fixture()
def use(monkeypatch):
    def install(**answers) -> FakeClient:
        fake = FakeClient(**answers)
        monkeypatch.setattr(server, "_client", lambda: fake)
        return fake
    return install


def _slots(*hours_free):
    """Mọi khung 30 phút 09:00–19:30; giờ trong `hours_free` còn chỗ."""
    out = []
    for i in range(22):
        start = datetime(DAY.year, DAY.month, DAY.day, 9, tzinfo=TZ) + timedelta(minutes=30 * i)
        out.append({"startsAt": start.isoformat(), "endsAt": (start + timedelta(minutes=30)).isoformat(),
                    "available": start.hour in hours_free})
    return {"date": DAY.isoformat(), "service": {"code": "soi_da", "name": "Soi da & tư vấn chăm sóc da 1:1", "minutes": 30}, "slots": out}


def test_free_slots_keep_the_old_shape_filtered_by_part_of_day_and_spread_over_the_day(use):
    fake = use(slots=_slots(*range(9, 20)))
    out = json.loads(server.find_consultation_slots("soi_da", DAY.isoformat(), "", TOKEN))
    assert out["service"] == "Soi da & tư vấn chăm sóc da 1:1" and out["minutes"] == 30 and out["total_free"] == 22
    assert len(out["slots"]) == 6 and out["slots"][0] == {"start": f"{DAY.isoformat()}T09:00+07:00", "label": "09:00–09:30"}
    assert out["slots"][-1]["label"] == "19:30–20:00" and out["date_label"].endswith(f"{DAY:%d/%m/%Y}")
    assert fake.calls[0] == ("slots", "soi_da", DAY.isoformat(), TOKEN)
    evening = json.loads(server.find_consultation_slots("soi_da", DAY.isoformat(), "toi"))
    assert all(s["start"][11:13] >= "17" for s in evening["slots"]) and fake.calls[-1][-1] is None   # không token: giờ công khai
    use(slots=_slots())
    assert json.loads(server.find_consultation_slots("soi_da", DAY.isoformat(), "", TOKEN))["hint"]


def test_a_past_or_too_far_day_is_refused_before_asking_the_shop(use):
    fake = use(slots=_slots(10))
    with pytest.raises(ToolError, match=r"^\[PAST\]"):
        server.find_consultation_slots("soi_da", (datetime.now(TZ) - timedelta(days=1)).date().isoformat(), "", TOKEN)
    with pytest.raises(ToolError, match=r"^\[TOO_FAR\] Chỉ nhận đặt lịch trong 14 ngày tới"):
        server.find_consultation_slots("soi_da", (datetime.now(TZ) + timedelta(days=30)).date().isoformat(), "", TOKEN)
    with pytest.raises(ToolError, match=r"^\[BAD_DATE\]"):
        server.find_consultation_slots("soi_da", "thứ bảy", "", TOKEN)
    assert fake.calls == []


def test_booking_forwards_the_token_and_hides_the_customers_contact_data(use):
    fake = use(create=dto())
    out = json.loads(server.book_consultation(TOKEN, "soi_da", f"{DAY.isoformat()}T11:00+07:00", " da dầu "))
    assert fake.calls == [("create", TOKEN, "soi_da", at(11), "da dầu")]        # ISO có giây + múi giờ như BFF đòi
    appt = out["appointment"]
    assert appt["appointment_id"] == CODE and appt["status"] == "confirmed" and appt["minutes"] == 30
    assert appt["when"].endswith(f"{DAY:%d/%m/%Y} · 11:00–11:30") and appt["location"].startswith("LuxBerry Beauty — 225")
    assert out["notification"] == {"email": "queued"}
    text = json.dumps(out, ensure_ascii=False)
    assert "kh@example.test" not in text and "0900000000" not in text and "Nguyễn Văn A" not in text and TOKEN not in text
    use(create=dto(email=None))
    assert json.loads(server.book_consultation(TOKEN, "soi_da", f"{DAY.isoformat()}T11:00"))["notification"]["email"] == "no_email_on_file"


def test_booking_the_same_service_and_time_again_says_it_already_exists(use):
    use(create={**dto(), "alreadyBooked": True})
    out = json.loads(server.book_consultation(TOKEN, "soi_da", f"{DAY.isoformat()}T11:00+07:00"))
    assert out["appointment"]["appointment_id"] == CODE and out["appointment"]["already_booked"] is True
    assert out["notification"] == {"email": "not_sent"}
    use(create={**dto(), "alreadyBooked": False})
    fresh = json.loads(server.book_consultation(TOKEN, "soi_da", f"{DAY.isoformat()}T11:00+07:00"))
    assert "already_booked" not in fresh["appointment"] and fresh["notification"] == {"email": "queued"}


def test_a_start_without_a_zone_is_read_as_vietnam_time(use):
    fake = use(create=dto())
    server.book_consultation(TOKEN, "soi_da", f"{DAY.isoformat()}T11:00")
    assert fake.calls[0][3] == at(11)
    with pytest.raises(ToolError, match=r"^\[BAD_TIME\]"):
        server.book_consultation(TOKEN, "soi_da", "chiều mai")


def test_my_list_shows_only_upcoming_confirmed_appointments_in_time_order(use):
    past = dict(dto(9, code=f"LH-{DAY:%Y%m%d}-009"), startsAt="2020-01-01T09:00:00+07:00", endsAt="2020-01-01T09:30:00+07:00")
    use(my=[dto(15, code=f"LH-{DAY:%Y%m%d}-002"), dto(10, status="cancelled", code=f"LH-{DAY:%Y%m%d}-003"), dto(11), past])
    items = json.loads(server.list_my_consultations(TOKEN))["appointments"]
    assert [a["appointment_id"] for a in items] == [CODE, f"LH-{DAY:%Y%m%d}-002"]
    assert items[0]["can_cancel"] is True and "customerEmail" not in json.dumps(items)


def test_reschedule_reports_the_previous_time(use):
    fake = use(get=dto(11), reschedule=dto(13))
    appt = json.loads(server.reschedule_consultation(TOKEN, CODE.lower(), f"{DAY.isoformat()}T13:00+07:00"))["appointment"]
    assert appt["changed"] is True and appt["previous_when"].endswith("11:00–11:30") and appt["when"].endswith("13:00–13:30")
    assert fake.calls[-1] == ("reschedule", TOKEN, CODE, at(13))
    use(get=dto(11), reschedule=dto(11))
    assert json.loads(server.reschedule_consultation(TOKEN, CODE, f"{DAY.isoformat()}T11:00"))["appointment"]["changed"] is False


@pytest.mark.parametrize("given, sent", [("", views.DEFAULT_CANCEL_REASON), ("  ", views.DEFAULT_CANCEL_REASON),
                                          ("ok", views.DEFAULT_CANCEL_REASON), ("bận   việc đột xuất", "bận việc đột xuất"),
                                          ("x" * 400, "x" * 300)])
def test_cancel_always_sends_a_reason_of_three_to_three_hundred_characters(use, given, sent):
    fake = use(cancel=dto(status="cancelled"))
    out = json.loads(server.cancel_consultation(TOKEN, CODE, given))
    assert fake.calls == [("cancel", TOKEN, CODE, sent)] and out["appointment"]["status"] == "cancelled"


@pytest.mark.parametrize("error, code, words", [
    (ShopApiError(422, "BOOKING_TOO_LATE", "PAST", {"reason": "PAST"}), "PAST", "đã qua"),
    (ShopApiError(422, "BOOKING_TOO_LATE", "TOO_SOON", {"reason": "TOO_SOON", "leadMinutes": 120}), "TOO_SOON", "ít nhất 2 giờ"),
    (ShopApiError(422, "BOOKING_TOO_LATE", "TOO_LATE", {"reason": "TOO_LATE", "leadMinutes": 180}), "TOO_LATE", "19006750"),
    (ShopApiError(422, "SLOT_UNAVAILABLE", "TOO_FAR", {"reason": "TOO_FAR", "maxDaysAhead": 14}), "TOO_FAR", "14 ngày"),
    (ShopApiError(422, "SLOT_UNAVAILABLE", "OUTSIDE_HOURS", {"reason": "OUTSIDE_HOURS"}), "OUTSIDE_HOURS", "09:00–20:00"),
    (ShopApiError(409, "SLOT_UNAVAILABLE", "SLOT_TAKEN", {"reason": "SLOT_TAKEN"}), "SLOT_TAKEN", "find_consultation_slots"),
    (ShopApiError(409, "SLOT_UNAVAILABLE", "OVERLAP_SELF", {"reason": "OVERLAP_SELF"}), "OVERLAP_SELF", "list_my_consultations"),
    (ShopApiError(422, "BOOKING_LIMIT_REACHED", "TOO_MANY", {"reason": "TOO_MANY", "maxActivePerCustomer": 2}), "TOO_MANY", "tối đa 2"),
    (ShopApiError(409, "INVALID_APPOINTMENT_STATUS", "NOT_ACTIVE", {"reason": "NOT_ACTIVE", "status": "cancelled"}), "NOT_ACTIVE", "đã huỷ"),
    (ShopApiError(404, "SERVICE_NOT_FOUND"), "UNKNOWN_SERVICE", "tu_van_routine"),
    (ShopApiError(404, "APPOINTMENT_NOT_FOUND"), "NOT_FOUND", "list_my_consultations"),
    (ShopApiError(503, "SETTINGS_UNAVAILABLE"), "SETTINGS_UNAVAILABLE", "giờ nhận lịch"),
    (ShopApiError(401, "INVALID_TOKEN"), "LOGIN_REQUIRED", "đăng nhập lại"),
    (ShopUnavailable("ConnectError"), "SHOP_UNAVAILABLE", "thử lại"),
])
def test_shop_errors_keep_the_old_codes_and_tell_the_agent_what_to_do(use, error, code, words):
    use(create=error)
    with pytest.raises(ToolError) as caught:
        server.book_consultation(TOKEN, "soi_da", f"{DAY.isoformat()}T11:00")
    text = str(caught.value)
    assert text.startswith(f"[{code}] ") and words in text and TOKEN not in text


def test_a_write_that_may_have_reached_the_shop_is_reported_as_unknown(use):
    use(create=ShopUnavailable("ReadTimeout", maybe_written=True), cancel=ShopApiError(500, "INTERNAL_ERROR"))
    with pytest.raises(ToolError, match=r"^\[WRITE_UNKNOWN\]"):
        server.book_consultation(TOKEN, "soi_da", f"{DAY.isoformat()}T11:00")
    with pytest.raises(ToolError, match=r"^\[WRITE_UNKNOWN\]"):
        server.cancel_consultation(TOKEN, CODE)


def test_a_customer_tool_without_a_token_asks_to_log_in_again_and_calls_nothing(use):
    fake = use(my=[], create=dto())
    for call in (lambda: server.list_my_consultations(""), lambda: server.book_consultation("", "soi_da", f"{DAY.isoformat()}T11:00")):
        with pytest.raises(ToolError, match=r"^\[LOGIN_REQUIRED\]"):
            call()
    assert fake.calls == []
    with pytest.raises(ToolError, match=r"^\[NOT_FOUND\]"):
        server.cancel_consultation(TOKEN, "DH000123")


def test_a_write_tool_that_gets_no_answer_does_not_claim_nothing_happened(monkeypatch):
    class Dead:
        def call(self, tool, args):
            raise TimeoutError()

    monkeypatch.setattr(_shared, "client", lambda name: Dead())
    read = _shared._mcp("booking", "list_my_consultations", {"customer_token": TOKEN})
    write = _shared._mcp("booking", "book_consultation", {"customer_token": TOKEN}, write=True)
    assert read.startswith("LỖI HỆ THỐNG (TimeoutError)") and "chưa thực hiện được" in read
    assert write.startswith("LỖI HỆ THỐNG (TimeoutError)") and "KHÔNG RÕ" in write and "list_my_consultations" in write
    assert "chưa thực hiện được" not in write


def test_an_unknown_write_from_the_server_is_not_read_as_a_refusal(monkeypatch):
    from chatbot.mcp.client import McpToolError

    class Unsure:
        def call(self, tool, args):
            raise McpToolError("[WRITE_UNKNOWN] Mất kết nối với cửa hàng giữa chừng.")

    monkeypatch.setattr(_shared, "client", lambda name: Unsure())
    out = _shared._mcp("booking", "cancel_consultation", {}, write=True)
    assert "KHÔNG RÕ" in out and not out.startswith("KHÔNG THỰC HIỆN ĐƯỢC")


# lớp tool của agent: token đi từ runtime context vào tham số MCP, không có trong schema LLM thấy
def _runtime(customer_id=None, token=None):
    from types import SimpleNamespace

    from chatbot.agent.context import CustomerContext
    return SimpleNamespace(context=CustomerContext(customer_id=customer_id, customer_token=token), state={})


def test_agent_tools_forward_the_request_token_and_never_show_it_to_the_model(monkeypatch):
    from chatbot.agent.tools import booking as tools

    sent = []
    monkeypatch.setattr(tools, "_mcp", lambda server_name, name, args, write=False: sent.append((name, args, write)) or "{}")
    tools.book_consultation.func("soi_da", f"{DAY.isoformat()}T11:00", _runtime("KH0001", TOKEN))
    tools.cancel_my_consultation.func(CODE, _runtime("KH0001", TOKEN))
    tools.find_consultation_slots.func("soi_da", DAY.isoformat(), _runtime())
    assert sent[0] == ("book_consultation", {"customer_token": TOKEN, "service_code": "soi_da",
                                             "start": f"{DAY.isoformat()}T11:00", "note": ""}, True)
    assert sent[1][1] == {"customer_token": TOKEN, "appointment_id": CODE, "reason": ""} and sent[1][2] is True
    assert sent[2][1]["customer_token"] == ""                                 # khách vãng lai: xem giờ công khai
    for t in tools.BOOKING_TOOLS:
        assert "customer_token" not in t.args and "runtime" not in t.args, t.name


def test_agent_tools_refuse_without_login_or_without_a_token(monkeypatch):
    from chatbot.agent.context import CustomerContext
    from chatbot.agent.tools import booking as tools

    monkeypatch.setattr(tools, "_mcp", lambda *a, **k: pytest.fail("không được gọi MCP"))
    assert tools.list_my_consultations.func(_runtime()) == _shared.NEED_LOGIN
    assert tools.list_my_consultations.func(_runtime("KH0001")) == views.SESSION_EXPIRED
    assert TOKEN not in repr(CustomerContext(customer_id="KH0001", customer_token=TOKEN))
