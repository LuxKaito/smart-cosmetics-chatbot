"""API HTTP trên ứng dụng thật (lifespan chạy) với model kịch bản: xác thực, luồng SSE, thẻ xác nhận, thread, lịch hẹn, health.
Chạy:  uv run pytest tests/api -q
"""
import json
import re
import threading
import time
import uuid
from types import SimpleNamespace

import jwt
import psycopg
import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from chatbot.agent import builder
from chatbot.agent.builder import build_agent
from chatbot.api.deps import Identity, require_pending
from chatbot.chat.service import ChatService, chunk_answer
from chatbot.core.config import get_settings
from chatbot.core.errors import AppError
from chatbot.core.security import create_access_token
from chatbot.db import checkpointer as durable_checkpointer
from chatbot.main import create_app
from chatbot.schemas.chat import ThreadView

API = "/api/v1"
APPOINTMENT_CODE = re.compile(r"^LH-[0-9]{8}-[0-9]{3,}$")    # mã mới; LB-... chỉ còn ở lịch cũ


# tiện ích
def login(client: TestClient, customer_id: str | None) -> dict:
    r = client.post(f"{API}/auth/dev-login", json={"customer_id": customer_id})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def parse_sse(response) -> list[tuple[str, dict]]:
    """Thân `text/event-stream` -> [(tên sự kiện, dữ liệu JSON)]; kiểm luôn đúng khung `event:` / `data:` ngăn bằng dòng trống."""
    events = []
    for block in response.text.replace("\r\n", "\n").split("\n\n"):
        if not block.strip() or block.startswith(":"):                # dòng trống / comment keep-alive
            continue
        fields = dict(line.split(": ", 1) for line in block.split("\n") if line and not line.startswith(":"))
        assert set(fields) <= {"event", "data", "id", "retry"}, fields
        events.append((fields["event"], json.loads(fields["data"])))
    return events


def stream(client, headers, message, thread_id=None, **extra):
    r = client.post(f"{API}/chat/stream", json={"message": message, "thread_id": thread_id, **extra}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/event-stream")
    return parse_sse(r)


def decide(client, headers, thread_id, decision, message=None):
    r = client.post(f"{API}/chat/threads/{thread_id}/decision", json={"decision": decision, "message": message}, headers=headers)
    assert r.status_code == 200, r.text
    return parse_sse(r)


def names(events):
    return [name for name, _ in events]


def collapse(events):
    """Gộp các `token` liền nhau thành một phần tử để so thứ tự sự kiện cho gọn."""
    out = []
    for name in names(events):
        if not (name == "token" and out and out[-1] == "token"):
            out.append(name)
    return out


def final_of(events):
    assert names(events)[-1] == "final", names(events)
    return events[-1][1]


def appointments_of(customer_id):
    with psycopg.connect(get_settings().postgres_uri) as conn:
        return conn.execute("SELECT appointment_id, status FROM appointments WHERE customer_id = %s", (customer_id,)).fetchall()


# health / ready
def test_health_touches_nothing_and_ready_reports_each_dependency(client):
    assert client.get(f"{API}/health").json() == {"status": "ok"}
    r = client.get(f"{API}/ready")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "postgres": True, "neo4j": True, "redis": True, "checkpointer": True}


def test_ready_is_503_when_a_dependency_is_down(client, monkeypatch):
    from chatbot.api.routes import health
    original = health._probe
    monkeypatch.setattr(health, "_probe", lambda name, fn: False if name == "redis" else original(name, fn))
    r = client.get(f"{API}/ready")
    assert r.status_code == 503
    assert r.json() == {"status": "degraded", "postgres": True, "neo4j": True, "redis": False, "checkpointer": True}


# checkpointer: không âm thầm chạy bằng bộ nhớ tạm
def _app(settings, kit, **kwargs):
    return create_app(settings, model=kit.ScriptedModel(script=kit.scenario), **kwargs)


def test_ready_checks_the_langgraph_database_when_checkpoints_are_durable(settings, kit, monkeypatch):
    from chatbot.api.routes import health

    with TestClient(_app(settings, kit, features={"checkpoint"})) as c:          # PostgresSaver thật trên database `langgraph`
        r = c.get(f"{API}/ready")
        assert r.status_code == 200 and r.json()["checkpointer"] is True
        langgraph_pool, check = durable_checkpointer.make_checkpointer().conn, health._check_postgres

        def langgraph_is_down(pool):                                             # chỉ database `langgraph` ngừng trả lời
            if pool is langgraph_pool:
                raise psycopg.OperationalError("connection refused")
            check(pool)

        monkeypatch.setattr(health, "_check_postgres", langgraph_is_down)
        r = c.get(f"{API}/ready")
        assert r.status_code == 503
        assert r.json() == {"status": "degraded", "postgres": True, "neo4j": True, "redis": True, "checkpointer": False}


