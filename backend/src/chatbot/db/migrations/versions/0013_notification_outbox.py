"""Thư lịch hẹn chuyển sang dịch vụ `mail` của cửa hàng (transactional outbox); chatbot chỉ còn đồng bộ Google Calendar.

- `notification_outbox`: mỗi lần đặt / đổi / huỷ lịch ghi MỘT dòng, CÙNG transaction với lịch hẹn. `payload` là sự kiện
  `appointment-notification` của cửa hàng (mọi trường camelCase trừ `outboxId` = `id`). ai-bridge đọc các dòng `pending`
  (`FOR UPDATE SKIP LOCKED`), phát Kafka rồi đánh `published`; khách không có email -> dòng `skipped`, không phát.
- `appointments.calendar_status` (pending | synced | failed | skipped): trạng thái sự kiện trên Google Calendar của shop, tách
  khỏi `email_status`. Giá trị chép từ `email_status` cũ: sent -> synced, dry_run / skipped -> skipped, pending / failed giữ nguyên.
- `appointments.email_status` chỉ còn là trạng thái thư: pending (đang chờ ai-bridge) | queued (đã giao cho `mail`) | skipped
  (không có email). Dữ liệu cũ: sent -> queued; mọi giá trị khác -> skipped vì các lịch đó không có dòng outbox nên sẽ không
  bao giờ có thư (không để `pending` treo mãi).
- Bỏ hệ thống xác minh email riêng của chatbot: bảng `email_verifications`, cột `customers.notify_email`,
  `customers.notify_email_verified_at`. Thư gửi tới `customers.email` (email tài khoản cửa hàng, ai-bridge đồng bộ).
- Quyền: `booking_rw` (MCP server đặt lịch) chỉ INSERT outbox + USAGE trên sequence, không đọc lại được (không dùng RETURNING);
  `app_rw` (ai-bridge) SELECT, UPDATE outbox. `app_rw` đã có UPDATE trên cả bảng appointments từ 0002 (gồm `email_status`).

Thứ tự triển khai: build lại ai-bridge (không còn ghi `notify_email`) và image chatbot TRƯỚC khi chạy migration này.

Revision ID: 0013
Revises: 0012
"""
import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def _run(*statements: str) -> None:
    for sql in statements:
        op.execute(sa.text(sql.replace(":", r"\:")))     # text() hiểu ':tên' là tham số bind -> thoát dấu hai chấm


def upgrade() -> None:
    _run(
        """
        CREATE TABLE IF NOT EXISTS notification_outbox (
            id              BIGSERIAL PRIMARY KEY,                  -- outboxId của sự kiện: khoá chống gửi trùng ở dịch vụ mail
            appointment_id  TEXT NOT NULL REFERENCES appointments (appointment_id) ON DELETE CASCADE,
            kind            TEXT NOT NULL CHECK (kind IN ('confirmed', 'rescheduled', 'cancelled')),
            payload         JSONB NOT NULL,                         -- sự kiện appointment-notification, trừ outboxId
            status          TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'published', 'skipped')),
            attempts        INTEGER NOT NULL DEFAULT 0,             -- số lần ai-bridge phát lỗi
            last_error      TEXT,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            published_at    TIMESTAMPTZ
        )""",
        # ai-bridge chỉ quét dòng đang chờ, theo thứ tự id
        "CREATE INDEX IF NOT EXISTS idx_notification_outbox_pending ON notification_outbox (id) WHERE status = 'pending'",
        "CREATE INDEX IF NOT EXISTS idx_notification_outbox_appointment ON notification_outbox (appointment_id)",
        "GRANT SELECT, UPDATE ON notification_outbox TO app_rw",
        "GRANT USAGE, SELECT ON SEQUENCE notification_outbox_id_seq TO app_rw",
        "GRANT INSERT ON notification_outbox TO booking_rw",
        "GRANT USAGE ON SEQUENCE notification_outbox_id_seq TO booking_rw",     # BIGSERIAL: INSERT gọi nextval()
    )

    # Trạng thái Google Calendar có cột riêng, chép từ email_status cũ TRƯỚC khi đổi nghĩa cột đó
    _run(
        "ALTER TABLE appointments ADD COLUMN IF NOT EXISTS calendar_status TEXT NOT NULL DEFAULT 'pending'",
        """
        UPDATE appointments SET calendar_status = CASE email_status
            WHEN 'sent' THEN 'synced'
            WHEN 'dry_run' THEN 'skipped'
            WHEN 'skipped' THEN 'skipped'
            WHEN 'failed' THEN 'failed'
            ELSE 'pending' END""",
        "ALTER TABLE appointments DROP CONSTRAINT IF EXISTS appointments_calendar_status_check",
        "ALTER TABLE appointments ADD CONSTRAINT appointments_calendar_status_check "
        "CHECK (calendar_status IN ('pending', 'synced', 'failed', 'skipped'))",
        "DROP INDEX IF EXISTS idx_appointments_notify",
        "CREATE INDEX IF NOT EXISTS idx_appointments_calendar_retry ON appointments (appointment_id) "
        "WHERE calendar_status IN ('pending', 'failed')",
    )

    # email_status chỉ còn là trạng thái thư (pending | queued | skipped)
    _run(
        "ALTER TABLE appointments DROP CONSTRAINT IF EXISTS appointments_email_status_check",
        "UPDATE appointments SET email_status = CASE WHEN email_status = 'sent' THEN 'queued' ELSE 'skipped' END",
        "ALTER TABLE appointments ADD CONSTRAINT appointments_email_status_check "
        "CHECK (email_status IN ('pending', 'queued', 'skipped'))",
    )

    # Bỏ hệ thống xác minh email riêng (quyền cấp theo cột mất cùng cột)
    _run(
        "DROP TABLE IF EXISTS email_verifications",
        "ALTER TABLE customers DROP COLUMN IF EXISTS notify_email_verified_at",
        "ALTER TABLE customers DROP COLUMN IF EXISTS notify_email",
    )


