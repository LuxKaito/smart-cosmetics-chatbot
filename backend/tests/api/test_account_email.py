"""Email nhận thư: khách tự thêm, xác minh bằng mã, rồi thư lịch hẹn CHỈ đi tới địa chỉ đã xác minh.

Thư chứa mã được bắt bằng hàm gửi giả (không gọi Google, không ghi file); chỉ dùng khách thử KH0013–KH0015 và trả họ về trạng thái
"chưa có email" sau mỗi test. Địa chỉ dùng tên miền example.com (dành riêng cho thử nghiệm, không ai nhận thư).
Chạy:  uv run pytest tests/api/test_account_email.py -q
"""
import json
from dataclasses import replace
from types import SimpleNamespace

import psycopg
import pytest

from chatbot.account import verify_email
from chatbot.api.routes.account import get_code_sender
from chatbot.booking.service import BookingService
from chatbot.core.config import get_settings

API = "/api/v1"
ACCOUNTS = ("KH0013", "KH0014", "KH0015")


def login(client, customer_id):
    r = client.post(f"{API}/auth/dev-login", json={"customer_id": customer_id})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _reset() -> None:
    with psycopg.connect(get_settings().postgres_uri, autocommit=True) as conn:
        conn.execute("UPDATE customers SET notify_email = NULL, notify_email_verified_at = NULL WHERE customer_id = ANY(%s)",
                     (list(ACCOUNTS),))
        conn.execute("DELETE FROM email_verifications WHERE customer_id = ANY(%s)", (list(ACCOUNTS),))


@pytest.fixture(autouse=True)
def clean_accounts():
    _reset()
    yield
    _reset()


@pytest.fixture
def outbox(client):
    """Hàm gửi giả: ghi lại (địa chỉ, mã) thay vì gửi thư."""
    sent = []
    client.app.dependency_overrides[get_code_sender] = lambda: (lambda to, code, name: sent.append((to, code)) or "dry_run")
    yield sent
    client.app.dependency_overrides.pop(get_code_sender, None)


def _sql(sql, *params):
    with psycopg.connect(get_settings().postgres_uri, autocommit=True) as conn:
        conn.execute(sql, params)


def test_guests_have_no_account_email(client):
    h = login(client, None)
    assert client.get(f"{API}/account/email", headers=h).status_code == 401
    assert client.post(f"{API}/account/email", json={"email": "a@example.com"}, headers=h).status_code == 401


def test_add_verify_change_and_remove_an_email(client, outbox):
    h = login(client, "KH0015")
    start = client.get(f"{API}/account/email", headers=h).json()
    assert start["email"] is None and start["pending_email"] is None
    assert BookingService().contact("KH0015")["email"] is None              # chưa xác minh: thư lịch hẹn không có người nhận

    r = client.post(f"{API}/account/email", json={"email": "  Khach.Thu@Example.com "}, headers=h)
    assert r.status_code == 200, r.text
    to, code = outbox[-1]
    assert to == "khach.thu@example.com" and len(code) == 6 and code.isdigit()
    state = r.json()
    assert state["pending_email"] == "khach.thu@example.com" and state["email"] is None
    assert 0 < state["expires_in"] <= 600 and 0 < state["resend_in"] <= 60
    assert code not in r.text and code not in client.get(f"{API}/account/email", headers=h).text   # mã không bao giờ nằm trong API

    wrong = "000000" if code != "000000" else "111111"
    bad = client.post(f"{API}/account/email/verify", json={"code": wrong}, headers=h)
    assert bad.status_code == 400 and bad.json()["code"] == "WRONG_CODE" and "còn 4 lần" in bad.json()["message"]

    ok = client.post(f"{API}/account/email/verify", json={"code": code}, headers=h)
    assert ok.status_code == 200, ok.text
    assert ok.json()["email"] == "khach.thu@example.com" and ok.json()["pending_email"] is None
    assert BookingService().contact("KH0015")["email"] == "khach.thu@example.com"
    again = client.post(f"{API}/account/email/verify", json={"code": code}, headers=h)          # mã đã dùng thì hết giá trị
    assert again.status_code == 409 and again.json()["code"] == "NO_PENDING_CODE"

    # đổi sang email khác: email cũ vẫn nhận thư cho tới khi email mới được xác minh
    _sql("UPDATE email_verifications SET sent_at = now() - interval '2 minutes' WHERE customer_id = 'KH0015'")
    assert client.post(f"{API}/account/email", json={"email": "moi@example.com"}, headers=h).status_code == 200
    assert BookingService().contact("KH0015")["email"] == "khach.thu@example.com"
    same = client.post(f"{API}/account/email", json={"email": "khach.thu@example.com"}, headers=h)
    assert same.status_code == 409 and same.json()["code"] == "ALREADY_VERIFIED"
    cancelled = client.delete(f"{API}/account/email/pending", headers=h).json()
    assert cancelled["pending_email"] is None and cancelled["email"] == "khach.thu@example.com"

    gone = client.delete(f"{API}/account/email", headers=h)
    assert gone.status_code == 200 and gone.json()["email"] is None
    assert BookingService().contact("KH0015")["email"] is None


def test_one_customer_cannot_verify_with_another_customers_code(client, outbox):
    a, b = login(client, "KH0013"), login(client, "KH0014")
    client.post(f"{API}/account/email", json={"email": "a@example.com"}, headers=a)
    client.post(f"{API}/account/email", json={"email": "b@example.com"}, headers=b)
    code_a, code_b = outbox[0][1], outbox[1][1]
    if code_a == code_b:                                               # hai mã ngẫu nhiên trùng nhau (1 phần triệu)
        pytest.skip("hai mã trùng nhau")
    r = client.post(f"{API}/account/email/verify", json={"code": code_a}, headers=b)
    assert r.status_code == 400 and r.json()["code"] == "WRONG_CODE"
    assert client.get(f"{API}/account/email", headers=b).json()["email"] is None


