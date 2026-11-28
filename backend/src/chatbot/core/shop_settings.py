"""Cài đặt cửa hàng (tên, địa chỉ, hotline, giờ nhận lịch tư vấn…) do admin sửa trên trang Cài đặt của cửa hàng.

Nguồn DUY NHẤT là `GET {SHOP_API_URL}/shop` của BFF (phần `data` của phản hồi). Chatbot không giữ bản sao nào của các con số này
trong mã hay trong .env:
- đọc được: giữ trong bộ nhớ `TTL_SECONDS` (5 phút);
- lỗi khi đã từng đọc được: dùng tiếp bản gần nhất, `RETRY_SECONDS` sau mới hỏi lại (không bắt mỗi lượt chat chờ hết hạn kết nối);
- chưa từng đọc được: KHÔNG ghi nhớ lỗi, lần dùng sau hỏi lại ngay. Trong lúc đó `current()` trả None: phần cần số liệu nói
  "chưa có thông tin", đặt lịch từ chối với thông báo rõ ràng.

Không đọc gì lúc import: lần gọi `current()` đầu tiên mới hỏi BFF.
"""
from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import time as clock_time
from functools import lru_cache
from urllib.parse import quote

import httpx

from chatbot.core.config import get_settings

log = logging.getLogger(__name__)

TTL_SECONDS = 300               # giữ bản đọc được bao lâu
RETRY_SECONDS = 30              # đã có bản cũ mà đọc lỗi: bao lâu sau mới hỏi lại
TIMEOUT_SECONDS = 3             # hạn một lần gọi BFF
NO_INFO = "chưa có thông tin"
SHOP_FALLBACK_NAME = "cửa hàng"  # cách gọi chung khi chưa biết tên cửa hàng (không phải tên thật)


@dataclass(frozen=True)
class ShopInfo:
    name: str
    address: str
    hotline: str
    email: str
    maps_url: str
    opening_hours: str
    website_url: str

    @property
    def location(self) -> str:
        """'Tên — địa chỉ': chuỗi địa điểm dùng chung cho câu trả lời, thẻ xác nhận và trang lịch hẹn."""
        return f"{self.name} — {self.address}"

    @property
    def directions_url(self) -> str:
        """Link chỉ đường: `mapsUrl` của cài đặt, trống thì tìm trên Google Maps theo tên + địa chỉ."""
        return self.maps_url or "https://www.google.com/maps/search/?api=1&query=" + quote(f"{self.name} {self.address}")


@dataclass(frozen=True)
class ShippingInfo:
    inner_hcm_fee: int
    nationwide_fee: int
    free_shipping_threshold: int


@dataclass(frozen=True)
class BookingRules:
    """Quy tắc nhận lịch tư vấn tại cửa hàng (giờ đã phân tích)."""
    open_at: clock_time
    close_at: clock_time
    slot_minutes: int
    consultants: int
    lead_minutes: int                   # đặt / đổi / huỷ trước ít nhất
    max_days_ahead: int
    max_active_per_customer: int


@dataclass(frozen=True)
class ShopSettings:
    shop: ShopInfo
    shipping: ShippingInfo
    booking: BookingRules


def _hhmm(value: str) -> clock_time:
    h, m = str(value).split(":")
    return clock_time(int(h), int(m))


def _positive(value, name: str) -> int:
    number = int(value)
    if number <= 0:
        raise ValueError(f"booking.{name} phải lớn hơn 0")
    return number


