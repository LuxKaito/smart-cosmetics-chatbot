"""Lịch hẹn tư vấn chuyển hẳn về dịch vụ `booking` của cửa hàng (Task B4): chatbot gọi BFF `/internal/booking/*` và không còn
giữ lịch hẹn, hàng đợi thư hay Google Calendar.

- Bỏ bảng `notification_outbox` (ai-bridge không còn đọc; dịch vụ booking có outbox riêng trong booking_db) và `appointments`.
  Quyền của `booking_rw` / `app_rw` trên hai bảng mất cùng bảng.
- `booking_rw` thôi đọc `customers.email`, `customers.phone` (chỉ để gửi thư lịch hẹn và cho màn hình nhân viên).
- KHÔNG bỏ role `booking_rw`: đó cũng là role của pool API (hội thoại, phân tích da, thẻ sản phẩm, tra tên khách — xem 0005,
  0006, 0007). Không bỏ extension btree_gist (vô hại, có thể đang được dùng ở nơi khác).

Thứ tự triển khai (BẮT BUỘC): build image chatbot + backend mới -> chạy `tools/dev/migrate-appointments.mjs --apply` của backend
(chép lịch hẹn cũ sang booking_db, giữ mã LB-/LH-) -> rồi mới chạy migration này. Chạy trước khi chép là MẤT lịch hẹn cũ.

`downgrade` dựng lại đúng cấu trúc sau 0013 (bảng rỗng: dữ liệu đã nằm ở booking_db).

Revision ID: 0014
Revises: 0013
"""
import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def _run(*statements: str) -> None:
    for sql in statements:
        op.execute(sa.text(sql.replace(":", r"\:")))     # text() hiểu ':tên' là tham số bind -> thoát dấu hai chấm


def upgrade() -> None:
    _run(
        "DROP TABLE IF EXISTS notification_outbox",
        "DROP TABLE IF EXISTS appointments",
        """
        DO $do$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'booking_rw') THEN
                REVOKE SELECT (email, phone) ON customers FROM booking_rw;
            END IF;
        END $do$""",
    )


def downgrade() -> None:
    # appointments như sau 0002 + 0009 + 0013 (calendar_status, email_status pending | queued | skipped)
    _run(
        "CREATE EXTENSION IF NOT EXISTS btree_gist",
        """
        CREATE TABLE IF NOT EXISTS appointments (
            appointment_id   TEXT PRIMARY KEY,
            customer_id      TEXT NOT NULL REFERENCES customers (customer_id),
            service_code     TEXT NOT NULL,
            seat             SMALLINT NOT NULL,
            starts_at        TIMESTAMPTZ NOT NULL,
            ends_at          TIMESTAMPTZ NOT NULL,
            status           TEXT NOT NULL DEFAULT 'confirmed' CHECK (status IN ('confirmed', 'cancelled', 'completed', 'no_show')),
            note             TEXT,
            cancel_reason    TEXT,
            ics_sequence     INTEGER NOT NULL DEFAULT 0,
            google_event_id  TEXT,
            email_status     TEXT NOT NULL DEFAULT 'pending',
            notify_error     TEXT,
            created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            cancelled_at     TIMESTAMPTZ,
            calendar_status  TEXT NOT NULL DEFAULT 'pending',
            CHECK (ends_at > starts_at),
            CONSTRAINT appointments_email_status_check CHECK (email_status IN ('pending', 'queued', 'skipped')),
            CONSTRAINT appointments_calendar_status_check CHECK (calendar_status IN ('pending', 'synced', 'failed', 'skipped')),
            CONSTRAINT appointments_seat_no_overlap
                EXCLUDE USING gist (seat WITH =, tstzrange(starts_at, ends_at) WITH &&) WHERE (status = 'confirmed'),
            CONSTRAINT appointments_customer_no_overlap
                EXCLUDE USING gist (customer_id WITH =, tstzrange(starts_at, ends_at) WITH &&) WHERE (status = 'confirmed')
        )""",
        "CREATE INDEX IF NOT EXISTS idx_appointments_customer ON appointments (customer_id, starts_at DESC)",
        "CREATE INDEX IF NOT EXISTS idx_appointments_start    ON appointments (starts_at) WHERE status = 'confirmed'",
        "CREATE INDEX IF NOT EXISTS idx_appointments_calendar_retry ON appointments (appointment_id) "
        "WHERE calendar_status IN ('pending', 'failed')",
        "DROP TRIGGER IF EXISTS trg_appointments_updated_at ON appointments",
        "CREATE TRIGGER trg_appointments_updated_at BEFORE UPDATE ON appointments FOR EACH ROW EXECUTE FUNCTION set_updated_at()",
        "GRANT SELECT, INSERT, UPDATE ON appointments TO booking_rw",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON appointments TO app_rw",
        "GRANT SELECT (email, phone) ON customers TO booking_rw",
    )
    # notification_outbox như 0013
    _run(
        """
        CREATE TABLE IF NOT EXISTS notification_outbox (
            id              BIGSERIAL PRIMARY KEY,
            appointment_id  TEXT NOT NULL REFERENCES appointments (appointment_id) ON DELETE CASCADE,
            kind            TEXT NOT NULL CHECK (kind IN ('confirmed', 'rescheduled', 'cancelled')),
            payload         JSONB NOT NULL,
            status          TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'published', 'skipped')),
            attempts        INTEGER NOT NULL DEFAULT 0,
            last_error      TEXT,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            published_at    TIMESTAMPTZ
        )""",
        "CREATE INDEX IF NOT EXISTS idx_notification_outbox_pending ON notification_outbox (id) WHERE status = 'pending'",
        "CREATE INDEX IF NOT EXISTS idx_notification_outbox_appointment ON notification_outbox (appointment_id)",
        "GRANT SELECT, UPDATE ON notification_outbox TO app_rw",
        "GRANT USAGE, SELECT ON SEQUENCE notification_outbox_id_seq TO app_rw",
        "GRANT INSERT ON notification_outbox TO booking_rw",
        "GRANT USAGE ON SEQUENCE notification_outbox_id_seq TO booking_rw",
    )