@pytest.mark.parametrize("email", ["khong-phai-email", "a@b", "a b@example.com", "x" * 250 + "@example.com"])
def test_bad_addresses_are_rejected_before_any_mail(client, outbox, email):
    r = client.post(f"{API}/account/email", json={"email": email}, headers=login(client, "KH0015"))
    assert r.status_code == 422 and outbox == []


def test_limits_on_sending_codes_and_on_wrong_guesses(client, outbox):
    h = login(client, "KH0015")
    assert client.post(f"{API}/account/email", json={"email": "a@example.com"}, headers=h).status_code == 200
    soon = client.post(f"{API}/account/email", json={"email": "a@example.com"}, headers=h)
    assert soon.status_code == 429 and soon.json()["code"] == "TOO_SOON" and len(outbox) == 1

    code = outbox[-1][1]
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(verify_email.MAX_ATTEMPTS):
        client.post(f"{API}/account/email/verify", json={"code": wrong}, headers=h)
    locked = client.post(f"{API}/account/email/verify", json={"code": code}, headers=h)    # đúng mã cũng không còn tác dụng
    assert locked.status_code == 429 and locked.json()["code"] == "TOO_MANY_ATTEMPTS"
    assert client.get(f"{API}/account/email", headers=h).json()["email"] is None

    _sql("UPDATE email_verifications SET sent_at = now() - interval '2 minutes', sends_count = %s WHERE customer_id = 'KH0015'",
         get_settings().booking.verify_per_customer_day)
    day = client.post(f"{API}/account/email", json={"email": "a@example.com"}, headers=h)
    assert day.status_code == 429 and day.json()["code"] == "DAILY_LIMIT" and len(outbox) == 1

    _sql("UPDATE email_verifications SET expires_at = now() - interval '1 second', attempts = 0 WHERE customer_id = 'KH0015'")
    expired = client.post(f"{API}/account/email/verify", json={"code": code}, headers=h)
    assert expired.status_code == 410 and expired.json()["code"] == "CODE_EXPIRED"


def test_the_shop_wide_daily_cap_stops_all_code_mails(client, outbox, monkeypatch):
    real = get_settings()
    capped = SimpleNamespace(booking=replace(real.booking, verify_global_day=0), jwt_secret=real.jwt_secret)
    monkeypatch.setattr(verify_email, "get_settings", lambda: capped)
    r = client.post(f"{API}/account/email", json={"email": "a@example.com"}, headers=login(client, "KH0014"))
    assert r.status_code == 429 and r.json()["code"] == "SHOP_DAILY_LIMIT" and outbox == []


def test_a_failed_send_stores_no_code_and_uses_no_quota(client):
    def broken(to, code, name):
        raise RuntimeError("gmail down")
    client.app.dependency_overrides[get_code_sender] = lambda: broken
    try:
        h = login(client, "KH0015")
        r = client.post(f"{API}/account/email", json={"email": "a@example.com"}, headers=h)
        assert r.status_code == 502 and r.json()["code"] == "EMAIL_SEND_FAILED"
        state = client.get(f"{API}/account/email", headers=h).json()
        assert state["pending_email"] is None and state["resend_in"] == 0
    finally:
        client.app.dependency_overrides.pop(get_code_sender, None)


def test_the_code_mail_is_addressed_to_the_new_address_only():
    cfg = get_settings().booking
    msg = verify_email.build_code_mime("khach@example.com", "123456", "Khách Thử", cfg)
    assert msg["To"] == "khach@example.com" and "123456" in msg["Subject"]
    body = msg.get_body(("plain",)).get_content()
    assert "123456" in body and "10 phút" in body


def _book_and_approve(client, h):
    """Đặt lịch qua chatbot (model kịch bản của conftest) rồi bấm Xác nhận."""
    r = client.post(f"{API}/chat/stream", json={"message": "[book] đặt lịch soi da giúp mình"}, headers=h)
    final = [json.loads(b.split("data: ", 1)[1]) for b in r.text.replace("\r\n", "\n").split("\n\n") if b.startswith("event: final")][0]
    assert final["interrupted"] is True, final
    d = client.post(f"{API}/chat/threads/{final['thread_id']}/decision", json={"decision": "approve"}, headers=h)
    assert d.status_code == 200, d.text


def test_booking_mail_is_skipped_without_a_verified_email_and_sent_to_it_once_verified(client, outbox):
    h = login(client, "KH0013")
    _book_and_approve(client, h)
    with psycopg.connect(get_settings().postgres_uri) as conn:
        appt_id, status = conn.execute("SELECT appointment_id, email_status FROM appointments WHERE customer_id = 'KH0013'").fetchone()
    assert status == "skipped"                                         # không gửi, và notify-retry không thử lại
    assert not list(get_settings().booking.outbox_dir.glob(f"{appt_id}-*.eml"))

    client.post(f"{API}/account/email", json={"email": "kh13@example.com"}, headers=h)
    assert client.post(f"{API}/account/email/verify", json={"code": outbox[-1][1]}, headers=h).status_code == 200
    _sql("DELETE FROM appointments WHERE customer_id = 'KH0013'")
    _book_and_approve(client, h)
    with psycopg.connect(get_settings().postgres_uri) as conn:
        appt_id, status = conn.execute("SELECT appointment_id, email_status FROM appointments WHERE customer_id = 'KH0013'").fetchone()
    assert status == "dry_run"
    eml = list(get_settings().booking.outbox_dir.glob(f"{appt_id}-*.eml"))
    assert len(eml) == 1 and b"To: kh13@example.com" in eml[0].read_bytes()
