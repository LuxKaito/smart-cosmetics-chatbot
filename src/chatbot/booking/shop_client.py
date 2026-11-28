"""Client HTTP tới lịch hẹn tư vấn của cửa hàng (dịch vụ `booking` của backend, đi qua BFF).

Lịch hẹn không còn nằm trong database của chatbot: mọi thao tác gọi BFF ở `{SHOP_API_URL}`.
- Khách đã đăng nhập: `/internal/booking/*`, header `Authorization: Bearer <token khách>`. Token là CHÍNH token mà BFF đã gửi
  cho chatbot ở lượt chat này (HS256, `sub = KH…`); BFF tự kiểm chữ ký và lấy mã khách từ đó, chatbot không khai mã khách.
- Chưa có token (khách vãng lai, `chatbot mcp-check`): chỉ phần xem công khai `GET /appointments/services|slots`.

Token không bao giờ được ghi log, không nằm trong thông báo lỗi, không đi vào prompt.

Thử lại nhẹ khi lỗi mạng:
- GET: thử lại mọi lỗi đường truyền (đọc lại không đổi gì).
- POST / PATCH: chỉ thử lại khi CHƯA gửi được yêu cầu (không nối được tới BFF). Đã có phản hồi, hoặc gửi rồi mà chờ quá hạn,
  thì KHÔNG gửi lại: không biết lịch đã được ghi hay chưa (`ShopUnavailable.maybe_written = True`).
"""
from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any
from urllib.parse import quote

import httpx

from chatbot.core.config import get_settings

log = logging.getLogger(__name__)

TIMEOUT = httpx.Timeout(10.0, connect=3.0)     # tổng thời gian xấu nhất (2 lần thử) vẫn dưới hạn 45 giây của phía gọi MCP
ATTEMPTS = 2
RETRY_PAUSE_SECONDS = 0.3
_NOT_SENT = (httpx.ConnectError, httpx.ConnectTimeout)


@dataclass
class ShopApiError(Exception):
    """BFF trả lỗi có mã: `code` = `data.code`, `reason` = `data.details.reason` (lý do cụ thể của booking, có thể None)."""
    status: int
    code: str
    reason: str | None = None
    details: dict = field(default_factory=dict)
    message: str = ""

    def __str__(self) -> str:
        return f"{self.status} {self.code}" + (f"/{self.reason}" if self.reason else "")


class ShopUnavailable(Exception):
    """Không có phản hồi dùng được từ BFF (mất kết nối, quá hạn, lỗi 5xx không có mã, phản hồi không phải JSON).
    `maybe_written`: thao tác ghi đã có thể tới BFF — không được khẳng định là chưa làm gì."""

    def __init__(self, message: str, *, maybe_written: bool = False):
        super().__init__(message)
        self.maybe_written = maybe_written


def _envelope_error(response: httpx.Response) -> ShopApiError | None:
    """Lỗi theo khuôn `{success: false, message, data: {code, details}}` của BFF; None nếu không đọc được khuôn đó."""
    try:
        body = response.json()
    except ValueError:
        return None
    if not isinstance(body, dict):
        return None
    data = body.get("data") if isinstance(body.get("data"), dict) else {}
    code = data.get("code") or body.get("code")
    if not isinstance(code, str) or not code:
        return None
    details = data.get("details") if isinstance(data.get("details"), dict) else {}
    reason = details.get("reason") if isinstance(details.get("reason"), str) else None
    return ShopApiError(status=response.status_code, code=code, reason=reason, details=details,
                        message=str(body.get("message") or ""))


