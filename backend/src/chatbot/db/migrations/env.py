"""Môi trường Alembic: chạy migration SQL thô bằng tài khoản admin (Settings.postgres_uri)."""
from __future__ import annotations

from alembic import context
from sqlalchemy import create_engine, pool

from chatbot.core.config import get_settings

config = context.config


def _url() -> str:
    # `chatbot migrate --database-url ...` truyền URL qua config.attributes; mặc định là Settings.postgres_uri
    url = config.attributes.get("database_url") or get_settings().postgres_uri
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]    # driver psycopg 3, không phải psycopg2
    return url


def run_migrations_offline() -> None:
    context.configure(url=_url(), literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=None)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