def downgrade() -> None:
    # Khôi phục cấu trúc của 0009 / 0012. Dữ liệu xác minh email đã mất khi nâng cấp: khách phải xác minh lại.
    _run(
        "ALTER TABLE customers ADD COLUMN IF NOT EXISTS notify_email TEXT",
        "ALTER TABLE customers ADD COLUMN IF NOT EXISTS notify_email_verified_at TIMESTAMPTZ",
        """
        CREATE TABLE IF NOT EXISTS email_verifications (
            customer_id  TEXT PRIMARY KEY REFERENCES customers (customer_id) ON DELETE CASCADE,
            email        TEXT NOT NULL,
            code_hash    TEXT NOT NULL,
            expires_at   TIMESTAMPTZ NOT NULL,
            attempts     INT NOT NULL DEFAULT 0,
            sent_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            sends_day    DATE NOT NULL DEFAULT CURRENT_DATE,
            sends_count  INT NOT NULL DEFAULT 0
        )""",
        "CREATE INDEX IF NOT EXISTS idx_email_verifications_day ON email_verifications (sends_day)",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON email_verifications TO app_rw, booking_rw",
        "GRANT SELECT (notify_email, notify_email_verified_at), UPDATE (notify_email, notify_email_verified_at) ON customers TO booking_rw",
    )

    # email_status trở lại là trạng thái chung của thông báo (thư + lịch): ưu tiên lỗi / còn nợ của lịch
    _run(
        "ALTER TABLE appointments DROP CONSTRAINT IF EXISTS appointments_email_status_check",
        """
        UPDATE appointments SET email_status = CASE
            WHEN calendar_status IN ('pending', 'failed') THEN calendar_status
            WHEN email_status = 'queued' OR calendar_status = 'synced' THEN 'sent'
            ELSE 'skipped' END""",
        "ALTER TABLE appointments ADD CONSTRAINT appointments_email_status_check "
        "CHECK (email_status IN ('pending', 'sent', 'dry_run', 'failed', 'skipped'))",
        "DROP INDEX IF EXISTS idx_appointments_calendar_retry",
        "CREATE INDEX IF NOT EXISTS idx_appointments_notify ON appointments (appointment_id) WHERE email_status IN ('pending', 'failed')",
        "ALTER TABLE appointments DROP CONSTRAINT IF EXISTS appointments_calendar_status_check",
        "ALTER TABLE appointments DROP COLUMN IF EXISTS calendar_status",
    )

    # Quyền trên bảng / sequence mất cùng bảng
    _run("DROP TABLE IF EXISTS notification_outbox")
