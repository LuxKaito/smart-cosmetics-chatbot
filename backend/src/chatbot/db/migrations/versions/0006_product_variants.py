"""Biến thể sản phẩm (màu / dung tích / quy cách) với giá, tồn kho, mã vạch và ảnh riêng; bộ ảnh đầy đủ của sản phẩm.

`product_variants` xoá theo sản phẩm (ON DELETE CASCADE) vì `seed` thay toàn bộ catalog mỗi lần chạy.
Đọc: `chatbot_ro` (tool SQL của agent), `booking_rw` (pool của API — thẻ sản phẩm), `app_rw` toàn quyền.

Revision ID: 0006
Revises: 0005
"""
import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for sql in (
        "ALTER TABLE products ADD COLUMN IF NOT EXISTS image_urls TEXT",           # 'url1 | url2 | ...'
        """
        CREATE TABLE IF NOT EXISTS product_variants (
            variant_id         BIGINT PRIMARY KEY,                     -- id biến thể trên web cửa hàng
            product_id         TEXT NOT NULL REFERENCES products (product_id) ON DELETE CASCADE,
            variant_title      TEXT NOT NULL,                          -- "88ml", "SH01 Treasure Pond / 6g"
            option1            TEXT,
            option2            TEXT,
            option3            TEXT,
            sale_price         INTEGER,
            original_price     INTEGER,
            available          BOOLEAN NOT NULL DEFAULT FALSE,
            inventory_quantity INTEGER NOT NULL DEFAULT 0,
            barcode            TEXT,
            sku                TEXT,
            image_url          TEXT,
            image_is_fallback  BOOLEAN NOT NULL DEFAULT FALSE,          -- shop không đặt ảnh riêng -> ảnh chính của sản phẩm
            variant_url        TEXT
        )""",
        "CREATE INDEX IF NOT EXISTS idx_product_variants_product ON product_variants (product_id)",
        "GRANT SELECT ON product_variants TO chatbot_ro, booking_rw",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON product_variants TO app_rw",
        "GRANT SELECT (image_urls) ON products TO booking_rw",
    ):
        op.execute(sa.text(sql.replace(":", r"\:")))


def downgrade() -> None:
    op.execute(sa.text("DROP TABLE IF EXISTS product_variants"))
    op.execute(sa.text("ALTER TABLE products DROP COLUMN IF EXISTS image_urls"))
