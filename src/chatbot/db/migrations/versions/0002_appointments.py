"""Lịch hẹn tư vấn tại cửa hàng: bảng appointments, chống trùng giờ bằng EXCLUDE, role booking_rw.

PostgreSQL là NGUỒN GHI DUY NHẤT của lịch hẹn; Google Calendar và email chỉ là bản chiếu / kênh thông báo.
Chống trùng giờ bằng ràng buộc EXCLUDE ở DB (hai khách cùng chốt một khung giờ -> bản ghi thứ hai bị từ chối),
không dựa vào việc "đã kiểm tra trước khi ghi" ở tầng ứng dụng.

`appointment_id` là TEXT PRIMARY KEY KHÔNG có default và KHÔNG có sequence: service sinh mã dạng LB-YYYYMMDD-NNN.

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

from chatbot.db.roles import create_role_sql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _run(*statements: str) -> None:
    for sql in statements:
        op.execute(sa.text(sql.replace(":", r"\:")))


def upgrade() -> None:
    _run("CREATE EXTENSION IF NOT EXISTS btree_gist")   # cho phép EXCLUDE kết hợp '=' (số / text) với '&&' (khoảng thời gian)
    _run(
        """
        CREATE TABLE IF NOT EXISTS appointments (
            appointment_id   TEXT PRIMARY KEY,           -- LB-YYYYMMDD-NNN do service sinh, không có default
            customer_id      TEXT NOT NULL REFERENCES customers (customer_id),
            service_code     TEXT NOT NULL,              -- khớp cấu hình dịch vụ: soi_da | tu_van_routine
            seat             SMALLINT NOT NULL,          -- chuyên viên / ghế tư vấn thứ mấy (1..BOOKING_CONSULTANTS)
            starts_at        TIMESTAMPTZ NOT NULL,
            ends_at          TIMESTAMPTZ NOT NULL,
            status           TEXT NOT NULL DEFAULT 'confirmed' CHECK (status IN ('confirmed', 'cancelled', 'completed', 'no_show')),
            note             TEXT,
            cancel_reason    TEXT,
            ics_sequence     INTEGER NOT NULL DEFAULT 0, -- iCalendar SEQUENCE: tăng mỗi lần đổi / huỷ để lịch của khách cập nhật đúng bản
            google_event_id  TEXT,                       -- sự kiện trên Google Calendar của shop (NULL = chưa đồng bộ)
            email_status     TEXT NOT NULL DEFAULT 'pending' CHECK (email_status IN ('pending', 'sent', 'dry_run', 'failed')),
            notify_error     TEXT,                       -- lỗi lần thông báo gần nhất (để gửi bù)
            created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            cancelled_at     TIMESTAMPTZ,
            CHECK (ends_at > starts_at),
            -- một ghế tư vấn không nhận hai lịch chồng giờ
            CONSTRAINT appointments_seat_no_overlap
                EXCLUDE USING gist (seat WITH =, tstzrange(starts_at, ends_at) WITH &&) WHERE (status = 'confirmed'),
            -- một khách không có hai lịch chồng giờ
            CONSTRAINT appointments_customer_no_overlap
                EXCLUDE USING gist (customer_id WITH =, tstzrange(starts_at, ends_at) WITH &&) WHERE (status = 'confirmed')
        )""",
        "CREATE INDEX IF NOT EXISTS idx_appointments_customer ON appointments (customer_id, starts_at DESC)",
        "CREATE INDEX IF NOT EXISTS idx_appointments_start    ON appointments (starts_at) WHERE status = 'confirmed'",
        "CREATE INDEX IF NOT EXISTS idx_appointments_notify   ON appointments (appointment_id) WHERE email_status IN ('pending', 'failed')",
        "DROP TRIGGER IF EXISTS trg_appointments_updated_at ON appointments",
        "CREATE TRIGGER trg_appointments_updated_at BEFORE UPDATE ON appointments FOR EACH ROW EXECUTE FUNCTION set_updated_at()",
    )

    # Role cho MCP server đặt lịch
    # booking_rw : đọc/ghi appointments + đọc ĐÚNG ba cột của customers cần để gửi thư (mã, tên, email).
    # Đây là role DUY NHẤT phía chatbot thấy được email; LLM không bao giờ nhận email đầy đủ — server tự tra rồi gửi.
    # chatbot_ro (tool đơn hàng) vẫn không thấy phone/email/address và không có quyền gì trên appointments.
    # Mật khẩu của role lấy từ cấu hình lúc chạy migration (BOOKING_PG_URI): cùng mật khẩu mà MCP server dùng để kết nối.
    _run(
        create_role_sql("booking_rw"),
        """
        DO $do$ BEGIN
            EXECUTE format('GRANT CONNECT ON DATABASE %I TO booking_rw', current_database());
        END $do$""",
        "GRANT USAGE ON SCHEMA public TO booking_rw",
        "GRANT SELECT (customer_id, full_name, email) ON customers TO booking_rw",
        "GRANT SELECT, INSERT, UPDATE ON appointments TO booking_rw",     # không DELETE: huỷ = đổi status, giữ lịch sử
        "ALTER ROLE booking_rw SET statement_timeout = '10s'",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON appointments TO app_rw", # backend / CRM nhân viên
    )


def downgrade() -> None:
    _run("DROP TABLE IF EXISTS appointments")
