"""Pool kết nối PostgreSQL (psycopg 3)."""
from __future__ import annotations

from psycopg_pool import ConnectionPool


def make_pool(uri: str, *, max_size: int = 8, timeout: float = 10, **connection_kwargs) -> ConnectionPool:
    """Pool đã mở sẵn; `connection_kwargs` được chuyển cho từng kết nối (autocommit, row_factory…)."""
    return ConnectionPool(uri, max_size=max_size, open=True, timeout=timeout, kwargs=connection_kwargs)