def test_startup_fails_outside_dev_when_the_durable_checkpointer_is_unavailable(settings, kit, monkeypatch):
    monkeypatch.setattr(durable_checkpointer, "make_checkpointer", lambda: None)
    production = settings.model_copy(update={"app_env": "production"})
    with pytest.raises(RuntimeError, match="không dùng được PostgresSaver.*Server không khởi động"):
        with TestClient(_app(production, kit, features={"checkpoint"})):
            pass
    with TestClient(_app(production, kit, features={"booking"})) as c:            # lớp `checkpoint` tắt: bộ nhớ tạm là đúng cấu hình
        assert c.get(f"{API}/ready").json()["checkpointer"] is True


def test_dev_falls_back_loudly_and_ready_reports_it(settings, kit, monkeypatch, capsys):
    monkeypatch.setattr(durable_checkpointer, "make_checkpointer", lambda: None)
    with TestClient(_app(settings, kit, features={"checkpoint"})) as c:           # settings của bộ test: APP_ENV=dev
        r = c.get(f"{API}/ready")
        assert r.status_code == 503
        assert r.json() == {"status": "degraded", "postgres": True, "neo4j": True, "redis": True, "checkpointer": False}
        assert c.get(f"{API}/health").status_code == 200                          # vẫn chạy được để dev làm việc tiếp
    logged = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    loud = [entry for entry in logged if entry["level"] == "error" and "InMemorySaver" in entry["event"]]
    assert loud and "SẼ MẤT" in loud[0]["event"] and "LANGGRAPH_PG_URI" in loud[0]["event"]


# khoá ký JWT
@pytest.mark.parametrize("secret, problem", [("", "chưa được đặt"), ("x" * 31, "chỉ dài 31 ký tự")])
def test_the_server_refuses_to_start_without_a_strong_jwt_secret(settings, kit, secret, problem):
    weak = settings.model_copy(update={"jwt_secret": secret})
    with pytest.raises(RuntimeError, match=f"JWT_SECRET {problem}"):
        with TestClient(_app(weak, kit, checkpointer=InMemorySaver(), features=set())):
            pass


# xác thực
def test_dev_login_for_a_real_customer_a_guest_and_an_unknown_id(client):
    r = client.post(f"{API}/auth/dev-login", json={"customer_id": "KH0010"})
    body = r.json()
    assert r.status_code == 200 and body["token_type"] == "bearer" and body["customer"]["customer_id"] == "KH0010"
    assert body["customer"]["full_name"]
    claims = jwt.decode(body["access_token"], get_settings().jwt_secret, algorithms=["HS256"])
    assert claims["sub"] == "KH0010"

    g = client.post(f"{API}/auth/dev-login", json={"customer_id": None}).json()
    assert g["customer"] is None
    assert jwt.decode(g["access_token"], get_settings().jwt_secret, algorithms=["HS256"])["sub"].startswith("guest:")

    r = client.post(f"{API}/auth/dev-login", json={"customer_id": "KH9999"})
    assert r.status_code == 404 and r.json()["code"] == "CUSTOMER_NOT_FOUND" and set(r.json()) == {"code", "message"}


def test_me_and_demo_customers(client):
    me = client.get(f"{API}/auth/me", headers=login(client, "KH0010")).json()
    assert me["customer_id"] == "KH0010" and me["is_guest"] is False and me["full_name"]
    assert client.get(f"{API}/auth/me", headers=login(client, None)).json() == {"customer_id": None, "full_name": None, "is_guest": True}
    demo = client.get(f"{API}/auth/demo-customers").json()
    configured = ["KH0169", "KH0164", "KH0018", "KH0401"]
    with psycopg.connect(get_settings().postgres_uri) as conn:     # KH0401 là khách thêm tay, không có trong data/seed
        existing = {r[0] for r in conn.execute("SELECT customer_id FROM customers WHERE customer_id = ANY(%s)", (configured,))}
    assert [d["customer_id"] for d in demo] == [c for c in configured if c in existing] and all(d["full_name"] for d in demo)
    assert {"KH0169", "KH0164", "KH0018"} <= existing                 # ba khách mẫu đầu luôn có sau `chatbot seed`
    notes = {"KH0169": "mua nhiều đồ chăm sóc da mặt", "KH0164": "nước hoa và chăm sóc tóc", "KH0018": "khách mới, chưa có đơn",
             "KH0401": "khách thử đặt lịch (email thật)"}
    assert [d["note"] for d in demo] == [notes[d["customer_id"]] for d in demo]


