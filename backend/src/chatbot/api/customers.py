"""Truy vấn khách hàng cho tầng xác thực (đọc bảng `customers` bằng pool của ứng dụng)."""
from __future__ import annotations

from psycopg_pool import ConnectionPool


def find_customer(pool: ConnectionPool, customer_id: str) -> dict | None:
    with pool.connection() as conn:
        return conn.execute("SELECT customer_id, full_name FROM customers WHERE customer_id = %s", (customer_id,)).fetchone()
