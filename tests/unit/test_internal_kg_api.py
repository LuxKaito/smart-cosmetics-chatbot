"""POST /api/v1/internal/kg/products: chỉ token dịch vụ (`role: "service"`) được gọi. Ứng dụng tối giản (router thật + bộ xử lý
lỗi thật, KHÔNG chạy lifespan) dựng như production; `sync_products` là đồ giả nên không chạm Neo4j / PostgreSQL."""
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from chatbot.api.errors import register_exception_handlers
from chatbot.api.router import build_api_router
from chatbot.core import security
from chatbot.core.config import get_settings
from chatbot.knowledge import incremental

URL = "/api/v1/internal/kg/products"
SECRET = "khoa-ky-thu-nghiem-" + "x" * 40
ISSUER, AUDIENCE = "smart-cosmetics-shop", "luxberry-chatbot"


@pytest.fixture()
def settings(monkeypatch):
    """Khoá ký + iss / aud riêng của test (không phụ thuộc .env); security đọc cấu hình qua get_settings() lúc gọi."""
    cfg = get_settings().model_copy(update={"jwt_secret": SECRET, "jwt_issuer": ISSUER, "jwt_audience": AUDIENCE,
                                            "jwt_customer_claim": "sub"})
    monkeypatch.setattr(security, "get_settings", lambda: cfg)
    return cfg


@pytest.fixture()
def calls(monkeypatch):
    seen = []

    def fake_sync(product_ids):
        seen.append(list(product_ids))
        return {"updated": len(product_ids) - 1, "deactivated": 1, "missing": []}

    monkeypatch.setattr(incremental, "sync_products", fake_sync)
    return seen


@pytest.fixture()
def client(settings):
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(build_api_router())                  # như production: route vẫn phải có
    return TestClient(app)


def token(secret: str = SECRET, minutes: int = 5, **claims) -> dict:
    """Token như backend cửa hàng cấp: {sub, role?, iss, aud, iat, exp}."""
    now = datetime.now(UTC)
    payload = {"iss": ISSUER, "aud": AUDIENCE, "iat": now, "exp": now + timedelta(minutes=minutes), **claims}
    return {"Authorization": "Bearer " + jwt.encode(payload, secret, algorithm="HS256")}


SERVICE = {"sub": "service:ai-bridge", "role": "service"}


def test_service_token_syncs_the_given_products(client, calls):
    r = client.post(URL, json={"product_ids": ["SP000001", "SP000002"]}, headers=token(**SERVICE))
    assert r.status_code == 200, r.text
    assert r.json() == {"updated": 1, "deactivated": 1, "missing": []}
    assert calls == [["SP000001", "SP000002"]]


@pytest.mark.parametrize("claims", [
    {"sub": "KH0412"},                                   # token khách của cửa hàng: không có role
    {"sub": "KH0412", "role": "customer"},
    {"sub": "guest:3f2a9c"},                             # khách vãng lai
    {"sub": "service:ai-bridge", "role": "Service"},     # so khớp đúng chữ, không nới lỏng
    {"sub": "service:ai-bridge", "role": ["service"]},
], ids=["customer-no-role", "customer-role", "guest", "role-case", "role-list"])
def test_non_service_tokens_are_forbidden(client, calls, claims):
    r = client.post(URL, json={"product_ids": ["SP000001"]}, headers=token(**claims))
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "FORBIDDEN" and calls == []


@pytest.mark.parametrize("headers", [
    {},                                                  # thiếu token
    {"Authorization": "Bearer not-a-jwt"},
    token(secret="khoa-khac-" + "y" * 40, **SERVICE),    # sai chữ ký
    token(minutes=-1, **SERVICE),                        # hết hạn
    token(**{**SERVICE, "aud": "another-service"}),      # sai audience
    token(**{**SERVICE, "iss": "someone-else"}),         # sai issuer
], ids=["missing", "garbage", "bad-signature", "expired", "wrong-aud", "wrong-iss"])
def test_missing_or_invalid_token_is_401(client, calls, headers):
    r = client.post(URL, json={"product_ids": ["SP000001"]}, headers=headers)
    assert r.status_code == 401, r.text
    assert r.headers.get("www-authenticate") == "Bearer" and calls == []


@pytest.mark.parametrize("body", [
    {"product_ids": ["SP12345"]},
    {"product_ids": ["sp000001"]},
    {"product_ids": ["SP0000011"]},
    {"product_ids": ["SP٠٠٠٠٠١"]},                       # chữ số Ả Rập: \d của Unicode không được lọt
    {"product_ids": ["SP000001", "KH0412"]},
    {"product_ids": []},
    {"product_ids": [f"SP{n:06d}" for n in range(201)]},
    {},
], ids=["short", "lowercase", "long", "unicode-digits", "mixed", "empty", "too-many", "no-field"])
def test_bad_product_ids_are_422(client, calls, body):
    r = client.post(URL, json=body, headers=token(**SERVICE))
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "VALIDATION_ERROR" and calls == []


