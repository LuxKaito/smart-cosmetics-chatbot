"""Cài đặt cửa hàng (tên, địa chỉ, hotline, phí giao hàng, thanh toán, giờ nhận lịch và dịch vụ tư vấn…) do admin sửa trên trang
Cài đặt của cửa hàng.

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
class DayRange:
    """Số ngày giao hàng dự kiến (từ … đến …)."""
    min: int
    max: int

    @property
    def label(self) -> str:
        return f"{self.min} ngày" if self.min == self.max else f"{self.min}–{self.max} ngày"


@dataclass(frozen=True)
class ShippingInfo:
    inner_hcm_fee: int
    nationwide_fee: int
    free_shipping_threshold: int
    inner_provinces: tuple[str, ...] = ()       # tỉnh / thành tính phí "nội thành"
    inner_days: DayRange | None = None          # None = cài đặt chưa có số ngày giao
    nationwide_days: DayRange | None = None


@dataclass(frozen=True)
class BookingService:
    """Một dịch vụ tư vấn tại cửa hàng (`booking.services` của Cài đặt)."""
    code: str
    name: str
    minutes: int
    description: str = ""
    prepare: tuple[str, ...] = ()               # "chuẩn bị trước buổi hẹn"
    active: bool = True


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
    services: tuple[BookingService, ...] = ()   # mọi dịch vụ, kể cả đang tạm ngừng (xem `active_services`)

    @property
    def active_services(self) -> tuple[BookingService, ...]:
        return tuple(s for s in self.services if s.active)

    def service(self, code: str) -> BookingService | None:
        """Dịch vụ theo mã (kể cả đang tạm ngừng: lịch cũ vẫn hiện đúng tên); None nếu không có."""
        code = (code or "").strip()
        return next((s for s in self.services if s.code == code), None)


@dataclass(frozen=True)
class ShopSettings:
    shop: ShopInfo
    shipping: ShippingInfo
    booking: BookingRules
    payment_methods: tuple[str, ...] = ()       # phương thức đang bật, theo thứ tự cài đặt (cod, sepay…); rỗng = chưa có thông tin


def _hhmm(value: str) -> clock_time:
    h, m = str(value).split(":")
    return clock_time(int(h), int(m))


def _positive(value, name: str) -> int:
    number = int(value)
    if number <= 0:
        raise ValueError(f"booking.{name} phải lớn hơn 0")
    return number


def _days(value) -> DayRange | None:
    """`{min, max}` số ngày giao; thiếu hay sai thì None (không tự đặt ra số ngày)."""
    try:
        low, high = int(value["min"]), int(value["max"])
    except (KeyError, TypeError, ValueError):
        return None
    return DayRange(low, high) if 0 <= low <= high else None


def _services(value) -> tuple[BookingService, ...]:
    """`booking.services`: mục sai dạng bị bỏ qua từng mục (như dịch vụ booking của backend), thiếu cả nhóm thì rỗng."""
    out = []
    for item in value if isinstance(value, list) else []:
        try:
            code, name, minutes = str(item["code"]).strip(), str(item["name"]).strip(), int(item["minutes"])
        except (KeyError, TypeError, ValueError):
            continue
        if not code or not name or minutes <= 0:
            continue
        prepare = tuple(str(line).strip() for line in item.get("prepare") or [] if str(line).strip())
        out.append(BookingService(code=code, name=name, minutes=minutes, description=str(item.get("description") or "").strip(),
                                  prepare=prepare, active=item.get("active") is not False))
    return tuple(out)


def _payment_methods(value) -> tuple[str, ...]:
    methods = (value or {}).get("methods") if isinstance(value, dict) else None
    return tuple(name for name, enabled in methods.items() if enabled is True) if isinstance(methods, dict) else ()


def parse(data: dict) -> ShopSettings:
    """Phần `data` của `GET /shop` -> `ShopSettings`. Thiếu trường bắt buộc (tên, địa chỉ, phí ship, giờ nhận lịch) hay sai kiểu
    thì báo ValueError, không tự đoán giá trị. Các nhóm thêm sau (số ngày giao, dịch vụ tư vấn, phương thức thanh toán) thiếu
    thì để trống: một nhóm thiếu không làm mất cả bản cài đặt."""
    try:
        shop, shipping, booking = data["shop"], data["shipping"], data["booking"]
        rules = BookingRules(
            open_at=_hhmm(booking["open"]), close_at=_hhmm(booking["close"]),
            slot_minutes=_positive(booking["slotMinutes"], "slotMinutes"), consultants=_positive(booking["consultants"], "consultants"),
            lead_minutes=int(booking["leadMinutes"]), max_days_ahead=_positive(booking["maxDaysAhead"], "maxDaysAhead"),
            max_active_per_customer=_positive(booking["maxActivePerCustomer"], "maxActivePerCustomer"),
            services=_services(booking.get("services")))
        if rules.open_at >= rules.close_at:
            raise ValueError("booking.open phải trước booking.close")
        return ShopSettings(
            shop=ShopInfo(name=str(shop["name"]).strip(), address=str(shop["address"]).strip(), hotline=str(shop.get("hotline") or "").strip(),
                          email=str(shop.get("email") or "").strip(), maps_url=str(shop.get("mapsUrl") or "").strip(),
                          opening_hours=str(shop.get("openingHours") or "").strip(), website_url=str(shop.get("websiteUrl") or "").strip()),
            shipping=ShippingInfo(inner_hcm_fee=int(shipping["innerHcmFee"]), nationwide_fee=int(shipping["nationwideFee"]),
                                  free_shipping_threshold=int(shipping["freeShippingThreshold"]),
                                  inner_provinces=tuple(str(p).strip() for p in shipping.get("innerProvinces") or [] if str(p).strip()),
                                  inner_days=_days(shipping.get("innerDays")), nationwide_days=_days(shipping.get("nationwideDays"))),
            booking=rules, payment_methods=_payment_methods(data.get("payment")))
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"cài đặt cửa hàng thiếu hoặc sai trường: {exc}") from None


def fetch_from_bff(base_url: str, *, path: str = "shop", timeout: float = TIMEOUT_SECONDS, client: httpx.Client | None = None) -> dict:
    """Gọi `GET {base_url}/{path}` (mặc định `/shop`), trả phần `data`. Lỗi mạng / HTTP / phản hồi `success: false` đều là ngoại lệ."""
    url = f"{base_url.rstrip('/')}/{path.lstrip('/')}"
    response = (client.get(url, timeout=timeout) if client is not None
                else httpx.get(url, timeout=timeout, headers={"Accept": "application/json"}))
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict) or body.get("success") is False or not isinstance(body.get("data"), dict):
        raise ValueError(f"BFF trả phản hồi không dùng được cho {url}: {str(body)[:200]}")
    return body["data"]


class ShopSettingsSource[T]:
    """Bản đọc được gần nhất và lúc cần hỏi lại. An toàn khi nhiều luồng cùng gọi: chỉ một luồng hỏi BFF, các luồng khác
    chờ kết quả đó (tối đa một lần hết hạn kết nối). `parse` biến phần `data` thành giá trị (mặc định: cài đặt cửa hàng);
    cùng lớp này giữ voucher và bài chính sách (chatbot.core.shop_content)."""

    def __init__(self, fetch: Callable[[], dict], *, ttl: float = TTL_SECONDS, retry: float = RETRY_SECONDS,
                 clock: Callable[[], float] = time.monotonic, parse: Callable[[dict], T] | None = None, label: str = "cài đặt cửa hàng"):
        self._fetch, self._ttl, self._retry, self._clock = fetch, ttl, retry, clock
        self._parse: Callable[[dict], T] = parse or globals()["parse"]
        self._label = label
        self._value: T | None = None
        self._next_fetch = 0.0
        self._lock = threading.Lock()

    def get(self) -> T | None:
        with self._lock:
            now = self._clock()
            if self._value is not None and now < self._next_fetch:
                return self._value
            try:
                value = self._parse(self._fetch())
            except Exception as exc:
                if self._value is None:          # chưa từng đọc được: không ghi nhớ lỗi, lần sau hỏi lại ngay
                    log.warning(f"[shop-settings] chưa đọc được {self._label} ({type(exc).__name__}: {exc})")
                    return None
                log.warning(f"[shop-settings] đọc {self._label} lỗi ({type(exc).__name__}: {exc}) — dùng tiếp bản đọc được gần nhất")
                self._next_fetch = now + self._retry
                return self._value
            self._value, self._next_fetch = value, now + self._ttl
            return value


@lru_cache
def source() -> ShopSettingsSource[ShopSettings]:
    url = get_settings().shop_api_url
    return ShopSettingsSource(lambda: fetch_from_bff(url))


def current() -> ShopSettings | None:
    """Cài đặt cửa hàng hiện hành; None = chưa từng đọc được từ BFF (người gọi tự nói "chưa có thông tin")."""
    return source().get()


def shop_name() -> str:
    """Tên cửa hàng cho câu trả lời soạn sẵn; chưa đọc được cài đặt thì gọi chung là "cửa hàng"."""
    settings = current()
    return settings.shop.name if settings and settings.shop.name else SHOP_FALLBACK_NAME


def booking_services() -> tuple[BookingService, ...]:
    """Dịch vụ tư vấn đang nhận lịch theo cài đặt hiện hành; rỗng khi chưa đọc được cài đặt."""
    settings = current()
    return settings.booking.active_services if settings else ()


def find_service(code: str) -> BookingService | None:
    """Dịch vụ theo mã trong cài đặt hiện hành (kể cả đang tạm ngừng); None khi không có hoặc chưa đọc được cài đặt."""
    settings = current()
    return settings.booking.service(code) if settings else None


def services_line(services: tuple[BookingService, ...] | None = None) -> str:
    """'soi_da = Soi da… (30 phút); …' cho prompt và thông báo lỗi; rỗng khi không có dịch vụ nào."""
    items = booking_services() if services is None else services
    return "; ".join(f"{s.code} = {s.name} ({s.minutes} phút)" for s in items)
