"""Checkpointer bền trên PostgreSQL cho LangGraph: hội thoại và thẻ xác nhận đang chờ sống qua lần khởi động lại."""
from __future__ import annotations

import atexit
import logging

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

from chatbot.core.config import get_settings
from chatbot.db.postgres import make_pool

log = logging.getLogger(__name__)

_saver = None


def ensure_database() -> None:
    """Tạo database của LangGraph (tên lấy từ LANGGRAPH_PG_URI) nếu cụm PostgreSQL chưa có. Chạy bằng tài khoản admin, ở chế độ
    autocommit vì CREATE DATABASE không chạy được bên trong transaction."""
    settings = get_settings()
    name = conninfo_to_dict(settings.langgraph_pg_uri)["dbname"]
    with psycopg.connect(settings.postgres_uri, autocommit=True) as conn:
        if conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone() is None:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
            log.info(f"Đã tạo database {name}")


def make_checkpointer():
    """PostgresSaver trên db `langgraph` (LANGGRAPH_PG_URI). Trả None nếu không nối được — tầng gọi dùng InMemorySaver."""
    global _saver
    if _saver is not None:
        return _saver
    uri = get_settings().langgraph_pg_uri
    try:
        from langgraph.checkpoint.postgres import PostgresSaver
        from psycopg.rows import dict_row

        # Ba tham số kết nối docs LangGraph yêu cầu khi tự tạo pool: autocommit (để .setup() tạo bảng),
        # prepare_threshold=0 và row_factory=dict_row (PostgresSaver truy cập cột theo tên).
        pool = make_pool(uri, max_size=8, timeout=10, autocommit=True, prepare_threshold=0, row_factory=dict_row)
        atexit.register(pool.close)                     # đóng pool trước khi interpreter dừng các luồng nền của nó
        saver = PostgresSaver(pool)
        saver.setup()                                   # idempotent: tạo bảng checkpoint ở lần chạy đầu
        _saver = saver
        return saver
    except Exception as exc:
        log.warning(f"Không dùng được PostgresSaver ({type(exc).__name__}: {exc}) — tạm dùng InMemorySaver (mất khi restart)")
        return None
