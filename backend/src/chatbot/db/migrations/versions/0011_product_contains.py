"""Cột `products.contains`: các nhóm thành phần khách hay muốn tránh mà sản phẩm CÓ chứa (Cồn, Hương liệu, Paraben, Sulfate,
Silicone, Dầu khoáng), suy ra từ `full_ingredients` ở bước chuẩn bị dữ liệu. NULL cùng với `full_ingredients` NULL = không rõ;
NULL khi có `full_ingredients` = không chứa nhóm nào.

Revision ID: 0011
Revises: 0010
"""
import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("ALTER TABLE products ADD COLUMN IF NOT EXISTS contains TEXT"))


def downgrade() -> None:
    op.execute(sa.text("ALTER TABLE products DROP COLUMN IF EXISTS contains"))
