"""`Settings`: dung sai chú thích cùng dòng, cờ tính năng, cấu hình đặt lịch, mặc định an toàn; JWT; đếm token của một lượt."""
import io
import re
import subprocess
import sys
from pathlib import Path

import jwt
import pytest

from chatbot.agent import features as feature_flags
from chatbot.core.config import ALL_FEATURES, REPO_ROOT, Settings, get_settings
from chatbot.core.security import MIN_SECRET_LENGTH, create_access_token, identity_from_token, require_jwt_secret
from chatbot.db.roles import create_role_sql
from chatbot.llm.factory import make_gemini


def _settings(**values) -> Settings:
    return Settings(_env_file=None, **values)


def test_inline_comments_are_stripped_like_python_dotenv_does():
    s = _settings(gemini_thinking_level="Minimal   # minimal | low | medium | high", warmup="false  # tắt nạp sẵn",
                  evaluator_model="gemini-3.1-flash-lite   # model chấm điểm chéo", embedding_batch_size="", embedding_device="CUDA  # ép GPU")
    assert (s.gemini_thinking_level, s.warmup, s.evaluator_model, s.embedding_batch_size, s.embedding_device) == \
        ("minimal", False, "gemini-3.1-flash-lite", 16, "cuda")


def test_secrets_and_uris_are_kept_verbatim():
    s = _settings(neo4j_password="pa ss #word", booking_pg_uri="postgresql://u:p #x@h/db")
    assert s.neo4j_password == "pa ss #word" and s.booking_pg_uri == "postgresql://u:p #x@h/db"


def test_advisor_falls_back_to_another_gemini_model_and_never_lists_one_twice(monkeypatch):
    from chatbot.llm import factory
    monkeypatch.setattr(factory, "get_settings", lambda: _settings(gemini_chat_model="a", gemini_fallback_model="b"))
    assert factory.advisor_models() == ["a", "b"]
    monkeypatch.setattr(factory, "get_settings", lambda: _settings(gemini_chat_model="a", gemini_fallback_model="a"))
    assert factory.advisor_models() == ["a"]
    monkeypatch.setattr(factory, "get_settings", lambda: _settings(gemini_chat_model="a", gemini_fallback_model=""))
    assert factory.advisor_models() == ["a"]


def test_api_keys_are_split_and_the_first_one_is_the_default():
    s = _settings(google_api_key="", google_api_keys=" k1, k2 ,,k3 ")
    assert s.google_api_keys == ["k1", "k2", "k3"] and s.first_google_api_key == "k1"
    assert _settings(google_api_key="solo", google_api_keys="k1").first_google_api_key == "solo"


@pytest.mark.parametrize("raw, expected", [
    (None, set(ALL_FEATURES)),                                  # không khai báo = bật hết
    ("", set()),                                                # rỗng = chỉ agent lõi
    ("orders, booking   # hai lớp", {"orders", "booking"}),
    ("Evaluator unknown_flag", {"evaluator"}),
])
def test_feature_flags(raw, expected):
    assert _settings(chatbot_features=raw).features == expected


def test_feature_accessors_follow_the_settings():
    assert feature_flags.features() == get_settings().features
    assert all(feature_flags.on(name) == (name in get_settings().features) for name in ALL_FEATURES)


def test_booking_config_keeps_only_the_technical_part_and_live_depends_only_on_google(tmp_path):
    cfg = _settings(booking_notify_mode="DRY_RUN  # không gọi Google").booking
    assert cfg.notify_mode == "dry_run" and str(cfg.tz) == "Asia/Ho_Chi_Minh" and not cfg.live
    assert cfg.token_file == REPO_ROOT / "secrets" / "google" / "token.json"
    assert _settings(booking_notify_mode="live").booking.live                   # không còn phụ thuộc địa chỉ cửa hàng
    token = tmp_path / "token.json"
    assert not _settings(booking_notify_mode="auto", google_token_file=str(token)).booking.live
    token.write_text("{}", encoding="utf-8")
    assert _settings(booking_notify_mode="auto", google_token_file=str(token)).booking.live
    for gone in ("shop_name", "shop_address", "booking_open", "booking_consultants", "booking_verify_global_day", "demo_customer_ids"):
        assert gone not in Settings.model_fields, gone                          # giá trị nghiệp vụ nằm trong cài đặt cửa hàng


