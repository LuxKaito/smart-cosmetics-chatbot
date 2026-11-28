"""Middleware gọi model cho Advisor: xoay key khi lỗi gắn với key, chuyển model dự phòng khi nhà cung cấp quá tải."""
from __future__ import annotations

import logging
import time
from collections.abc import Callable

from langchain.agents.middleware import ModelRequest, ModelResponse, wrap_model_call

from chatbot.llm.key_pool import KeyPool, KeysExhausted, is_key_error, is_overload_error

log = logging.getLogger(__name__)


def make_gemini_failover(pool_of: Callable[[str], KeyPool], models: list[str], build: Callable[[str, str], object],
                         overload_pause: float = 60):
    """Middleware `wrap_model_call` đặt trong cùng danh sách (ngay quanh lần gọi model thật).

    `models`: model chính trước, model dự phòng sau; `pool_of(model_name)` là bể key của model đó; `build(model_name, api_key)`
    dựng chat model, mỗi cặp một lần.
    Lỗi gắn với key (429 / 402 / 403) -> key kế tiếp của cùng model; Google quá tải (503 / 500 / 504 / quá hạn) -> sang model kế
    tiếp ngay; lỗi khác -> báo lỗi luôn. Model vừa báo quá tải bị xếp cuối trong `overload_pause` giây để các lượt sau không phải
    chờ nó báo lỗi lại.
    """
    cache: dict[tuple[str, int], object] = {}
    paused: dict[str, float] = {}

    def order() -> list[str]:
        now = time.monotonic()
        ready = [m for m in models if paused.get(m, 0.0) <= now]
        return ready + [m for m in models if m not in ready]

    @wrap_model_call
    def gemini_failover(request: ModelRequest, handler: Callable[[ModelRequest], ModelResponse]) -> ModelResponse:
        last: BaseException | None = None
        for model_name in order():
            pool = pool_of(model_name)
            for idx in pool.order(model_name):
                model = cache.get((model_name, idx)) or cache.setdefault((model_name, idx), build(model_name, pool.keys[idx]))
                try:
                    return handler(request.override(model=model))
                except Exception as exc:
                    last = exc
                    if is_key_error(exc):
                        pool.failed(model_name, idx, exc)
                        log.info(f"🔑 {model_name} · key #{idx + 1} lỗi ({type(exc).__name__}) — đổi key · {pool.status(model_name)}")
                        continue
                    if is_overload_error(exc):
                        log.warning(f"⚠ {model_name} quá tải ({type(exc).__name__}) — chuyển model dự phòng")
                        paused[model_name] = time.monotonic() + overload_pause
                        break
                    raise
        raise last or KeysExhausted(f"Không còn key nào dùng được cho {', '.join(models)}")

    return gemini_failover