def test_200_ids_is_the_maximum(client, calls):
    ids = [f"SP{n:06d}" for n in range(200)]
    assert client.post(URL, json={"product_ids": ids}, headers=token(**SERVICE)).status_code == 200
    assert calls == [ids]


def test_name_conflict_is_409(client, monkeypatch):
    def conflict(product_ids):
        raise incremental.ProductNameConflict([{"product_id": "SP000002", "name": "Kem A", "held_by": "SP000001"}])

    monkeypatch.setattr(incremental, "sync_products", conflict)
    r = client.post(URL, json={"product_ids": ["SP000002"]}, headers=token(**SERVICE))
    assert r.status_code == 409 and r.json()["code"] == "KG_NAME_CONFLICT"
    assert r.json()["conflicts"][0]["held_by"] == "SP000001"


def test_service_token_is_nobodys_customer_but_customer_tokens_are_unchanged(settings):
    """Route cũ (chat, memory...) vẫn đọc danh tính như trước; token dịch vụ không bao giờ mang mã khách."""
    bearer = lambda **claims: token(**claims)["Authorization"].removeprefix("Bearer ")   # noqa: E731
    assert security.identity_from_token(bearer(**SERVICE)) == ("service:ai-bridge", None)
    assert security.identity_from_token(bearer(sub="KH0412")) == ("KH0412", "KH0412")
    assert security.identity_from_token(bearer(sub="KH0412", role="customer")) == ("KH0412", "KH0412")
    assert security.identity_from_token(bearer(sub="guest:3f2a9c")) == ("guest:3f2a9c", None)


def test_current_identity_keeps_its_401_codes_and_identity(settings):
    """`current_identity` (mọi route của khách) sau khi tách phần kiểm token dùng chung: mã lỗi và danh tính như trước."""
    from chatbot.api.deps import Identity, current_identity
    from chatbot.core.errors import AppError

    bearer = lambda **kw: token(**kw)["Authorization"].removeprefix("Bearer ")      # noqa: E731
    for raw, code in [(None, "UNAUTHORIZED"), ("", "UNAUTHORIZED"), ("not-a-jwt", "INVALID_TOKEN"),
                      (bearer(minutes=-1, sub="KH0412"), "TOKEN_EXPIRED")]:
        with pytest.raises(AppError) as err:
            current_identity(raw)
        assert (err.value.code, err.value.status_code) == (code, 401)
    assert current_identity(bearer(sub="KH0412")) == Identity(subject="KH0412", customer_id="KH0412")
    assert current_identity(bearer(sub="guest:3f2a9c")) == Identity(subject="guest:3f2a9c", customer_id=None)


# POST /api/v1/internal/kg/customers: cùng cách xác thực, đồng bộ khách + đơn hàng
CUSTOMERS_URL = "/api/v1/internal/kg/customers"


@pytest.fixture()
def customer_calls(monkeypatch):
    from chatbot.knowledge import customer_sync

    seen = []

    def fake_sync(customer_ids):
        seen.append(list(customer_ids))
        return {"customers": len(customer_ids), "orders": 3, "missing": [], "missing_products": ["SP999999"]}

    monkeypatch.setattr(customer_sync, "sync_customers", fake_sync)
    return seen


def test_service_token_syncs_the_given_customers(client, customer_calls):
    r = client.post(CUSTOMERS_URL, json={"customer_ids": ["KH0470", "KH10001"]}, headers=token(**SERVICE))
    assert r.status_code == 200, r.text
    assert r.json() == {"customers": 2, "orders": 3, "missing": [], "missing_products": ["SP999999"]}
    assert customer_calls == [["KH0470", "KH10001"]]


def test_customer_tokens_cannot_sync_customers(client, customer_calls):
    r = client.post(CUSTOMERS_URL, json={"customer_ids": ["KH0470"]}, headers=token(sub="KH0470"))
    assert r.status_code == 403 and customer_calls == []


@pytest.mark.parametrize("body", [
    {"customer_ids": ["KH047"]}, {"customer_ids": ["kh0470"]}, {"customer_ids": ["SP000001"]},
    {"customer_ids": ["KH٠٤٧٠"]}, {"customer_ids": []}, {"customer_ids": [f"KH{n:04d}" for n in range(501)]}, {},
], ids=["short", "lowercase", "product", "unicode-digits", "empty", "too-many", "no-field"])
def test_bad_customer_ids_are_422(client, customer_calls, body):
    r = client.post(CUSTOMERS_URL, json=body, headers=token(**SERVICE))
    assert r.status_code == 422, r.text
    assert customer_calls == []
