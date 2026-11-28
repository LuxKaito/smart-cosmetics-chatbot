"""Điểm vào của server: `fastapi dev` / `uvicorn chatbot.main:app`.

Tài nguyên dùng chung (cấu hình, pool PostgreSQL, checkpointer, agent, ChatService, BookingService, driver Neo4j, Redis)
được tạo MỘT lần trong `lifespan` và đóng khi server dừng; request lấy chúng qua dependency (`chatbot/api/deps.py`).
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager

import redis
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from neo4j import GraphDatabase
from psycopg.rows import dict_row

from chatbot.api.errors import register_exception_handlers
from chatbot.api.router import build_api_router
from chatbot.core.config import Settings, get_settings
from chatbot.core.logging import configure_logging
from chatbot.core.security import require_jwt_secret
from chatbot.db.postgres import make_pool
from chatbot.knowledge.client import close_graph

log = logging.getLogger(__name__)


def _warm_up() -> None:
    """Nạp trước các thứ chậm (kết nối Neo4j, model embedding, hai model ảnh của khung chat, MCP server đặt lịch) để request
    đầu tiên không phải chờ."""
    from chatbot.knowledge.client import get_embeddings, get_graph
    from chatbot.mcp.client import client
    from chatbot.vision.products import kind_model, search_model

    get_graph()
    get_embeddings()
    try:
        kind_model()
        search_model()
    except Exception as exc:
        log.warning(f"warm-up: chưa nạp được model ảnh ({type(exc).__name__}); sẽ nạp ở lần gọi đầu")
    try:
        client("booking").list_tools()
    except Exception as exc:
        log.warning(f"warm-up: MCP đặt lịch chưa sẵn sàng ({type(exc).__name__})")


def _resolve_checkpointer(settings: Settings, feats: set[str]):
    """Checkpointer của server khi bên gọi không đưa sẵn. Lớp `checkpoint` bật thì phải là PostgresSaver: không dựng được thì
    server KHÔNG khởi động, trừ APP_ENV=dev — ở đó chạy tạm bằng InMemorySaver, báo to trong log và ở /ready."""
    from langgraph.checkpoint.memory import InMemorySaver

    from chatbot.db import checkpointer as durable

    if "checkpoint" not in feats:
        return InMemorySaver()
    saver = durable.make_checkpointer()
    if saver is not None:
        return saver
    problem = "Lớp `checkpoint` đang bật nhưng không dùng được PostgresSaver (kiểm tra LANGGRAPH_PG_URI và database `langgraph`)"
    if not settings.is_dev:
        raise RuntimeError(f"{problem}. Server không khởi động với nơi lưu hội thoại tạm thời; chỉ APP_ENV=dev mới được chạy tạm.")
    log.error(f"⚠⚠⚠ {problem}. APP_ENV=dev nên CHẠY TẠM bằng InMemorySaver: hội thoại và thẻ xác nhận đang chờ SẼ MẤT khi "
              "server khởi động lại; /ready báo checkpointer=false cho tới khi sửa xong và khởi động lại.")
    return InMemorySaver()


def _build_services(settings: Settings, model, checkpointer, features, cache: redis.Redis, pool) -> dict:
    from chatbot.agent.builder import build_agent
    from chatbot.agent.features import features as configured_features
    from chatbot.booking.service import BookingService
    from chatbot.chat.cards import product_cards
    from chatbot.chat.locks import ThreadLocks
    from chatbot.chat.service import ChatService, config_tag
    from chatbot.chat.threads import ThreadIndex
    from chatbot.knowledge.client import get_graph
    from chatbot.mcp.client import toolbox_binary
    from chatbot.memory.writer import write_memory

    feats = configured_features() if features is None else set(features)
    durable_checkpoints = checkpointer is None and "checkpoint" in feats
    if checkpointer is None:
        checkpointer = _resolve_checkpointer(settings, feats)
    if "orders" in feats and not settings.mcp_toolbox_url and not toolbox_binary().is_file():
        log.error(f"⚠ Chưa có MCP Toolbox ở {toolbox_binary()}: tool đơn hàng sẽ báo lỗi cho tới khi tải file này về (docs/1-cai-dat-va-van-hanh.md, mục 7).")
    agent = build_agent(model=model, checkpointer=checkpointer, features=feats)
    chat = ChatService(agent, write_memory=write_memory if "memory" in feats else None, config_tag=config_tag(feats),
                       locks=ThreadLocks(cache), cards=lambda names: product_cards(get_graph(), pool, names),
                       threads=ThreadIndex(pool))
    # Bộ test đưa model kịch bản vào thì không được gọi Gemini thật ở bất cứ đâu, kể cả lời giải thích phân tích da.
    skin_explain = None
    if settings.skin_explain and model is None:
        from chatbot.skin.explain import explain as skin_explain
    return {"chat_service": chat, "booking": BookingService(), "checkpointer": checkpointer,
            "durable_checkpoints": durable_checkpoints, "skin_explain": skin_explain}


def create_app(settings: Settings | None = None, *, model=None, checkpointer=None, features: set[str] | None = None) -> FastAPI:
    """`model` / `checkpointer` / `features` chuyển thẳng cho `build_agent` (bộ test đưa model kịch bản + InMemorySaver);
    server thật gọi `create_app()` không đối số và lấy mọi thứ từ cấu hình."""
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[dict]:
        configure_logging(json=True)
        require_jwt_secret(cfg.jwt_secret)               # trước khi mở bất cứ tài nguyên nào
        async with AsyncExitStack() as resources:        # khởi động lỗi giữa chừng thì những gì đã mở vẫn được đóng
            pool = make_pool(cfg.booking_pg_uri, max_size=4, timeout=5, autocommit=True, row_factory=dict_row)
            resources.callback(pool.close)
            neo4j = GraphDatabase.driver(cfg.neo4j_uri, auth=(cfg.neo4j_username, cfg.neo4j_password), connection_timeout=3)
            resources.callback(neo4j.close)
            cache = redis.Redis.from_url(cfg.redis_url, socket_connect_timeout=2, socket_timeout=2)
            resources.callback(cache.close)
            resources.callback(close_graph)              # driver Neo4j mà agent dùng (mở ở lần truy vấn đầu tiên)
            if cfg.warmup:
                await asyncio.to_thread(_warm_up)
            services = await asyncio.to_thread(_build_services, cfg, model, checkpointer, features, cache, pool)
            log.info(f"API sẵn sàng (APP_ENV={cfg.app_env})")
            try:
                yield {"settings": cfg, "pool": pool, "neo4j": neo4j, "redis": cache, **services}
            finally:
                await asyncio.to_thread(services["chat_service"].flush_memory)       # chờ memory-writer ghi nốt

    app = FastAPI(title=f"{cfg.shop_name} — Trợ lý tư vấn", version="1.0.0", lifespan=lifespan)
    if settings is not None:
        app.dependency_overrides[get_settings] = lambda: cfg
    app.add_middleware(CORSMiddleware, allow_origins=[cfg.frontend_url], allow_methods=["*"],
                       allow_headers=["Authorization", "Content-Type"])
    register_exception_handlers(app)
    app.include_router(build_api_router(dev=cfg.is_dev))
    return app


app = create_app()