class BookingClient:
    """Một client cho cả tiến trình (giữ kết nối). `transport` / `sleep` để bộ test thay (httpx.MockTransport)."""

    def __init__(self, base_url: str, *, transport: httpx.BaseTransport | None = None, timeout: httpx.Timeout = TIMEOUT,
                 attempts: int = ATTEMPTS, sleep: Callable[[float], None] = time.sleep):
        self._http = httpx.Client(base_url=base_url.rstrip("/") + "/", transport=transport, timeout=timeout,
                                  headers={"Accept": "application/json"})
        self._attempts = max(1, attempts)
        self._sleep = sleep

    def close(self) -> None:
        self._http.close()

    # ---------- gọi HTTP ----------
    def _request(self, method: str, path: str, *, token: str | None, params: dict | None = None, body: dict | None = None) -> Any:
        """Gửi yêu cầu, trả phần `data`. Lỗi có mã -> ShopApiError; không có phản hồi dùng được -> ShopUnavailable."""
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        write = method != "GET"
        response = None
        for attempt in range(1, self._attempts + 1):
            try:
                response = self._http.request(method, path, params=params, json=body, headers=headers)
                break
            except httpx.TransportError as exc:
                retryable = isinstance(exc, _NOT_SENT) or not write
                # Không đưa `exc` vào log: không chứa token, nhưng giữ log gọn và không lộ URL có tham số của khách.
                log.warning(f"[shop-booking] {method} {path.split('?')[0]} lỗi mạng ({type(exc).__name__}), lần {attempt}/{self._attempts}")
                if retryable and attempt < self._attempts:
                    self._sleep(RETRY_PAUSE_SECONDS)
                    continue
                raise ShopUnavailable(f"Không gọi được BFF ({type(exc).__name__})",
                                      maybe_written=write and not isinstance(exc, _NOT_SENT)) from None
        assert response is not None
        if response.is_success:
            try:
                payload = response.json()
            except ValueError:
                raise ShopUnavailable(f"BFF trả phản hồi không phải JSON ({response.status_code})", maybe_written=write) from None
            return payload.get("data") if isinstance(payload, dict) and "data" in payload else payload
        error = _envelope_error(response)
        if error is not None:
            raise error
        raise ShopUnavailable(f"BFF trả HTTP {response.status_code} không có mã lỗi", maybe_written=write and response.status_code >= 500)

    # ---------- phần xem ----------
    def services(self, token: str | None = None) -> list[dict]:
        """Dịch vụ đang nhận lịch: `[{code, name, minutes, description, prepare}]`."""
        data = self._request("GET", "internal/booking/services" if token else "appointments/services", token=token)
        return list(data or [])

    def slots(self, service: str, date: str, token: str | None = None) -> dict:
        """`{date, service: {code, name, minutes, …}, slots: [{startsAt, endsAt, available}]}`; ngày ngoài phạm vi -> slots rỗng."""
        path = "internal/booking/slots" if token else "appointments/slots"
        return dict(self._request("GET", path, token=token, params={"service": service, "date": date}) or {})

    def my(self, token: str) -> list[dict]:
        """Mọi lịch hẹn của khách (giờ hẹn mới nhất trước)."""
        data = self._request("GET", "internal/booking/my", token=token) or {}
        return list(data.get("items") or [])

    def get(self, token: str, code: str) -> dict:
        return dict(self._request("GET", f"internal/booking/get/{quote(code, safe='')}", token=token) or {})

    # ---------- phần ghi ----------
    def create(self, token: str, service_code: str, starts_at: str, note: str = "") -> dict:
        body: dict = {"serviceCode": service_code, "startsAt": starts_at}
        if note:
            body["note"] = note
        return dict(self._request("POST", "internal/booking/create", token=token, body=body) or {})

    def reschedule(self, token: str, code: str, starts_at: str) -> dict:
        return dict(self._request("PATCH", f"internal/booking/reschedule/{quote(code, safe='')}", token=token,
                                  body={"startsAt": starts_at}) or {})

    def cancel(self, token: str, code: str, reason: str) -> dict:
        return dict(self._request("PATCH", f"internal/booking/cancel/{quote(code, safe='')}", token=token,
                                  body={"reason": reason}) or {})


@lru_cache
def booking_client() -> BookingClient:
    """Client dùng chung của tiến trình, nối tới `SHOP_API_URL`."""
    return BookingClient(get_settings().shop_api_url)