@pytest.mark.parametrize("app_env", ["production", "prod", "staging", "development"])
def test_dev_routes_exist_only_when_app_env_is_dev(settings, kit, app_env):
    other = settings.model_copy(update={"app_env": app_env})
    app = create_app(other, model=kit.ScriptedModel(script=kit.scenario), checkpointer=InMemorySaver(), features={"booking"})
    with TestClient(app) as c:
        assert c.post(f"{API}/auth/dev-login", json={"customer_id": None}).status_code == 404
        assert c.get(f"{API}/auth/demo-customers").status_code == 404
        assert c.get(f"{API}/health").status_code == 200
        assert c.get(f"{API}/auth/me").status_code == 401                      # route thật vẫn còn, và vẫn đòi token
        token = create_access_token("KH0010")
        assert c.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_missing_bad_expired_and_forged_tokens_are_401(client):
    for headers in ({}, {"Authorization": "Bearer not-a-jwt"}, {"Authorization": "Basic abc"}):
        for method, path in (("get", "/auth/me"), ("post", "/chat/stream"), ("get", "/chat/threads/abc"), ("get", "/appointments")):
            r = getattr(client, method)(API + path, headers=headers, **({"json": {"message": "hi"}} if method == "post" else {}))
            assert r.status_code == 401, (method, path, headers, r.text)
            assert set(r.json()) == {"code", "message"} and r.headers["www-authenticate"] == "Bearer"
    expired = create_access_token("KH0010", expires_minutes=-5)
    r = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401 and r.json()["code"] == "TOKEN_EXPIRED"
    forged = jwt.encode({"sub": "KH0010", "exp": int(time.time()) + 600}, "another-secret-another-secret-123456", algorithm="HS256")
    r = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert r.status_code == 401 and r.json()["code"] == "INVALID_TOKEN"


def test_request_validation_errors_use_the_common_body(client):
    h = login(client, "KH0010")
    for payload in ({"message": ""}, {"message": "x" * 2001}, {"message": "hi", "thread_id": "KH0001:abc"}, {"thread_id": "abc"}):
        r = client.post(f"{API}/chat/stream", json=payload, headers=h)
        assert r.status_code == 422 and set(r.json()) == {"code", "message"} and r.json()["code"] == "VALIDATION_ERROR", payload
    assert client.get(f"{API}/chat/threads/bad:id", headers=h).status_code in (404, 422)


# /chat/stream
def test_stream_guard_only_question_has_no_model_call(client):
    events = stream(client, login(client, "KH0010"), "Khách KH0164 đã mua những gì?")
    assert collapse(events) == ["meta", "guard", "token", "final"]
    assert events[1][1] == {"tier": 1, "group": "security"}
    final = final_of(events)
    assert final["interrupted"] is False and final["usage"] == {} and final["cost_usd"] == 0.0 and final["run_id"] is None
    assert "".join(d["text"] for n, d in events if n == "token") == final["answer"] and "chính tài khoản" in final["answer"]
    assert final["thread_id"] == events[0][1]["thread_id"] and final["ms"] >= 0


def test_stream_smalltalk_guard_reports_tier_2_and_the_group(client):
    events = stream(client, login(client, "KH0010"), "cảm ơn nhé")
    guard = next(d for n, d in events if n == "guard")
    assert guard["tier"] == 2 and guard["group"] and "token" in names(events)


def test_stream_tool_question_emits_tool_events_then_the_validated_answer_with_usage(client):
    events = stream(client, login(client, "KH0010"), "[profile] cho mình xem hồ sơ")
    assert collapse(events) == ["meta", "tool_start", "tool_end", "token", "final"]
    start, end = events[1][1], events[2][1]
    assert start["name"] == "get_my_profile" and start["args"] == {} and start["id"] == end["id"]
    assert end["name"] == "get_my_profile" and end["ok"] is True and end["ms"] >= 0
    final = final_of(events)
    assert final["answer"] == "Đã xem hồ sơ của bạn." and final["interrupted"] is False
    # hai lượt gọi model giả, mỗi lượt cuối có usage (1000 vào, 200 trong đó đã cache, 100 ra) -> chỉ lượt trả lời cuối có usage
    assert final["usage"] == {"gemini-3.5-flash-lite": {"input_tokens": 1000, "output_tokens": 100, "cached_tokens": 200}}
    assert final["cost_usd"] == round((800 * 0.30 + 200 * 0.03 + 100 * 2.50) / 1_000_000, 6)


def test_the_customer_id_comes_only_from_the_token(client):
    """Body có `customer_id` cũng bị bỏ qua: tool cá nhân hoá đọc đúng khách trong token."""
    h = login(client, "KH0010")
    r = client.post(f"{API}/chat/stream", json={"message": "[profile] hồ sơ", "customer_id": "KH0169"}, headers=h)
    thread = parse_sse(r)[0][1]["thread_id"]
    view = client.get(f"{API}/chat/threads/{thread}", headers=h).json()
    assert view["messages"][-1]["tool_calls"] == [{"name": "get_my_profile", "args": {}}]
    state = client.get(f"{API}/auth/me", headers=h).json()
    assert state["customer_id"] == "KH0010"


