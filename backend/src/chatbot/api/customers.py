"""Truy vấn khách hàng cho tầng xác thực (đọc bảng `customers` bằng pool của ứng dụng)."""
from __future__ import annotations

from psycopg_pool import ConnectionPool

# Ghi chú hiển thị cho khách mẫu; mã không có trong bảng thì không có ghi chú.
DEMO_NOTES = {
    "KH0169": "mua nhiều đồ chăm sóc da mặt",
    "KH0164": "nước hoa và chăm sóc tóc",
    "KH0018": "khách mới, chưa có đơn",
    "KH0401": "khách thử đặt lịch (email thật)",
}


def find_customer(pool: ConnectionPool, customer_id: str) -> dict | None:
    with pool.connection() as conn:
        return conn.execute("SELECT customer_id, full_name FROM customers WHERE customer_id = %s", (customer_id,)).fetchone()


def demo_customers(pool: ConnectionPool, customer_ids: list[str]) -> list[dict]:
    """Tên lấy từ bảng `customers`; kết quả theo thứ tự của `customer_ids`, mã không tồn tại bị bỏ qua."""
    with pool.connection() as conn:
        rows = conn.execute("SELECT customer_id, full_name FROM customers WHERE customer_id = ANY(%s)", (customer_ids,)).fetchall()
    by_id = {r["customer_id"]: r for r in rows}
    return [{**by_id[cid], "note": DEMO_NOTES.get(cid, "")} for cid in customer_ids if cid in by_id]
