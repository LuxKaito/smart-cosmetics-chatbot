"""Hồ sơ soi da (AI Skin Mirror): mỗi lần soi một dòng; ảnh KHÔNG nằm trong DB (chỉ đường dẫn, và chỉ khi khách đồng ý).

`booking_rw` là role của pool API nên được đọc / ghi bảng này và đọc 3 cột ảnh / link của products (thẻ sản phẩm trong
routine). `app_rw` (backend / CRM nhân viên) có toàn quyền như với lịch hẹn.

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for sql in (
        """
        CREATE TABLE IF NOT EXISTS skin_analyses (
            analysis_id    TEXT PRIMARY KEY,                       -- SA-YYYYMMDD-xxxxxx
            customer_id    TEXT NOT NULL REFERENCES customers (customer_id),
            created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
            status         TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'final')),
            source         TEXT NOT NULL CHECK (source IN ('phone', 'webcam', 'upload')),
            photo_consent  BOOLEAN NOT NULL DEFAULT FALSE,
            photo_path     TEXT,                                   -- chỉ khi photo_consent
            outline        JSONB,                                  -- viền mặt, chỉ khi photo_consent (giúp lần sau đặt đúng tư thế)
            quality        JSONB NOT NULL,
            regions        JSONB NOT NULL,                         -- đa giác các vùng (toạ độ chuẩn hoá)
            detections     JSONB NOT NULL,
            acne_by_region JSONB NOT NULL,
            shine          JSONB NOT NULL,
            zones          JSONB NOT NULL,
            questions      JSONB NOT NULL,
            answers        JSONB NOT NULL DEFAULT '{}'::jsonb,
            result         JSONB,                                  -- loại da, vấn đề, lời giải thích (khi final)
            routine        JSONB,                                  -- routine đã dựng lúc hoàn tất (chatbot dùng ĐÚNG bản này)
            max_price      INTEGER,
            model_version  TEXT NOT NULL
        )""",
        "CREATE INDEX IF NOT EXISTS idx_skin_analyses_customer ON skin_analyses (customer_id, created_at DESC)",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON skin_analyses TO booking_rw, app_rw",
        "GRANT SELECT (product_id, image_url, product_url) ON products TO booking_rw",
    ):
        op.execute(sa.text(sql.replace(":", r"\:")))


def downgrade() -> None:
    op.execute(sa.text("DROP TABLE IF EXISTS skin_analyses"))