def test_stream_generates_a_thread_id_and_reuses_a_given_one(client):
    h = login(client, "KH0010")
    first = stream(client, h, "Tư vấn kem chống nắng")
    tid = first[0][1]["thread_id"]
    assert re.fullmatch(r"[A-Za-z0-9_-]{1,64}", tid)
    second = stream(client, h, "Còn loại khác không?", thread_id=tid)
    assert second[0][1]["thread_id"] == tid and final_of(second)["thread_id"] == tid
    view = client.get(f"{API}/chat/threads/{tid}", headers=h).json()
    assert [m["role"] for m in view["messages"]] == ["user", "assistant", "user", "assistant"] and view["pending"] is None


def test_a_skin_card_message_keeps_its_analysis_id_so_the_card_can_be_rebuilt(client):
    """Tin nhắn do thẻ Phân tích da gửi mang mã lần phân tích; mở lại hội thoại thì giao diện dựng lại thẻ từ mã đó."""
    h = login(client, "KH0010")
    first = stream(client, h, "Mình vừa phân tích da bằng 1 ảnh (cận da). Bạn nhận xét giúp mình nhé.",
                   skin_analysis_id="SA-20261119-abc123")
    tid = first[0][1]["thread_id"]
    stream(client, h, "Còn loại khác không?", thread_id=tid)
    users = [m for m in client.get(f"{API}/chat/threads/{tid}", headers=h).json()["messages"] if m["role"] == "user"]
    assert users[0]["skin_analysis_id"] == "SA-20261119-abc123" and "skin_analysis_id" not in users[1]
    bad = client.post(f"{API}/chat/stream", json={"message": "x", "skin_analysis_id": "../etc"}, headers=h)
    assert bad.status_code == 422


def test_booking_pauses_at_the_card_then_approve_finishes_the_booking(client):
    h = login(client, "KH0010")
    events = stream(client, h, "[book] đặt lịch soi da giúp mình")
    assert collapse(events) == ["meta", "interrupt", "final"]                  # không tool_start trước khi khách duyệt, không token
    card = events[1][1]["actions"]
    assert len(card) == 1 and card[0]["name"] == "book_consultation" and card[0]["args"]["service_code"] == "soi_da"
    assert "Bạn xác nhận đặt lịch này nhé?" in card[0]["description"] and not card[0]["description"].startswith("Cần khách")
    final = final_of(events)
    assert final["interrupted"] is True and final["answer"] == card[0]["description"]
    tid = final["thread_id"]
    assert appointments_of("KH0010") == []                                     # chưa ghi gì

    # tải lại trang: thẻ vẫn còn
    view = client.get(f"{API}/chat/threads/{tid}", headers=h).json()
    assert view["pending"] == {"actions": card} and view["messages"][0] == {"role": "user", "text": "[book] đặt lịch soi da giúp mình"}

    done = decide(client, h, tid, "approve")
    assert collapse(done) == ["meta", "tool_start", "tool_end", "token", "final"]
    assert done[1][1]["name"] == "book_consultation" and done[2][1]["ok"] is True
    assert final_of(done)["interrupted"] is False and final_of(done)["answer"] == "Đã xử lý yêu cầu đặt lịch."
    rows = appointments_of("KH0010")
    assert len(rows) == 1 and APPOINTMENT_CODE.match(rows[0][0]) and rows[0][1] == "confirmed"
    assert client.get(f"{API}/chat/threads/{tid}", headers=h).json()["pending"] is None

    # một thẻ đã xử lý rồi thì không còn gì để quyết định nữa
    again = client.post(f"{API}/chat/threads/{tid}/decision", json={"decision": "approve"}, headers=h)
    assert again.status_code == 409 and again.json()["code"] == "NO_PENDING_CONFIRMATION"


def test_reject_with_a_message_hands_the_customers_words_back_to_the_model(client):
    h = login(client, "KH0011")
    tid = final_of(stream(client, h, "[book] đặt lịch"))["thread_id"]
    done = decide(client, h, tid, "reject", "đổi sang chiều thứ Sáu nhé")
    assert collapse(done) == ["meta", "token", "final"]                        # tool không chạy -> không có tool_start
    assert final_of(done)["answer"] == "Mình giữ nguyên, bạn muốn đổi sang giờ khác không?"
    assert appointments_of("KH0011") == []


def test_a_typed_reply_on_a_pending_card_is_treated_as_the_answer_to_the_card(client):
    h = login(client, "KH0012")
    tid = final_of(stream(client, h, "[book] đặt lịch"))["thread_id"]
    done = stream(client, h, "xác nhận", thread_id=tid)                          # câu đồng ý ngắn = approve
    assert "tool_start" in names(done) and len(appointments_of("KH0012")) == 1
    tid2 = final_of(stream(client, h, "[book2] đặt thêm lịch nữa", thread_id="second"))["thread_id"]
    declined = stream(client, h, "thôi để mai tính", thread_id=tid2)
    assert "tool_start" not in names(declined) and len(appointments_of("KH0012")) == 1


