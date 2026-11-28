"""Trạng thái thanh toán của đơn (Đợt 3): ai-bridge ghi từ sự kiện đơn của cửa hàng (`paymentStatus`, `refundRequired`).

- `orders.payment_status`: mã của cửa hàng UNPAID | PENDING | PAID | FAILED | CANCELLED; NULL = đơn lịch sử nạp từ dữ liệu gốc,
  chưa có thông tin. Tool đơn hàng (mcp-toolbox/tools.yaml) đổi sang nhãn tiếng Việt khi đọc.
- `orders.refund_required`: đơn đã huỷ sau khi khách đã trả tiền, cửa hàng đang phải hoàn tiền. Mặc định false.

Quyền: `chatbot_ro` có SELECT trên cả bảng `orders`, `app_rw` (ai-bridge) có toàn quyền (0001) — cột mới tự có quyền.

Thứ tự triển khai: chạy migration này TRƯỚC khi chạy ai-bridge mới (câu INSERT / UPDATE có hai cột mới) và trước khi dùng
tools.yaml mới; 0014 và 0015 có thể chạy cùng một lần `chatbot migrate` (sau bước chép lịch hẹn).

Revision ID: 0015
Revises: 0014
"""
import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

PAYMENT_STATUSES = ("UNPAID", "PENDING", "PAID", "FAILED", "CANCELLED")


def upgrade() -> None:
    statuses = ", ".join(f"'{s}'" for s in PAYMENT_STATUSES)
    for sql in (
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS payment_status TEXT",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS refund_required BOOLEAN NOT NULL DEFAULT false",
        "ALTER TABLE orders DROP CONSTRAINT IF EXISTS orders_payment_status_check",
        f"ALTER TABLE orders ADD CONSTRAINT orders_payment_status_check CHECK (payment_status IS NULL OR payment_status IN ({statuses}))",
    ):
        op.execute(sa.text(sql))


def downgrade() -> None:
    for sql in (
        "ALTER TABLE orders DROP CONSTRAINT IF EXISTS orders_payment_status_check",
        "ALTER TABLE orders DROP COLUMN IF EXISTS refund_required",
        "ALTER TABLE orders DROP COLUMN IF EXISTS payment_status",
    ):
        op.execute(sa.text(sql))
