"""Dependency của API: cấu hình, dịch vụ dùng chung (tạo ở lifespan), danh tính lấy từ token."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends, Path, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from psycopg_pool import ConnectionPool

from chatbot.booking.service import BookingService
from chatbot.chat.service import THREAD_BUSY_REPLY, ChatService
from chatbot.core.config import Settings, get_settings
from chatbot.core.errors import AppError
from chatbot.core.security import identity_from_token, is_service_token, is_staff_token, verify_token
from chatbot.schemas.chat import THREAD_ID_PATTERN

SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_chat_service(request: Request) -> ChatService:
    return request.state.chat_service


def get_booking(request: Request) -> BookingService:
    return request.state.booking


def get_pool(request: Request) -> ConnectionPool:
    return request.state.pool


ChatServiceDep = Annotated[ChatService, Depends(get_chat_service)]
BookingDep = Annotated[BookingService, Depends(get_booking)]
PoolDep = Annotated[ConnectionPool, Depends(get_pool)]

# Token Bearer do BFF của cửa hàng ký. auto_error=False: thiếu token thì ta tự trả lỗi `{code, message}` thay vì `{detail}` mặc định.
_bearer = HTTPBearer(auto_error=False)


def bearer_token(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> str | None:
    """Chuỗi token trong `Authorization: Bearer …`; thiếu header hoặc khác kiểu Bearer -> None."""
    return credentials.credentials if credentials else None


@dataclass(frozen=True)
class Identity:
    """Chủ thể của request, lấy CHỈ từ token đã kiểm chữ ký."""
    subject: str                    # `sub` của token — khoá của không gian thread
    customer_id: str | None         # None = khách vãng lai


def _checked(token: str | None, check):
    """`check(token)` với cùng các lỗi 401 cho mọi route: thiếu token, hết hạn, token không hợp lệ."""
    if not token:
        raise AppError("UNAUTHORIZED", "Cần đăng nhập (thiếu token).", 401)
    try:
        return check(token)
    except jwt.ExpiredSignatureError:
        raise AppError("TOKEN_EXPIRED", "Phiên đăng nhập đã hết hạn.", 401) from None
    except jwt.InvalidTokenError:
        raise AppError("INVALID_TOKEN", "Token không hợp lệ.", 401) from None


def current_identity(token: Annotated[str | None, Depends(bearer_token)]) -> Identity:
    subject, customer_id = _checked(token, identity_from_token)
    return Identity(subject=subject, customer_id=customer_id)


IdentityDep = Annotated[Identity, Depends(current_identity)]


def require_service(token: Annotated[str | None, Depends(bearer_token)]) -> str:
    """`sub` của token dịch vụ (`role: "service"`, ví dụ `service:ai-bridge`) cho các route nội bộ /internal/*.
    Thiếu token / token sai -> 401; token hợp lệ của khách hay khách vãng lai -> 403."""
    claims = _checked(token, verify_token)
    if not is_service_token(claims):
        raise AppError("FORBIDDEN", "Chỉ dịch vụ nội bộ của cửa hàng được gọi chức năng này.", 403)
    return claims["sub"]


ServiceDep = Annotated[str, Depends(require_service)]


def require_staff(token: Annotated[str | None, Depends(bearer_token)]) -> str:
    """`sub` của token nhân viên cửa hàng (`role: "staff"`, ví dụ `staff:42`) cho các route /staff/*.
    Thiếu token / token sai -> 401; token của khách, khách vãng lai hay token dịch vụ -> 403."""
    claims = _checked(token, verify_token)
    if not is_staff_token(claims):
        raise AppError("FORBIDDEN", "Chỉ nhân viên cửa hàng được dùng chức năng này.", 403)
    return claims["sub"]


StaffDep = Annotated[str, Depends(require_staff)]


def require_customer(identity: IdentityDep) -> str:
    """Mã khách đã đăng nhập; khách vãng lai -> 401."""
    if identity.customer_id is None:
        raise AppError("LOGIN_REQUIRED", "Chức năng này cần đăng nhập bằng tài khoản khách hàng.", 401)
    return identity.customer_id


CustomerIdDep = Annotated[str, Depends(require_customer)]

ThreadIdPath = Annotated[str, Path(pattern=THREAD_ID_PATTERN)]


def require_pending(thread_id: ThreadIdPath, identity: IdentityDep, chat: ChatServiceDep) -> str:
    """409 nếu thread của chủ thể này đang chạy dở một lượt (bấm hai lần liền) hoặc không có thẻ xác nhận nào đang chờ —
    kiểm TRƯỚC khi mở luồng SSE."""
    if chat.is_busy(identity.subject, thread_id):
        raise AppError("THREAD_BUSY", THREAD_BUSY_REPLY, 409)
    if not chat.has_pending(identity.subject, thread_id):
        raise AppError("NO_PENDING_CONFIRMATION", "Hội thoại này không có thao tác nào đang chờ xác nhận.", 409)
    return thread_id


PendingThreadDep = Annotated[str, Depends(require_pending)]
