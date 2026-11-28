"""Schema nghiệp vụ: bảng, index, trigger updated_at, role chatbot_ro / app_rw.

Mọi câu lệnh idempotent (IF NOT EXISTS, khối DO có kiểm tra) nên `upgrade head` chạy an toàn trên database đã có sẵn
các đối tượng này — nó chỉ ghi nhận phiên bản, không đổi dữ liệu.

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import op

from chatbot.db.roles import create_role_sql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _run(*statements: str) -> None:
    for sql in statements:
        op.execute(sa.text(sql.replace(":", r"\:")))     # text() hiểu ':tên' là tham số bind -> thoát dấu hai chấm


def upgrade() -> None:
    # Bảng nghiệp vụ
    _run(
        """
        CREATE TABLE IF NOT EXISTS products (
            product_id         TEXT PRIMARY KEY,                 -- SP000001 — KHOÁ ỔN ĐỊNH, Neo4j lưu ở Product.product_id
            product_name_vn    TEXT NOT NULL UNIQUE,
            product_name_en    TEXT,
            brand              TEXT,
            origin             TEXT,
            category_group     TEXT,
            category           TEXT,
            category_level_1   TEXT,
            category_level_2   TEXT,
            category_level_3   TEXT,
            category_level_4   TEXT,
            skin_type          TEXT,
            main_ingredients   TEXT,
            benefits           TEXT,
            volume             TEXT,
            original_price     INTEGER,
            sale_price         INTEGER,
            rating             NUMERIC(3,2),
            review_count       INTEGER,
            qa_count           INTEGER,
            usage_instructions TEXT,
            description        TEXT,                             -- chỉ có ở SQL, không vào Neo4j
            full_ingredients   TEXT,                             -- chỉ có ở SQL
            image_url          TEXT,
            stock_quantity     INTEGER NOT NULL DEFAULT 0,
            is_active          BOOLEAN NOT NULL DEFAULT TRUE,    -- soft-delete: ngừng kinh doanh
            discontinued_at    TIMESTAMPTZ,
            created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at         TIMESTAMPTZ NOT NULL DEFAULT now()
        )""",
        "CREATE INDEX IF NOT EXISTS idx_products_brand    ON products (brand)",
        "CREATE INDEX IF NOT EXISTS idx_products_category ON products (category_group, category)",
        "CREATE INDEX IF NOT EXISTS idx_products_active   ON products (is_active)",
        "CREATE INDEX IF NOT EXISTS idx_products_updated  ON products (updated_at)",
        """
        CREATE TABLE IF NOT EXISTS customers (
            customer_id      TEXT PRIMARY KEY,                   -- KH0001
            full_name        TEXT NOT NULL,
            gender           TEXT,
            date_of_birth    DATE,
            phone            TEXT UNIQUE,
            email            TEXT UNIQUE,
            address          TEXT,
            city             TEXT,
            joined_at        DATE,
            membership_tier  TEXT,                               -- denormalize từ đơn hoàn thành
            total_spent      BIGINT NOT NULL DEFAULT 0,
            order_count      INTEGER NOT NULL DEFAULT 0,
            last_order_date  DATE,
            created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
        )""",
        "CREATE INDEX IF NOT EXISTS idx_customers_tier ON customers (membership_tier)",
        """
        CREATE TABLE IF NOT EXISTS orders (
            order_id         TEXT PRIMARY KEY,                   -- DH000001
            customer_id      TEXT NOT NULL REFERENCES customers (customer_id),
            order_date       DATE NOT NULL,
            status           TEXT NOT NULL,                      -- Hoàn thành / Đang giao / Đã huỷ / ...
            channel          TEXT,
            payment_method   TEXT,
            shipping_address TEXT,
            item_count       INTEGER NOT NULL DEFAULT 0,
            subtotal         BIGINT NOT NULL DEFAULT 0,
            voucher_code     TEXT,
            discount         BIGINT NOT NULL DEFAULT 0,
            shipping_fee     BIGINT NOT NULL DEFAULT 0,
            total            BIGINT NOT NULL DEFAULT 0,
            created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
        )""",
        "CREATE INDEX IF NOT EXISTS idx_orders_customer_date ON orders (customer_id, order_date DESC)",
        "CREATE INDEX IF NOT EXISTS idx_orders_date          ON orders (order_date DESC)",
        "CREATE INDEX IF NOT EXISTS idx_orders_status        ON orders (status)",
        """
        CREATE TABLE IF NOT EXISTS order_items (
            id           BIGSERIAL PRIMARY KEY,
            order_id     TEXT NOT NULL REFERENCES orders (order_id) ON DELETE CASCADE,
            product_id   TEXT NOT NULL REFERENCES products (product_id),
            product_name TEXT,
            quantity     INTEGER NOT NULL,
            unit_price   BIGINT NOT NULL,
            line_total   BIGINT NOT NULL,
            UNIQUE (order_id, product_id)
        )""",
        "CREATE INDEX IF NOT EXISTS idx_order_items_product ON order_items (product_id)",
    )

    # updated_at tự động
    _run(
        """
        CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger AS $fn$
        BEGIN
            NEW.updated_at := now();
            RETURN NEW;
        END; $fn$ LANGUAGE plpgsql""",
        """
        DO $do$ DECLARE t TEXT;
        BEGIN
            FOREACH t IN ARRAY ARRAY['products','customers','orders'] LOOP
                EXECUTE format('DROP TRIGGER IF EXISTS trg_%s_updated_at ON %I', t, t);
                EXECUTE format('CREATE TRIGGER trg_%s_updated_at BEFORE UPDATE ON %I FOR EACH ROW EXECUTE FUNCTION set_updated_at()', t, t);
            END LOOP;
        END $do$""",
    )

    # Role (defense in depth)
    # chatbot_ro : MCP Toolbox + tool Orders/Catalog của agent — CHỈ ĐỌC, không thấy phone/email
    # app_rw     : backend — đọc/ghi nghiệp vụ
    # Role thuộc về cả cụm, không riêng database: chỉ tạo khi chưa có, không bao giờ DROP / ALTER mật khẩu.
    # Mật khẩu lấy từ cấu hình lúc chạy migration (POSTGRES_RO_URI, POSTGRES_APP_PASSWORD).
    _run(
        create_role_sql("chatbot_ro"),
        create_role_sql("app_rw"),
        # tên database lấy từ current_database() để cùng migration chạy được trên database tạm khi kiểm thử
        """
        DO $do$ BEGIN
            EXECUTE format('GRANT CONNECT ON DATABASE %I TO chatbot_ro, app_rw', current_database());
        END $do$""",
        "GRANT USAGE ON SCHEMA public TO chatbot_ro, app_rw",
        "GRANT SELECT ON products, orders, order_items TO chatbot_ro",
        # KHÔNG cấp phone, email, address, date_of_birth
        """GRANT SELECT (customer_id, full_name, gender, city, joined_at, membership_tier, total_spent, order_count, last_order_date)
              ON customers TO chatbot_ro""",
        "ALTER ROLE chatbot_ro SET default_transaction_read_only = on",
        "ALTER ROLE chatbot_ro SET statement_timeout = '5s'",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO app_rw",
        "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO app_rw",
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_rw",
    )


def downgrade() -> None:
    # Chỉ dọn đối tượng của database này; role thuộc cả cụm nên giữ nguyên.
    _run(
        "DROP TABLE IF EXISTS order_items, orders, customers, products CASCADE",
        "DROP FUNCTION IF EXISTS set_updated_at()",
    )
