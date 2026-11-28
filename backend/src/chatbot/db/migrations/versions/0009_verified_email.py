"""Email nhận thư do khách tự thêm và xác minh bằng mã 6 số; thư lịch hẹn CHỈ gửi tới email đã xác minh.

- `customers.notify_email` + `notify_email_verified_at`: địa chỉ khách đã chứng minh là của mình. Cột `customers.email` (dữ liệu mẫu,
  tên miền thật) không bao giờ được dùng làm người nhận nữa.
- `email_verifications`: mã đang chờ của từng khách (chỉ lưu băm), hạn, số lần nhập sai, số thư mã đã gửi trong ngày. Dòng được giữ lại
  sau khi xác minh xong để giới hạn gửi theo ngày vẫn đúng.
- `appointments.email_status` thêm `skipped`: khách chưa có email đã xác minh -> không gửi thư, và `notify-retry` không thử lại.
- `booking_rw` (role của API và của MCP server đặt lịch) được đọc, ghi hai cột mới của `customers` và bảng `email_verifications`;
  vẫn không ghi được cột nào khác của `customers`.

Revision ID: 0009
Revises: 0008
"""
import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def _run(*statements: str) -> None:
    for sql in statements:
        op.execute(sa.text(sql.replace(":", r"\:")))


def upgrade() -> None:
    _run(
        "ALTER TABLE customers ADD COLUMN IF NOT EXISTS notify_email TEXT",
        "ALTER TABLE customers ADD COLUMN IF NOT EXISTS notify_email_verified_at TIMESTAMPTZ",
        """
        CREATE TABLE IF NOT EXISTS email_verifications (
            customer_id  TEXT PRIMARY KEY REFERENCES customers (customer_id) ON DELETE CASCADE,
            email        TEXT NOT NULL,
            code_hash    TEXT NOT NULL,                       -- HMAC của mã; rỗng = không còn mã nào đang chờ
            expires_at   TIMESTAMPTZ NOT NULL,
            attempts     INT NOT NULL DEFAULT 0,             -- số lần nhập sai của mã hiện tại
            sent_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            sends_day    DATE NOT NULL DEFAULT CURRENT_DATE,
            sends_count  INT NOT NULL DEFAULT 0              -- số thư mã đã gửi trong `sends_day`
        )""",
        "CREATE INDEX IF NOT EXISTS idx_email_verifications_day ON email_verifications (sends_day)",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON email_verifications TO app_rw, booking_rw",
        "GRANT SELECT (notify_email, notify_email_verified_at), UPDATE (notify_email, notify_email_verified_at) ON customers TO booking_rw",
        "ALTER TABLE appointments DROP CONSTRAINT IF EXISTS appointments_email_status_check",
        "ALTER TABLE appointments ADD CONSTRAINT appointments_email_status_check "
        "CHECK (email_status IN ('pending', 'sent', 'dry_run', 'failed', 'skipped'))",
    )


def downgrade() -> None:
    _run(
        "UPDATE appointments SET email_status = 'failed' WHERE email_status = 'skipped'",
        "ALTER TABLE appointments DROP CONSTRAINT IF EXISTS appointments_email_status_check",
        "ALTER TABLE appointments ADD CONSTRAINT appointments_email_status_check "
        "CHECK (email_status IN ('pending', 'sent', 'dry_run', 'failed'))",
        "REVOKE SELECT (notify_email, notify_email_verified_at), UPDATE (notify_email, notify_email_verified_at) ON customers FROM booking_rw",
        "DROP TABLE IF EXISTS email_verifications",
        "ALTER TABLE customers DROP COLUMN IF EXISTS notify_email_verified_at",
        "ALTER TABLE customers DROP COLUMN IF EXISTS notify_email",
    )
