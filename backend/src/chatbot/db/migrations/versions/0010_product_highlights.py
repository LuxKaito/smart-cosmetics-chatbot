"""Tách cột công dụng: `products.benefits` chỉ còn NHÃN CHUẨN (từ vựng có kiểm soát, mỗi nhãn là một nút Benefit dùng chung trong
đồ thị); các gạch đầu dòng mô tả của riêng từng sản phẩm chuyển sang cột mới `products.highlights` (văn bản để đọc / tìm ngữ nghĩa).

Revision ID: 0010
Revises: 0009
"""
import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("ALTER TABLE products ADD COLUMN IF NOT EXISTS highlights TEXT"))


def downgrade() -> None:
    op.execute(sa.text("ALTER TABLE products DROP COLUMN IF EXISTS highlights"))
