"""Tạo / kiểm JWT (PyJWT, HS256). `customer_id` của một phiên chỉ được lấy từ token, không bao giờ từ nội dung request.

`sub` của token là chủ thể của phiên: nó là khoá của không gian hội thoại, nên hai chủ thể không bao giờ thấy hội thoại của
nhau. Token do `create_access_token` cấp (bộ test, công cụ dòng lệnh) có `sub` là mã khách (ví dụ KH0169) hoặc
`guest:<ngẫu nhiên>` cho khách vãng lai.
Token do backend CRM cấp (ký bằng cùng JWT_SECRET) có thể đặt mã khách ở một claim khác: khai tên claim đó ở
JWT_CUSTOMER_CLAIM; JWT_ISSUER / JWT_AUDIENCE nếu được đặt thì token phải mang đúng `iss` / `aud` đó.
"""
from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta

import jwt

from chatbot.core.config import get_settings

ALGORITHM = "HS256"
GUEST_SUBJECT = "guest"
SERVICE_ROLE = "service"                # claim `role` của token dịch vụ (đồng bộ dữ liệu từ backend cửa hàng)
STAFF_ROLE = "staff"                    # claim `role` của token nhân viên cửa hàng (sub = `staff:<userId>`)
MIN_SECRET_LENGTH = 32                  # HS256 cần khoá dài ít nhất bằng độ dài băm (32 byte)


def require_jwt_secret(secret: str) -> str:
    """Khoá ký JWT, hoặc lỗi nói rõ phải sửa gì khi khoá trống / quá ngắn. Server gọi lúc khởi động để không bao giờ chạy
    với một khoá mà ai cũng đoán được."""
    if len(secret) < MIN_SECRET_LENGTH:
        problem = "chưa được đặt" if not secret else f"chỉ dài {len(secret)} ký tự"
        raise RuntimeError(
            f"JWT_SECRET {problem}: cần một chuỗi ngẫu nhiên dài ít nhất {MIN_SECRET_LENGTH} ký tự trong .env. "
            'Tạo bằng: python -c "import secrets; print(secrets.token_urlsafe(48))"')
    return secret


def _secret() -> str:
    return require_jwt_secret(get_settings().jwt_secret)


def is_guest_subject(subject: str) -> bool:
    return subject == GUEST_SUBJECT or subject.startswith(GUEST_SUBJECT + ":")


def customer_id_of(subject: str) -> str | None:
    """Mã khách ứng với `sub` (None = khách vãng lai)."""
    return None if is_guest_subject(subject) else subject


def create_access_token(customer_id: str | None, expires_minutes: int | None = None) -> str:
    """customer_id=None: token của khách vãng lai (sub = `guest:<ngẫu nhiên>`)."""
    now = datetime.now(UTC)
    minutes = expires_minutes if expires_minutes is not None else get_settings().jwt_expire_minutes
    subject = customer_id or f"{GUEST_SUBJECT}:{secrets.token_hex(8)}"
    settings = get_settings()
    payload = {"sub": subject, "iat": now, "exp": now + timedelta(minutes=minutes)}
    if settings.jwt_customer_claim != "sub" and customer_id:
        payload[settings.jwt_customer_claim] = customer_id
    if settings.jwt_issuer:
        payload["iss"] = settings.jwt_issuer
    if settings.jwt_audience:
        payload["aud"] = settings.jwt_audience
    return jwt.encode(payload, _secret(), algorithm=ALGORITHM)


def verify_token(token: str) -> dict:
    """Claims của một token đã kiểm chữ ký (HS256, JWT_SECRET), hạn dùng, `sub` và `iss` / `aud` (nếu cấu hình). Sai bất kỳ
    điều nào -> `jwt.InvalidTokenError` (hết hạn: `jwt.ExpiredSignatureError`)."""
    settings = get_settings()
    claims = jwt.decode(token, _secret(), algorithms=[ALGORITHM], options={"require": ["sub", "exp"]},
                        issuer=settings.jwt_issuer or None, audience=settings.jwt_audience or None)
    subject = claims["sub"]
    if not isinstance(subject, str) or not subject:
        raise jwt.InvalidTokenError("sub không hợp lệ")
    return claims


def is_service_token(claims: dict) -> bool:
    """Token máy-với-máy do backend cửa hàng cấp (`role: "service"`, ví dụ sub = `service:ai-bridge`). Token của khách không
    có `role` hoặc `role: "customer"`; khách vãng lai không có `role`."""
    return claims.get("role") == SERVICE_ROLE


def is_staff_token(claims: dict) -> bool:
    """Token của nhân viên cửa hàng do backend cửa hàng cấp (`role: "staff"`, sub = `staff:<userId>`). So khớp đúng chữ."""
    return claims.get("role") == STAFF_ROLE


def identity_from_token(token: str) -> tuple[str, str | None]:
    """(`sub`, mã khách hoặc None nếu là khách vãng lai). Token sai chữ ký / hết hạn / thiếu `sub` / sai `iss`, `aud`
    -> `jwt.InvalidTokenError`. Token dịch vụ (`role: "service"`) và token nhân viên (`role: "staff"`) không phải của khách
    nào -> mã khách None."""
    settings = get_settings()
    claims = verify_token(token)
    subject = claims["sub"]
    if is_service_token(claims) or is_staff_token(claims):
        return subject, None
    if settings.jwt_customer_claim == "sub":
        return subject, customer_id_of(subject)
    customer_id = claims.get(settings.jwt_customer_claim)
    return subject, customer_id if isinstance(customer_id, str) and customer_id else None

