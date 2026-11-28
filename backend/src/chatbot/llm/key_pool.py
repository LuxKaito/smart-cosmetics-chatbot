"""Bể API key của model: chọn key, đánh dấu key nghỉ / hết hạn mức ngày / bị từ chối, và phân loại lỗi.

Free tier tính hạn mức theo project và theo model: mỗi key thuộc một project nên N key = N lần hạn mức. Thông báo 429 của Google
cho biết hạn mỗi phút (key nghỉ GEMINI_COOLDOWN giây) hay hạn mỗi ngày (key bị bỏ cho model đó tới 0 giờ giờ Thái Bình Dương).
Lỗi của khoá (429, 402, 403, key sai) -> thử key khác cùng model; lỗi phía Google (503, 500, 504, quá hạn, mất kết nối) -> key
nào cũng gặp, nên chuyển sang model dự phòng.
Model gọi qua cổng Beeknoee (tên có tiền tố `beeknoee:`) dùng bể riêng chỉ có key Beeknoee: lỗi của key đó không được đánh
dấu nhầm lên các key Google.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from chatbot.core.config import get_settings

BEEKNOEE = "beeknoee:"                     # tiền tố tên model gọi qua cổng Beeknoee


def _text(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}".lower()


class KeysExhausted(RuntimeError):
    """Mọi key của model đã hết hạn mức ngày / bị từ chối — không còn key nào để thử."""


def _status(exc: BaseException) -> int | None:
    """Mã HTTP mà thư viện gắn vào lỗi (lỗi của cổng Beeknoee qua thư viện openai). None = phải đọc trong thông báo lỗi."""
    code = getattr(exc, "status_code", None)
    return code if isinstance(code, int) else None


def is_quota_error(exc: BaseException) -> bool:
    if isinstance(exc, KeysExhausted):
        return True
    if (code := _status(exc)) is not None:
        return code == 429
    t = _text(exc)
    return "429" in t or "resource_exhausted" in t or "quota" in t or "rate limit" in t


def is_daily_quota_error(exc: BaseException) -> bool:
    t = _text(exc)
    return is_quota_error(exc) and ("per day" in t or "perday" in t)


def next_quota_reset() -> datetime:
    """Lần làm mới hạn mức ngày kế tiếp của Gemini: 0 giờ giờ Thái Bình Dương."""
    pt = datetime.fromtimestamp(time.time(), ZoneInfo("America/Los_Angeles"))
    return (pt + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)


def is_denied_error(exc: BaseException) -> bool:
    """Key không dùng được nữa: project bị từ chối quyền (403), hết tiền / chưa bật thanh toán (402), key sai.
    Hết hạn mức (429) KHÔNG phải bị từ chối, dù thông báo của Google có câu "check your plan and billing details"."""
    if (code := _status(exc)) is not None:
        return code in (401, 402, 403)
    t = _text(exc)
    if "429" in t or "resource_exhausted" in t:
        return False
    return any(s in t for s in ("403", "permission_denied", "402", "payment_required", "billing", "api key not valid", "api_key_invalid"))


def is_key_error(exc: BaseException) -> bool:
    """Lỗi gắn với key -> thử key khác của cùng model."""
    return is_quota_error(exc) or is_denied_error(exc)


# Tên lỗi của httpx và thông điệp của hệ điều hành khi kết nối tới Google bị đóng trước khi có phản hồi.
_DROPPED_CONNECTION = ("readerror", "connecterror", "connectionerror", "remoteprotocolerror", "connection reset", "forcibly closed",
                       "server disconnected", "unexpected_eof_while_reading")


def is_overload_error(exc: BaseException) -> bool:
    """Lỗi phía Google: model quá tải (503), lỗi máy chủ (500), quá hạn (504 / timeout), kết nối bị ngắt giữa chừng.
    Lỗi do chính request (400 INVALID_ARGUMENT) thì model nào cũng hỏng như nhau -> không phải lỗi quá tải."""
    if (code := _status(exc)) is not None:
        return code >= 500
    t = _text(exc)
    if "invalid_argument" in t or "400 " in t:
        return False
    return any(s in t for s in ("503", "unavailable", "500 internal", "internal error", "504", "524", "deadline_exceeded",
                                "timeout", "timed out", *_DROPPED_CONNECTION))


class KeyPool:
    """Trạng thái nghỉ / hết hạn mức ngày / bị từ chối của từng (model, key). Dùng chung cho Advisor, Evaluator và memory-writer."""

    def __init__(self, keys: list[str]):
        self.keys = [k for k in keys if k]
        self._cool: dict[tuple[str, int], float] = {}
        self._spent: dict[tuple[str, int], float] = {}        # (model, key) -> thời điểm hạn mức ngày làm mới
        self._denied: set[int] = set()
        self._next = 0
        self._lock = threading.Lock()
        self.cooldown = get_settings().gemini_cooldown

    def _usable(self, model: str, idx: int, now: float) -> bool:
        return idx not in self._denied and now >= self._spent.get((model, idx), 0)

    def order(self, model: str) -> list[int]:
        """Thứ tự key nên thử cho lần gọi này: round-robin, bỏ key hết hạn mức ngày / bị từ chối, key còn nghỉ xếp cuối."""
        with self._lock:
            n, now = len(self.keys), time.time()
            start, self._next = self._next, (self._next + 1) % max(n, 1)
            alive = [i for i in ((start + j) % n for j in range(n)) if self._usable(model, i, now)]
            ready = [i for i in alive if now - self._cool.get((model, i), 0) >= self.cooldown]
            return ready + [i for i in alive if i not in ready]

    def failed(self, model: str, idx: int, exc: BaseException) -> None:
        with self._lock:
            if is_daily_quota_error(exc):
                self._spent[(model, idx)] = next_quota_reset().timestamp()
            elif is_quota_error(exc):
                self._cool[(model, idx)] = time.time()
            elif is_denied_error(exc):
                self._denied.add(idx)                       # key bị từ chối / hết tiền -> bỏ key này cho MỌI model

    def spent(self, model: str) -> bool:
        """Không còn key nào dùng được cho model này trước giờ làm mới hạn mức."""
        now = time.time()
        return not any(self._usable(model, i, now) for i in range(len(self.keys)))

    def status(self, model: str) -> str:
        now = time.time()
        usable = [i for i in range(len(self.keys)) if self._usable(model, i, now)]
        cooling = sum(1 for i in usable if now - self._cool.get((model, i), 0) < self.cooldown)
        return (f"{len(usable) - cooling}/{len(self.keys)} key sẵn sàng ({cooling} đang nghỉ, "
                f"{len(self.keys) - len(usable)} hết hạn mức ngày / bị từ chối)")


_pools: dict[tuple, KeyPool] = {}


def get_pool(keys: list[str]) -> KeyPool:
    """Một bể cho mỗi bộ key trong cả tiến trình: agent được dựng lại (bộ test, bộ đánh giá) vẫn nhớ key nào đã cạn / bị từ chối."""
    return _pools.setdefault(tuple(keys), KeyPool(keys))


def default_pool() -> KeyPool:
    """Bể key theo cấu hình: GOOGLE_API_KEYS, hoặc một mình GOOGLE_API_KEY."""
    settings = get_settings()
    return get_pool(settings.google_api_keys or [settings.first_google_api_key])


def pool_for(model: str, rotate: bool = True) -> KeyPool:
    """Bể key phục vụ `model`: key Beeknoee cho model có tiền tố `beeknoee:`; còn lại là các key Google (`rotate=False`: chỉ
    key Google đầu tiên)."""
    settings = get_settings()
    if model.startswith(BEEKNOEE):
        return get_pool([settings.beeknoee_api_key])
    return default_pool() if rotate else get_pool([settings.first_google_api_key])


def call_rotating(pool: KeyPool, model_name: str, build: Callable[[str], object], call: Callable[[object], object]):
    """Gọi `call(build(api_key))` lần lượt qua các key cho tới khi thành công. Dùng cho Evaluator / memory-writer.
    Chỉ đổi key khi lỗi gắn với key; Google quá tải thì báo lỗi ngay (Evaluator bỏ qua lượt chấm, không chặn câu trả lời)."""
    last: BaseException | None = None
    for idx in pool.order(model_name):
        try:
            return call(build(pool.keys[idx]))
        except Exception as exc:
            if not is_key_error(exc):
                raise
            pool.failed(model_name, idx, exc)
            last = exc
    raise last or KeysExhausted(f"Không còn key Gemini nào dùng được cho {model_name}")