def test_paths_point_at_the_repository():
    """Mã nằm ở <repo>/src/chatbot: mọi đường dẫn tính theo vị trí file phải trỏ vào đúng thư mục ở gốc repo."""
    from chatbot.mcp.client import TOOLBOX_DIR
    from chatbot.seeding.postgres_loader import SEED_DIR
    from chatbot.seeding.prepare import DATA_DIR
    from chatbot.skin import models as skin_models
    from chatbot.skin import safety as skin_safety

    assert (REPO_ROOT / "pyproject.toml").exists() and (REPO_ROOT / "src" / "chatbot").is_dir()
    assert Settings.model_config["env_file"] == REPO_ROOT / ".env"
    assert SEED_DIR == REPO_ROOT / "data" / "seed" and SEED_DIR.is_dir() and DATA_DIR == REPO_ROOT / "data"
    assert skin_models.BUNDLED_DIR == skin_safety.BUNDLED_DIR == REPO_ROOT / "models" / "skin"
    assert any(skin_models.BUNDLED_DIR.glob("*.onnx"))
    assert (TOOLBOX_DIR / "tools.yaml").is_file() and TOOLBOX_DIR == REPO_ROOT / "mcp-toolbox"
    assert Settings.model_fields["product_image_dir"].default == REPO_ROOT / "var" / "product_images"
    assert Settings.model_fields["skin_model_dir"].default == REPO_ROOT / "var" / "models" / "skin"


def test_jwt_carries_only_the_customer_id(monkeypatch):
    monkeypatch.setattr(get_settings(), "jwt_secret", "test-secret-with-enough-length-for-hs256")
    assert identity_from_token(create_access_token("KH0169")) == ("KH0169", "KH0169")
    subject, customer_id = identity_from_token(create_access_token(None))                   # khách vãng lai
    assert subject.startswith("guest:") and customer_id is None
    with pytest.raises(jwt.ExpiredSignatureError):
        identity_from_token(create_access_token("KH0169", expires_minutes=-1))
    with pytest.raises(jwt.InvalidTokenError):
        identity_from_token(create_access_token("KH0169")[:-2] + "xx")


def test_a_token_issued_by_the_crm_is_checked_against_the_configured_contract(monkeypatch):
    """Token của backend CRM: cùng khoá ký, mã khách ở claim riêng, `iss` / `aud` phải khớp cấu hình."""
    from datetime import UTC, datetime, timedelta

    secret = "test-secret-with-enough-length-for-hs256"
    settings = get_settings()
    for name, value in (("jwt_secret", secret), ("jwt_customer_claim", "customer_code"), ("jwt_issuer", "cosmetics-bff"),
                        ("jwt_audience", "chatbot")):
        monkeypatch.setattr(settings, name, value)

    def crm_token(**claims) -> str:
        payload = {"sub": "user-42", "exp": datetime.now(UTC) + timedelta(minutes=5), "iss": "cosmetics-bff", "aud": "chatbot"}
        return jwt.encode({**payload, **claims}, secret, algorithm="HS256")

    assert identity_from_token(crm_token(customer_code="KH0169")) == ("user-42", "KH0169")
    assert identity_from_token(crm_token()) == ("user-42", None)                             # không có mã khách = khách vãng lai
    with pytest.raises(jwt.InvalidIssuerError):
        identity_from_token(crm_token(iss="someone-else"))
    with pytest.raises(jwt.InvalidAudienceError):
        identity_from_token(crm_token(aud="another-service"))
    assert identity_from_token(create_access_token("KH0018")) == ("KH0018", "KH0018")        # token của create_access_token theo cùng hợp đồng