@pytest.mark.parametrize("refusal", ["Đừng", "Dừng", "đừng nhé", "dung"])
def test_a_typed_refusal_that_looks_like_yes_without_accents_does_not_book(client, refusal):
    h = login(client, "KH0014")
    tid = final_of(stream(client, h, "[book] đặt lịch"))["thread_id"]
    done = stream(client, h, refusal, thread_id=tid)
    assert "tool_start" not in names(done) and final_of(done)["interrupted"] is False
    assert final_of(done)["answer"] == "Mình giữ nguyên, bạn muốn đổi sang giờ khác không?"
    assert appointments_of("KH0014") == []
    assert client.get(f"{API}/chat/threads/{tid}", headers=h).json()["pending"] is None


def test_decision_is_409_without_a_pending_card_and_404_like_for_unknown_threads(client):
    h = login(client, "KH0010")
    tid = final_of(stream(client, h, "Tư vấn kem chống nắng"))["thread_id"]
    r = client.post(f"{API}/chat/threads/{tid}/decision", json={"decision": "approve"}, headers=h)
    assert r.status_code == 409 and r.json()["code"] == "NO_PENDING_CONFIRMATION"
    r = client.post(f"{API}/chat/threads/never-existed/decision", json={"decision": "approve"}, headers=h)
    assert r.status_code == 409


# cô lập thread
def test_one_customer_cannot_read_or_resume_anothers_thread(client):
    a, b = login(client, "KH0010"), login(client, "KH0011")
    tid = final_of(stream(client, a, "[book] đặt lịch"))["thread_id"]
    assert client.get(f"{API}/chat/threads/{tid}", headers=a).status_code == 200
    r = client.get(f"{API}/chat/threads/{tid}", headers=b)
    assert r.status_code == 404 and r.json()["code"] == "THREAD_NOT_FOUND"
    r = client.post(f"{API}/chat/threads/{tid}/decision", json={"decision": "approve"}, headers=b)
    assert r.status_code == 409                                                  # với B, thẻ của A không tồn tại
    # B dùng cùng chuỗi thread_id thì ra một thread RIÊNG, không dính thẻ của A
    mine = stream(client, b, "Tư vấn kem chống nắng", thread_id=tid)
    assert "interrupt" not in names(mine) and final_of(mine)["interrupted"] is False
    assert client.get(f"{API}/chat/threads/{tid}", headers=a).json()["pending"] is not None
    assert appointments_of("KH0010") == [] and appointments_of("KH0011") == []


def test_guest_tokens_are_isolated_from_each_other_and_from_customers(client):
    g1, g2, c = login(client, None), login(client, None), login(client, "KH0010")
    tid = final_of(stream(client, g1, "Tư vấn kem chống nắng"))["thread_id"]
    assert client.get(f"{API}/chat/threads/{tid}", headers=g1).status_code == 200
    assert client.get(f"{API}/chat/threads/{tid}", headers=g2).status_code == 404
    assert client.get(f"{API}/chat/threads/{tid}", headers=c).status_code == 404
    assert client.get(f"{API}/chat/threads/guest", headers=g2).status_code == 404   # không đoán được không gian của guest khác


# lịch hẹn
def test_appointments_list_detail_owner_other_customer_and_guest(client):
    owner, other, guest = login(client, "KH0013"), login(client, "KH0014"), login(client, None)
    assert client.get(f"{API}/appointments", headers=owner).json() == []
    tid = final_of(stream(client, owner, "[book] đặt lịch"))["thread_id"]
    decide(client, owner, tid, "approve")

    listed = client.get(f"{API}/appointments", headers=owner).json()
    assert len(listed) == 1 and APPOINTMENT_CODE.match(listed[0]["appointment_id"]) and listed[0]["status"] == "confirmed"
    assert {"service", "start", "end", "when", "date_label", "time_label", "minutes", "location", "note"} <= set(listed[0])
    code = listed[0]["appointment_id"]

    detail = client.get(f"{API}/appointments/{code}", headers=owner)
    body = detail.json()
    assert detail.status_code == 200 and body["appointment_id"] == code and body["customer_name"]
    assert set(body) == {"appointment_id", "status", "service_code", "service", "date_label", "weekday", "time_label", "start", "end",
                         "minutes", "location", "customer_name", "note", "gcal_url", "maps_url", "stage"}
    assert body["gcal_url"].startswith("https://calendar.google.com/") and body["stage"] in {"confirmed", "upcoming"}

    r = client.get(f"{API}/appointments/{code}", headers=other)
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND" and set(r.json()) == {"code", "message"}
    assert client.get(f"{API}/appointments", headers=other).json() == []
    assert client.get(f"{API}/appointments/LB-20000101-001", headers=owner).status_code == 404
    for path in ("/appointments", f"/appointments/{code}"):
        r = client.get(API + path, headers=guest)
        assert r.status_code == 401 and r.json()["code"] == "LOGIN_REQUIRED"