def parse(data: dict) -> ShopSettings:
    """Phần `data` của `GET /shop` -> `ShopSettings`. Thiếu trường hay sai kiểu thì báo ValueError, không tự đoán giá trị."""
    try:
        shop, shipping, booking = data["shop"], data["shipping"], data["booking"]
        rules = BookingRules(
            open_at=_hhmm(booking["open"]), close_at=_hhmm(booking["close"]),
            slot_minutes=_positive(booking["slotMinutes"], "slotMinutes"), consultants=_positive(booking["consultants"], "consultants"),
            lead_minutes=int(booking["leadMinutes"]), max_days_ahead=_positive(booking["maxDaysAhead"], "maxDaysAhead"),
            max_active_per_customer=_positive(booking["maxActivePerCustomer"], "maxActivePerCustomer"))
        if rules.open_at >= rules.close_at:
            raise ValueError("booking.open phải trước booking.close")
        return ShopSettings(
            shop=ShopInfo(name=str(shop["name"]).strip(), address=str(shop["address"]).strip(), hotline=str(shop.get("hotline") or "").strip(),
                          email=str(shop.get("email") or "").strip(), maps_url=str(shop.get("mapsUrl") or "").strip(),
                          opening_hours=str(shop.get("openingHours") or "").strip(), website_url=str(shop.get("websiteUrl") or "").strip()),
            shipping=ShippingInfo(inner_hcm_fee=int(shipping["innerHcmFee"]), nationwide_fee=int(shipping["nationwideFee"]),
                                  free_shipping_threshold=int(shipping["freeShippingThreshold"])),
            booking=rules)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"cài đặt cửa hàng thiếu hoặc sai trường: {exc}") from None


def fetch_from_bff(base_url: str, *, timeout: float = TIMEOUT_SECONDS, client: httpx.Client | None = None) -> dict:
    """Gọi `GET {base_url}/shop`, trả phần `data`. Lỗi mạng / HTTP / phản hồi `success: false` đều là ngoại lệ."""
    url = f"{base_url.rstrip('/')}/shop"
    response = (client.get(url, timeout=timeout) if client is not None
                else httpx.get(url, timeout=timeout, headers={"Accept": "application/json"}))
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict) or body.get("success") is False or not isinstance(body.get("data"), dict):
        raise ValueError(f"BFF trả phản hồi không dùng được cho {url}: {str(body)[:200]}")
    return body["data"]


class ShopSettingsSource:
    """Bản cài đặt đọc được gần nhất và lúc cần hỏi lại. An toàn khi nhiều luồng cùng gọi: chỉ một luồng hỏi BFF, các luồng khác
    chờ kết quả đó (tối đa một lần hết hạn kết nối)."""

    def __init__(self, fetch: Callable[[], dict], *, ttl: float = TTL_SECONDS, retry: float = RETRY_SECONDS,
                 clock: Callable[[], float] = time.monotonic):
        self._fetch, self._ttl, self._retry, self._clock = fetch, ttl, retry, clock
        self._value: ShopSettings | None = None
        self._next_fetch = 0.0
        self._lock = threading.Lock()

    def get(self) -> ShopSettings | None:
        with self._lock:
            now = self._clock()
            if self._value is not None and now < self._next_fetch:
                return self._value
            try:
                value = parse(self._fetch())
            except Exception as exc:
                if self._value is None:          # chưa từng đọc được: không ghi nhớ lỗi, lần sau hỏi lại ngay
                    log.warning(f"[shop-settings] chưa đọc được cài đặt cửa hàng ({type(exc).__name__}: {exc})")
                    return None
                log.warning(f"[shop-settings] đọc cài đặt lỗi ({type(exc).__name__}: {exc}) — dùng tiếp bản đọc được gần nhất")
                self._next_fetch = now + self._retry
                return self._value
            self._value, self._next_fetch = value, now + self._ttl
            return value


@lru_cache
def source() -> ShopSettingsSource:
    url = get_settings().shop_api_url
    return ShopSettingsSource(lambda: fetch_from_bff(url))


def current() -> ShopSettings | None:
    """Cài đặt cửa hàng hiện hành; None = chưa từng đọc được từ BFF (người gọi tự nói "chưa có thông tin")."""
    return source().get()


def shop_name() -> str:
    """Tên cửa hàng cho câu trả lời soạn sẵn; chưa đọc được cài đặt thì gọi chung là "cửa hàng"."""
    settings = current()
    return settings.shop.name if settings and settings.shop.name else SHOP_FALLBACK_NAME
