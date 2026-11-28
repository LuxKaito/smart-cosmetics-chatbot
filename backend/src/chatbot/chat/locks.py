"""Khoá "mỗi hội thoại chỉ chạy MỘT lượt tại một thời điểm".

Hai lượt cùng đọc một thẻ xác nhận đang chờ sẽ cùng chạy tiếp và thực thi thao tác ghi hai lần (đặt trùng lịch), nên lượt
thứ hai tới trong lúc lượt đầu còn chạy phải bị từ chối. Khoá đặt ở Redis (`SET NX` kèm hạn, qua `redis.lock`) để đúng cả
khi `api` chạy nhiều bản sao; trong một tiến trình còn có thêm một tập hợp cục bộ, dùng một mình khi không có Redis
(CLI, bộ đánh giá) hoặc khi Redis đang lỗi.
"""
from __future__ import annotations

import logging
import threading

import redis
from redis.exceptions import LockError, RedisError

log = logging.getLogger(__name__)

LOCK_PREFIX = "chat:turn:"
# Hạn của khoá ở Redis: dài hơn lượt chạy lâu nhất (8 lượt gọi model, mỗi lượt tối đa GEMINI_TIMEOUT giây). Tiến trình chết
# giữa lượt thì khoá tự hết hạn sau bấy nhiêu giây thay vì khoá hội thoại mãi mãi.
LOCK_TTL_SECONDS = 600


class ThreadLocks:
    def __init__(self, client: redis.Redis | None = None, ttl: float = LOCK_TTL_SECONDS):
        self._redis = client
        self._ttl = ttl
        self._local: set[str] = set()
        self._shared: dict[str, redis.lock.Lock] = {}
        self._guard = threading.Lock()

    def claim(self, key: str) -> bool:
        """Giữ quyền chạy lượt của một hội thoại; False nếu hội thoại đó đang có lượt chạy dở (ở tiến trình này hoặc bản sao khác)."""
        with self._guard:
            if key in self._local:
                return False
            self._local.add(key)
        if self._redis is None:
            return True
        # thread_local=False: lượt được giữ ở luồng nhận request nhưng trả ở luồng chạy lượt.
        lock = self._redis.lock(LOCK_PREFIX + key, timeout=self._ttl, blocking=False, thread_local=False)
        try:
            acquired = lock.acquire()
        except RedisError as exc:
            log.warning(f"Redis lỗi khi giữ khoá hội thoại ({type(exc).__name__}) — chỉ dùng khoá trong tiến trình cho lượt này")
            return True
        if not acquired:
            with self._guard:
                self._local.discard(key)
            return False
        with self._guard:
            self._shared[key] = lock
        return True

    def release(self, key: str) -> None:
        with self._guard:
            self._local.discard(key)
            lock = self._shared.pop(key, None)
        if lock is None:
            return
        try:
            lock.release()
        except LockError:
            pass                                          # khoá đã tự hết hạn
        except RedisError as exc:
            log.warning(f"Redis lỗi khi trả khoá hội thoại ({type(exc).__name__}) — khoá tự hết hạn sau {self._ttl:.0f} giây")

    def is_busy(self, key: str) -> bool:
        with self._guard:
            if key in self._local:
                return True
        if self._redis is None:
            return False
        try:
            return bool(self._redis.exists(LOCK_PREFIX + key))
        except RedisError:
            return False
