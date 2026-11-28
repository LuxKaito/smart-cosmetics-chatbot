"""Gỡ outbox đồng bộ đồ thị (bảng graph_sync_outbox, trigger NOTIFY, role sync_user) và extension pg_stat_statements.

Không tiến trình nào đọc outbox: knowledge graph được dựng lại từ PostgreSQL bằng `chatbot build-kg`. Database được tạo từ
đầu bằng migration 0001 không có các đối tượng này nên migration này không làm gì trên nó; mọi câu lệnh đều là IF EXISTS.

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def _run(*statements: str) -> None:
    for sql in statements:
        op.execute(sa.text(sql.replace(":", r"\:")))


def upgrade() -> None:
    _run(
        """
        DO $do$ DECLARE t TEXT;
        BEGIN
            FOREACH t IN ARRAY ARRAY['products','customers','orders','order_items'] LOOP
                EXECUTE format('DROP TRIGGER IF EXISTS trg_%s_graph_sync ON %I', t, t);
            END LOOP;
        END $do$""",
        "DROP FUNCTION IF EXISTS notify_graph_sync()",
        "DROP TABLE IF EXISTS graph_sync_outbox",
        # DROP OWNED thu hồi mọi quyền role đang có trong database này; role phải hết quyền thì mới xoá được.
        """
        DO $do$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sync_user') THEN
                DROP OWNED BY sync_user;
                DROP ROLE sync_user;
            END IF;
        END $do$""",
        "DROP EXTENSION IF EXISTS pg_stat_statements",
    )


def downgrade() -> None:
    pass        # các đối tượng đã gỡ không có nơi nào dùng nên không dựng lại
