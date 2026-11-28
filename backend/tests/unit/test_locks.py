"""Khoá "mỗi hội thoại một lượt": đúng giữa hai bản sao của api (Redis thật của docker compose) và vẫn chạy khi không có Redis."""
import threading
import uuid

import redis

from chatbot.chat.locks import LOCK_PREFIX, ThreadLocks
from chatbot.core.config import get_settings


def test_a_thread_runs_one_turn_at_a_time_across_api_replicas():
    client = redis.Redis.from_url(get_settings().redis_url)
    first, second = ThreadLocks(client), ThreadLocks(client)             # hai bản sao của api dùng chung một Redis
    key = f"test:{uuid.uuid4().hex}"
    try:
        assert first.claim(key) is True
        assert first.claim(key) is False and second.claim(key) is False   # đang chạy: cả bản sao kia cũng bị từ chối
        assert second.is_busy(key) is True
        assert 0 < client.ttl(LOCK_PREFIX + key) <= 600                   # khoá có hạn: tiến trình chết thì tự mở

        releasing = threading.Thread(target=first.release, args=(key,))   # lượt được trả ở luồng khác với luồng đã giữ
        releasing.start()
        releasing.join()
        assert second.is_busy(key) is False and second.claim(key) is True
    finally:
        first.release(key)
        second.release(key)
        client.close()


def test_the_lock_works_in_process_without_redis_and_when_redis_is_down():
    unreachable = redis.Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2)
    for locks in (ThreadLocks(), ThreadLocks(unreachable)):
        assert locks.claim("k") is True and locks.claim("k") is False and locks.is_busy("k") is True
        locks.release("k")
        assert locks.is_busy("k") is False and locks.claim("k") is True
        locks.release("k")