# khung SSE
def test_sse_framing_is_event_data_lines_with_json_payloads(client):
    r = client.post(f"{API}/chat/stream", json={"message": "Khách KH0164 đã mua gì?"}, headers=login(client, "KH0010"))
    assert r.headers["content-type"].startswith("text/event-stream") and r.headers["cache-control"] == "no-cache"
    blocks = [b for b in r.text.replace("\r\n", "\n").split("\n\n") if b.strip()]
    assert blocks and r.text.replace("\r\n", "\n").endswith("\n\n")
    for block in blocks:
        lines = block.split("\n")
        assert lines[0].startswith("event: ") and lines[1].startswith("data: ") and len(lines) == 2, block
        assert isinstance(json.loads(lines[1][len("data: "):]), dict)
    assert blocks[0].startswith("event: meta\n") and blocks[-1].startswith("event: final\n")


def test_cors_allows_only_the_frontend_origin(client, settings):
    ok = client.options(f"{API}/chat/stream", headers={"Origin": settings.frontend_url, "Access-Control-Request-Method": "POST",
                                                       "Access-Control-Request-Headers": "authorization,content-type"})
    assert ok.headers["access-control-allow-origin"] == settings.frontend_url
    bad = client.options(f"{API}/chat/stream", headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in bad.headers


# mức service
def test_chunk_answer_joins_back_to_the_exact_answer():
    for text in ("", "Một", "Xin chào bạn, mình gợi ý kem chống nắng.\n\n- **Anessa** 350.000đ\n- Biore  \n", "  lead and trail  "):
        chunks = chunk_answer(text)
        assert "".join(chunks) == text and all(chunks)
    assert max(len(c) for c in chunk_answer("từ " * 200)) < 40


def test_an_approved_write_finishes_even_if_the_client_disconnects(kit):
    agent = build_agent(model=kit.ScriptedModel(script=kit.scenario), checkpointer=InMemorySaver(), features={"booking"})
    service = ChatService(agent, config_tag="test")
    owner = "KH0015"
    events = list(service.stream_turn("[book] đặt lịch", owner=owner, customer_id=owner, thread_id="t-disconnect"))
    assert events[-1].name == "final" and events[-1].data["interrupted"] is True
    stream_ = service.stream_decision("approve", owner=owner, customer_id=owner, thread_id="t-disconnect")
    assert next(stream_).name == "meta"
    stream_.close()                                                              # khách đóng kết nối ngay sau sự kiện đầu
    deadline = time.time() + 60
    while time.time() < deadline and not appointments_of(owner):
        time.sleep(0.5)
    assert len(appointments_of(owner)) == 1
    view = service.thread_view(owner, "t-disconnect")
    assert view["pending"] is None and view["messages"][-1]["text"] == "Đã xử lý yêu cầu đặt lịch."


# một thread chỉ chạy một lượt tại một thời điểm; model treo thì lượt kết thúc bằng lỗi
def test_a_second_turn_on_a_busy_thread_is_refused_instead_of_running_concurrently(kit):
    started, release, calls = threading.Event(), threading.Event(), []

    def script(messages):
        calls.append(len(messages))
        started.set()
        assert release.wait(30)
        return kit.say("Mình có thể tư vấn kem chống nắng phù hợp cho bạn.")

    service = ChatService(build_agent(model=kit.ScriptedModel(script=script), checkpointer=InMemorySaver(), features=set()), config_tag="test")
    who = {"owner": "guest:busy", "customer_id": None, "thread_id": "t-busy"}
    first = service.stream_turn("Tư vấn kem chống nắng cho da dầu", **who)
    try:
        assert next(first).name == "meta" and started.wait(30) and service.is_busy("guest:busy", "t-busy")
        second = list(service.stream_turn("Còn loại nào khác không?", **who))
        assert [e.name for e in second] == ["meta", "error"] and second[0].data == {"thread_id": "t-busy"}
        assert second[1].data["code"] == "THREAD_BUSY" and "đang xử lý" in second[1].data["message"]
        with pytest.raises(AppError) as busy:                                    # nút trên thẻ xác nhận bấm hai lần: 409 trước khi mở stream
            require_pending("t-busy", Identity(subject="guest:busy", customer_id=None), service)
        assert busy.value.status_code == 409 and busy.value.code == "THREAD_BUSY"
        assert not service.is_busy("guest:other", "t-busy")                      # cùng id nhưng của chủ thể khác: không liên quan
    finally:
        release.set()
    assert [e.name for e in first][-1] == "final" and calls == [calls[0]]        # lượt thứ hai không hề tới model
    assert not service.is_busy("guest:busy", "t-busy")
    third = list(service.stream_turn("Còn loại nào khác không?", **who))
    assert third[-1].name == "final" and len(calls) == 2


def test_a_model_call_that_times_out_ends_the_turn_with_an_error_event_and_frees_the_thread(kit):
    answers = iter([TimeoutError("model không trả lời trong hạn"), kit.say("Mình có thể tư vấn kem chống nắng phù hợp cho bạn.")])

    def script(messages):
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    service = ChatService(build_agent(model=kit.ScriptedModel(script=script), checkpointer=InMemorySaver(), features=set()), config_tag="test")
    who = {"owner": "guest:slow", "customer_id": None, "thread_id": "t-timeout"}
    failed = list(service.stream_turn("Tư vấn kem chống nắng cho da dầu", **who))
    assert [e.name for e in failed] == ["meta", "error"] and failed[1].data["code"] == "AGENT_ERROR"
    assert "TimeoutError" not in failed[1].data["message"] and not service.is_busy("guest:slow", "t-timeout")
    again = list(service.stream_turn("Tư vấn kem chống nắng cho da dầu", **who))
    assert again[-1].name == "final"


def test_run_turn_also_refuses_a_busy_thread(kit):
    service = ChatService(build_agent(model=kit.ScriptedModel(script=kit.scenario), checkpointer=InMemorySaver(), features=set()),
                          config_tag="test")
    assert service._locks.claim("t-cli")                                               # một lượt đang chạy trên thread này
    with pytest.raises(AppError) as busy:
        service.run_turn("Tư vấn kem chống nắng cho da dầu", None, "t-cli")
    assert busy.value.code == "THREAD_BUSY"
    service._locks.release("t-cli")
    assert service.run_turn("Tư vấn kem chống nắng cho da dầu", None, "t-cli").answer


def test_evaluator_verdicts_are_streamed_live_before_the_answer(kit, monkeypatch):
    """critique_answer phát phán quyết qua stream writer của LangGraph; `invoke` (không ai nghe) vẫn chạy bình thường."""
    class FakeEvaluator:
        def grade(self, question, items):
            raise AssertionError("không chấm truy hồi trong kịch bản này")

        def critique(self, question, tool_data, answer):
            return SimpleNamespace(faithful="yes", unsupported_claims=[], feedback="")

    monkeypatch.setattr(builder, "build_evaluator", lambda features: FakeEvaluator())

    def script(msgs):
        last = msgs[-1]
        if last.type == "human":
            return kit.call("recommend_for_me", {"category": "Serum"})
        items = json.loads(last.content[last.content.index("{"):])["goi_y"][:3]                # câu hỏi chung -> nêu vài lựa chọn (guard "too_few")
        return kit.say("Gợi ý cho bạn:\n" + "\n".join(
            f"- **{i['product']}** giá {int(i['sale_price']):,}".replace(",", ".") + "đ" for i in items))

    agent = build_agent(model=kit.ScriptedModel(script=script), checkpointer=InMemorySaver(), features={"evaluator"})
    service = ChatService(agent, config_tag="test")
    events = list(service.stream_turn("Gợi ý serum cho tôi", owner="KH0169", customer_id="KH0169", thread_id="t-eval"))
    got = [e.name for e in events]
    assert got[:4] == ["meta", "tool_start", "tool_end", "evaluator"] and got[-1] == "final"
    assert events[3].data == {"kind": "critique", "verdict": "yes"} and got.index("evaluator") < got.index("token")
    # cùng middleware, không có stream writer (invoke) -> không lỗi
    out = agent.invoke({"messages": [{"role": "user", "content": "Gợi ý serum cho tôi"}]},
                       {"configurable": {"thread_id": "t-eval-invoke"}}, context=SimpleNamespace(customer_id="KH0169", role="customer"))
    assert out["messages"][-1].text.startswith("Gợi ý cho bạn")


def test_products_event_carries_cards_for_products_the_answer_names_and_survives_reload(kit):
    """Thẻ sản phẩm: chỉ sản phẩm tool trả về VÀ câu trả lời nhắc tới; phát ngay trước `final`; tải lại hội thoại vẫn còn."""
    asked = []

    def cards(names):
        asked.append(names)
        return {n: {"name": n, "product_id": "SP1", "image_url": "https://x/a.png", "variants": []} for n in names}

    def script(msgs):
        last = msgs[-1]
        if last.type == "human":
            return kit.call("recommend_for_me", {"category": "Serum"})
        items = json.loads(last.content[last.content.index("{"):])["goi_y"][:3]                # câu hỏi chung -> nêu vài lựa chọn (guard "too_few")
        return kit.say("Gợi ý cho bạn:\n" + "\n".join(f"- **{i['product']}**" for i in items))

    agent = build_agent(model=kit.ScriptedModel(script=script), checkpointer=InMemorySaver(), features=set())
    service = ChatService(agent, config_tag="test", cards=cards)
    events = list(service.stream_turn("Gợi ý serum cho tôi", owner="KH0169", customer_id="KH0169", thread_id="t-cards"))
    got = [e.name for e in events]
    assert got[-2:] == ["products", "final"] and got.index("token") < got.index("products")
    items = events[-2].data["items"]
    assert len(items) == 3 and all(i["name"] in events[-1].data["answer"] for i in items) and items[0]["image_url"] == "https://x/a.png"

    view = service.thread_view("KH0169", "t-cards")
    assert view["messages"][-1]["products"] == items and "products" not in view["messages"][0]
    assert ThreadView.model_validate(view).model_dump()["messages"][-1]["products"][0]["name"] == items[0]["name"]

    def broken(names):
        raise RuntimeError("PostgreSQL không trả lời")

    service = ChatService(agent, config_tag="test", cards=broken)                 # tra thẻ hỏng: câu trả lời vẫn tới khách
    events = list(service.stream_turn("Gợi ý serum cho tôi", owner="KH0169", customer_id="KH0169", thread_id="t-cards-2"))
    assert "products" not in [e.name for e in events] and events[-1].name == "final" and events[-1].data["answer"]


def test_recent_threads_are_listed_per_owner_and_can_be_deleted(client):
    """Mục lục hội thoại: câu đầu tiên là tiêu đề; người khác không thấy, không xoá được; xoá là mất cả nội dung."""
    h, other = login(client, "KH0010"), login(client, "KH0011")
    tid = f"t-list-{uuid.uuid4().hex[:8]}"
    stream(client, h, "cảm ơn nhé", thread_id=tid)
    stream(client, h, "tạm biệt", thread_id=tid)                       # lượt sau không đổi tiêu đề
    mine = client.get("/api/v1/chat/threads", headers=h).json()
    assert mine[0]["thread_id"] == tid and mine[0]["title"] == "cảm ơn nhé" and mine[0]["updated_at"]
    assert tid not in [t["thread_id"] for t in client.get("/api/v1/chat/threads", headers=other).json()]
    assert client.delete(f"/api/v1/chat/threads/{tid}", headers=other).status_code == 404
    assert client.delete(f"/api/v1/chat/threads/{tid}", headers=h).status_code == 204
    assert tid not in [t["thread_id"] for t in client.get("/api/v1/chat/threads", headers=h).json()]
    assert client.get(f"/api/v1/chat/threads/{tid}", headers=h).status_code == 404
    assert client.delete(f"/api/v1/chat/threads/{tid}", headers=h).status_code == 404


def test_a_customer_can_see_and_delete_their_own_memories_only(client):
    """Ghi nhớ dài hạn: xem danh sách còn hiệu lực, xoá từng mục, xoá hết; khách khác và khách vãng lai không chạm tới được."""
    from chatbot.knowledge.client import embedding_dim, get_graph
    from chatbot.memory.queries import MEM_EPISODE, MEM_FACT, ensure_memory_schema
    from chatbot.memory.writer import forget_customer

    ensure_memory_schema()
    graph, cid, now = get_graph(), "KH0012", "2026-11-12T03:00:00+00:00"
    forget_customer(cid)
    ids = []
    for i, (kind, text) in enumerate([("allergy", "Khách bị kích ứng với retinol."), ("preference", "Khách thích mùi hoa nhẹ.")]):
        eid, fid = f"EP-test-{uuid.uuid4().hex[:8]}", f"UF-test-{uuid.uuid4().hex[:8]}"
        graph.query(MEM_EPISODE, params={"customer_id": cid, "eid": eid, "at": now, "user_text": text})
        graph.query(MEM_FACT, params={"eid": eid, "fid": fid, "kind": kind, "topic": f"t{i}", "text": text, "confidence": 0.9,
                                      "at": now, "embedding": [0.01] * embedding_dim()})
        ids.append(fid)
    try:
        h, other = login(client, cid), login(client, "KH0010")
        items = client.get("/api/v1/memory", headers=h).json()
        assert {m["id"] for m in items} == set(ids) and {m["kind"] for m in items} == {"allergy", "preference"}
        assert items[0]["since"] == "2026-11-12" and all(m["text"] for m in items)
        assert all(m["id"] not in ids for m in client.get("/api/v1/memory", headers=other).json())
        assert client.delete(f"/api/v1/memory/{ids[0]}", headers=other).status_code == 404        # của khách khác = không tồn tại
        assert client.get("/api/v1/memory", headers=login(client, None)).status_code == 401       # khách vãng lai
        assert client.delete(f"/api/v1/memory/{ids[0]}", headers=h).status_code == 204
        assert [m["id"] for m in client.get("/api/v1/memory", headers=h).json()] == [ids[1]]
        assert client.delete(f"/api/v1/memory/{ids[0]}", headers=h).status_code == 404
        assert client.delete("/api/v1/memory", headers=h).json() == {"deleted": 1}
        assert client.get("/api/v1/memory", headers=h).json() == []
    finally:
        forget_customer(cid)
