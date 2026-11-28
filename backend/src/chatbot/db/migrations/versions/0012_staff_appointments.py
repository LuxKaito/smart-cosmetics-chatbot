"""Màn hình lịch hẹn của nhân viên cửa hàng (/api/v1/staff/appointments) hiện số điện thoại của khách để gọi khi khách đến
muộn: role `booking_rw` (pool của API và MCP server đặt lịch) được đọc thêm ĐÚNG cột `customers.phone`.

Số điện thoại chỉ đi ra qua route /staff/* (token nhân viên); `BookingService._public` — dạng trả cho agent / LLM — không có
cột này. `chatbot_ro` vẫn không thấy phone / email.

Từ phiên bản này mã lịch hẹn mới có dạng LH-YYYYMMDD-NNN (mã LB-YYYYMMDD-NNN đã cấp vẫn hợp lệ); cột appointment_id không đổi.

Revision ID: 0012
Revises: 0011
"""
import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("GRANT SELECT (phone) ON customers TO booking_rw"))


def downgrade() -> None:
    op.execute(sa.text("REVOKE SELECT (phone) ON customers FROM booking_rw"))