# mặc định an toàn
def test_the_default_environment_is_production(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    assert _settings().app_env == "production" and not _settings().is_dev
    assert _settings(app_env="DEV   # máy dev").is_dev
    for other in ("prod", "production", "staging", "development", ""):       # chỉ đúng "dev" mới là dev
        assert not _settings(app_env=other).is_dev


def test_jwt_secret_must_be_set_and_long_enough(monkeypatch):
    assert MIN_SECRET_LENGTH == 32
    with pytest.raises(RuntimeError, match="JWT_SECRET chưa được đặt"):
        require_jwt_secret("")
    with pytest.raises(RuntimeError, match="chỉ dài 31 ký tự.*ít nhất 32"):
        require_jwt_secret("x" * 31)
    assert require_jwt_secret("x" * 32) == "x" * 32
    monkeypatch.setattr(get_settings(), "jwt_secret", "short")
    with pytest.raises(RuntimeError, match="JWT_SECRET"):                     # ký token bằng khoá ngắn cũng bị từ chối
        create_access_token("KH0169")


def test_every_gemini_request_has_a_deadline():
    settings = get_settings()
    assert settings.gemini_timeout > 0 and _settings().gemini_timeout == 30
    assert make_gemini(0.2, api_key="khoa-gia").timeout == settings.gemini_timeout                 # Advisor / memory-writer
    assert make_gemini(0.0, api_key="khoa-gia", timeout=12).timeout == 12                           # Evaluator: hạn riêng


# mật khẩu role PostgreSQL lấy từ cấu hình, không nằm trong file migration
def test_role_passwords_come_from_the_settings():
    s = _settings(postgres_ro_uri="postgresql://chatbot_ro:ro%40secret@db.internal:6543/shop",
                  booking_pg_uri="postgresql://booking_rw:book'pw@db.internal:6543/shop",
                  postgres_app_password="app-pw")
    assert [s.role_password(r) for r in ("chatbot_ro", "booking_rw", "app_rw")] == ["ro@secret", "book'pw", "app-pw"]
    assert s.toolbox_env == {"TOOLBOX_PG_HOST": "db.internal", "TOOLBOX_PG_PORT": "6543", "TOOLBOX_PG_DATABASE": "shop",
                             "TOOLBOX_PG_USER": "chatbot_ro", "TOOLBOX_PG_PASSWORD": "ro@secret"}
    with pytest.raises(ValueError, match="BOOKING_PG_URI phải là URI kết nối của role booking_rw"):
        _settings(booking_pg_uri="postgresql://admin:x@localhost/shop").role_password("booking_rw")
    with pytest.raises(ValueError, match="POSTGRES_RO_URI"):
        _settings(postgres_ro_uri="postgresql://chatbot_ro@localhost/shop").role_password("chatbot_ro")


def test_create_role_sql_quotes_the_password_and_checks_the_name():
    sql = create_role_sql("booking_rw", "it's $ecret")
    assert "IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'booking_rw')" in sql
    assert "CREATE ROLE booking_rw LOGIN PASSWORD 'it''s $ecret';" in sql
    for bad_role, bad_password in (("booking_rw; DROP TABLE x", "pw"), ("booking_rw", ""), ("booking_rw", "a$create_role$b")):
        with pytest.raises(ValueError):
            create_role_sql(bad_role, bad_password)


def test_migrations_render_without_literal_passwords(monkeypatch):
    """Dựng toàn bộ migration ở chế độ offline của Alembic (chỉ in SQL, không nối database)."""
    from alembic import command
    from alembic.config import Config

    import chatbot

    monkeypatch.setattr(get_settings(), "postgres_ro_uri", "postgresql://chatbot_ro:ro-from-settings@localhost:5433/smart_cosmetics")
    monkeypatch.setattr(get_settings(), "booking_pg_uri", "postgresql://booking_rw:booking-from-settings@localhost:5433/smart_cosmetics")
    monkeypatch.setattr(get_settings(), "postgres_app_password", "app-from-settings")
    migrations = Path(chatbot.__file__).parent / "db" / "migrations"
    cfg = Config()
    cfg.set_main_option("script_location", str(migrations))
    cfg.attributes["database_url"] = "postgresql://nobody:nothing@offline.invalid:5432/none"
    cfg.output_buffer = io.StringIO()
    command.upgrade(cfg, "head", sql=True)
    sql = cfg.output_buffer.getvalue()
    assert dict(re.findall(r"CREATE ROLE (\w+) LOGIN PASSWORD '([^']*)'", sql)) == {
        "chatbot_ro": "ro-from-settings", "app_rw": "app-from-settings",
        "booking_rw": "booking-from-settings"}
    assert "CREATE TABLE IF NOT EXISTS appointments" in sql and "LB-YYYYMMDD-NNN" in sql
    for file in (migrations / "versions").glob("*.py"):                       # file migration không chứa mật khẩu viết sẵn
        text = file.read_text(encoding="utf-8")
        assert not re.search(r"PASSWORD\s+'|12345678", text), file.name


# bộ chặn của bộ test: chỉ chạy trên database của máy này
def test_the_local_only_guard_names_every_remote_target(local_only_guard):
    assert local_only_guard(get_settings()) == []
    assert local_only_guard(_settings()) == []                                 # mặc định của máy dev đều là localhost
    remote = _settings(postgres_uri="postgresql://admin:secret-pw@db.example.com:5432/shop",
                       booking_pg_uri="host=10.0.0.5 dbname=shop user=booking_rw password=secret-pw",
                       neo4j_uri="neo4j+s://graph.example.com:7687")
    found = local_only_guard(remote)
    assert found == ["POSTGRES_URI -> db.example.com", "BOOKING_PG_URI -> 10.0.0.5", "NEO4J_URI -> graph.example.com"]
    assert "secret-pw" not in " ".join(found)
    assert local_only_guard(_settings(langgraph_pg_uri="postgresql://admin:x@127.0.0.1:5433/langgraph", neo4j_uri="bolt://127.0.0.1:7687")) == []


def test_pytest_refuses_to_start_against_a_remote_database():
    import os

    # PYTHONIOENCODING: tiến trình con in tiếng Việt ra pipe; không ép thì Windows dùng bảng mã của máy (cp1252) và đọc UTF-8 lỗi.
    env = {**os.environ, "POSTGRES_URI": "postgresql://admin:secret-pw@db.example.com:5432/shop", "PYTHONIOENCODING": "utf-8"}
    done = subprocess.run([sys.executable, "-m", "pytest", "tests/unit/test_seeding.py", "-q", "-p", "no:cacheprovider"],
                          cwd=REPO_ROOT, env=env, capture_output=True, text=True, encoding="utf-8", timeout=300)
    output = done.stdout + done.stderr
    assert done.returncode == 2, output[-2000:]
    assert "POSTGRES_URI -> db.example.com" in output and "chỉ chạy khi mọi database nằm trên máy này" in output
    assert "passed" not in output and "secret-pw" not in output


def test_migrate_creates_the_langgraph_database_when_it_is_missing(monkeypatch):
    """Database của LangGraph do `chatbot migrate` tạo; gọi lần hai khi đã có thì không làm gì."""
    import psycopg

    from chatbot.db.checkpointer import ensure_database

    settings, name = get_settings(), "langgraph_test_tmp"
    monkeypatch.setattr(settings, "langgraph_pg_uri", settings.langgraph_pg_uri.rsplit("/", 1)[0] + "/" + name)
    with psycopg.connect(settings.postgres_uri, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {name}")
        try:
            ensure_database()
            ensure_database()
            assert conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
        finally:
            conn.execute(f"DROP DATABASE IF EXISTS {name}")
