"""Danh mục hội thoại của từng chủ thể (khách / khách vãng lai): để giao diện liệt kê "Gần đây" và mở lại hội thoại cũ.

Nội dung hội thoại vẫn nằm ở checkpointer của LangGraph; bảng này chỉ giữ tiêu đề (câu hỏi đầu tiên) và thời điểm cập nhật.
`booking_rw` là role của pool API nên được đọc / ghi; `app_rw` toàn quyền.

Revision ID: 0007
Revises: 0006
"""
import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for sql in (
        """
        CREATE TABLE IF NOT EXISTS chat_threads (
            owner      TEXT NOT NULL,                       -- mã khách (KH0169) hoặc guest:<ngẫu nhiên>
            thread_id  TEXT NOT NULL,
            title      TEXT NOT NULL,                       -- câu hỏi đầu tiên, cắt ngắn
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (owner, thread_id)
        )""",
        "CREATE INDEX IF NOT EXISTS idx_chat_threads_recent ON chat_threads (owner, updated_at DESC)",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON chat_threads TO booking_rw, app_rw",
    ):
        op.execute(sa.text(sql))


def downgrade() -> None:
    op.execute(sa.text("DROP TABLE IF EXISTS chat_threads"))
