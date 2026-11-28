"""Thêm dữ liệu cửa hàng thật của catalog Lâm Thảo vào `products`: lượng đã bán, các biến thể (màu / dung tích), link sản phẩm.

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for sql in (
        "ALTER TABLE products ADD COLUMN IF NOT EXISTS sold_count INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE products ADD COLUMN IF NOT EXISTS variant_names TEXT",
        "ALTER TABLE products ADD COLUMN IF NOT EXISTS product_url TEXT",
    ):
        op.execute(sa.text(sql))


def downgrade() -> None:
    for column in ("product_url", "variant_names", "sold_count"):
        op.execute(sa.text(f"ALTER TABLE products DROP COLUMN IF EXISTS {column}"))
