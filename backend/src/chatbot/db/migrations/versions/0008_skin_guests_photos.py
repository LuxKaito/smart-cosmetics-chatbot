"""Phân tích da v2: khách vãng lai cũng có hồ sơ (tạm), ảnh luôn được lưu, một lần quét có nhiều khung hình, thêm số đo mới.

- `owner`: chủ thể của token (`KH0007` hoặc `guest:<id>`) — mọi truy vấn lọc theo cột này.
- `customer_id` cho phép NULL (khách vãng lai); khi khách đăng nhập và nhận kết quả, `owner` và `customer_id` được gán lại.
- `photos`: các góc đã lưu ảnh (`["front", "left", "right"]`); tệp nằm ngoài DB.
- `measures`: số đo bổ sung theo vùng (nếp nhăn, độ đỏ...).
- `source` thêm `scan` (quét ba góc bằng camera điện thoại).

Revision ID: 0008
Revises: 0007
"""
import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for sql in (
        "ALTER TABLE skin_analyses ADD COLUMN IF NOT EXISTS owner TEXT",
        "UPDATE skin_analyses SET owner = customer_id WHERE owner IS NULL",
        "ALTER TABLE skin_analyses ALTER COLUMN owner SET NOT NULL",
        "ALTER TABLE skin_analyses ALTER COLUMN customer_id DROP NOT NULL",
        "ALTER TABLE skin_analyses ADD COLUMN IF NOT EXISTS photos JSONB NOT NULL DEFAULT '[]'::jsonb",
        """UPDATE skin_analyses SET photos = '["front"]'::jsonb WHERE photo_path IS NOT NULL AND photos = '[]'::jsonb""",
        "ALTER TABLE skin_analyses ADD COLUMN IF NOT EXISTS measures JSONB NOT NULL DEFAULT '{}'::jsonb",
        "ALTER TABLE skin_analyses DROP CONSTRAINT IF EXISTS skin_analyses_source_check",
        "ALTER TABLE skin_analyses ADD CONSTRAINT skin_analyses_source_check "
        "CHECK (source IN ('phone', 'webcam', 'upload', 'scan'))",
        "CREATE INDEX IF NOT EXISTS idx_skin_analyses_owner ON skin_analyses (owner, created_at DESC)",
    ):
        op.execute(sa.text(sql.replace(":", r"\:")))


def downgrade() -> None:
    for sql in (
        "DELETE FROM skin_analyses WHERE customer_id IS NULL OR source = 'scan'",
        "DROP INDEX IF EXISTS idx_skin_analyses_owner",
        "ALTER TABLE skin_analyses DROP CONSTRAINT IF EXISTS skin_analyses_source_check",
        "ALTER TABLE skin_analyses ADD CONSTRAINT skin_analyses_source_check CHECK (source IN ('phone', 'webcam', 'upload'))",
        "ALTER TABLE skin_analyses ALTER COLUMN customer_id SET NOT NULL",
        "ALTER TABLE skin_analyses DROP COLUMN IF EXISTS measures",
        "ALTER TABLE skin_analyses DROP COLUMN IF EXISTS photos",
        "ALTER TABLE skin_analyses DROP COLUMN IF EXISTS owner",
    ):
        op.execute(sa.text(sql.replace(":", r"\:")))
