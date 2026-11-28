"""Cấu hình ứng dụng — nơi duy nhất đọc biến môi trường.

`Settings` đọc `.env` ở gốc repo (biến môi trường thật thắng file); mọi module khác lấy cấu hình qua `get_settings()`.
Thư viện ngoài tự đọc `os.environ` (LangChain, LangSmith, Hugging Face, LangGraph) nhận giá trị qua `export_runtime_env()`,
gọi một lần khi gói `chatbot` được import.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import time
from functools import cached_property, lru_cache
from pathlib import Path
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from psycopg.conninfo import conninfo_to_dict
from pydantic import ValidationInfo, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[3]
REPO_ROOT = BACKEND_DIR.parent

ALL_FEATURES = ("rotate_keys", "checkpoint", "evaluator", "memory", "orders", "booking")

# Giữ nguyên văn (không cắt chú thích cùng dòng): mật khẩu / URI / khoá có thể chứa chuỗi " #".
_VERBATIM = {"neo4j_password", "google_api_key", "google_api_keys", "beeknoee_api_key", "postgres_uri", "postgres_ro_uri",
             "postgres_app_password", "langgraph_pg_uri", "redis_url", "booking_pg_uri", "langsmith_api_key", "jwt_secret",
             "r2_access_key_id", "r2_secret_access_key"}
_LOWERCASE = {"gemini_thinking_level", "embedding_device", "booking_notify_mode", "app_env"}


def _hhmm(value: str) -> time:
    h, m = value.split(":")
    return time(int(h), int(m))


@dataclass(frozen=True)
class Service:
    code: str
    name: str
    minutes: int
    prepare: tuple[str, ...] = ()       # "chuẩn bị trước buổi hẹn" — in trong email


SERVICES: dict[str, Service] = {
    "soi_da": Service(
        "soi_da", "Soi da & tư vấn chăm sóc da 1:1", 30,
        ("Để mặt mộc hoặc trang điểm thật nhẹ để chuyên viên xem da chính xác hơn.",
         "Mang theo (hoặc chụp ảnh) các sản phẩm bạn đang dùng.",
         "Ghi lại những thành phần từng làm bạn kích ứng, nếu có."),
    ),
    "tu_van_routine": Service(
        "tu_van_routine", "Tư vấn routine & sản phẩm cá nhân hoá", 45,
        ("Nghĩ trước mục tiêu chăm da và khoảng ngân sách mỗi tháng.",
         "Mang theo (hoặc chụp ảnh) các sản phẩm bạn đang dùng.",
         "Ghi lại những thành phần từng làm bạn kích ứng, nếu có."),
    ),
}


@dataclass(frozen=True)
class BookingConfig:
    """Cấu hình đặt lịch ở dạng nghiệp vụ dùng (múi giờ, giờ mở cửa đã phân tích) — lấy qua `get_settings().booking`."""
    shop_name: str
    shop_email: str
    shop_address: str
    shop_hotline: str
    shop_maps_url: str

    tz: ZoneInfo
    open_at: time
    close_at: time
    slot_minutes: int
    consultants: int
    lead_minutes: int                   # đặt / đổi / huỷ trước ít nhất
    max_days_ahead: int
    max_active_per_customer: int

    pg_uri: str

    # auto = có token Google thì gửi thật, chưa có thì dry_run (ghi email ra backend/var/outbox/, không gọi Google)
    notify_mode: str
    # Thư lịch hẹn chỉ gửi tới email khách đã tự xác minh (customers.notify_email). Hai giới hạn cho thư chứa mã xác minh:
    # mỗi khách tối đa `verify_per_customer_day` thư / ngày, cả cửa hàng tối đa `verify_global_day` thư / ngày.
    verify_per_customer_day: int
    verify_global_day: int
    oauth_client_file: Path
    token_file: Path
    calendar_id: str                    # rỗng = đọc calendar.json nằm cạnh token
    outbox_dir: Path

    @property
    def address_ready(self) -> bool:
        return bool(self.shop_address) and "chưa cấu hình" not in self.shop_address

    @property
    def live(self) -> bool:
        # Chưa có địa chỉ cửa hàng thì KHÔNG gửi thư thật: thư xác nhận thiếu địa điểm là thư sai gửi tới khách.
        if self.notify_mode == "dry_run" or not self.address_ready:
            return False
        if self.notify_mode == "live":
            return True
        return self.token_file.exists()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    # Neo4j
    neo4j_uri: str = "bolt://127.0.0.1:7687"
    neo4j_username: str = "neo4j"
    neo4j_password: str = "12345678"

    # LLM
    gemini_chat_model: str = "gemini-3.5-flash-lite"
    # Advisor dùng khi model chính quá tải / key không dùng được; nhiều model cách nhau dấu phẩy, thử theo thứ tự; rỗng = không dự phòng
    gemini_fallback_model: str = "gemini-3.1-flash-lite"
    gemini_thinking_level: str = "minimal"          # minimal | low | medium | high; rỗng = mặc định của model
    gemini_cooldown: float = 65                     # giây một key nghỉ sau khi dính 429
    gemini_timeout: float = 30                      # giây tối đa cho một request Gemini của Advisor / memory-writer; quá hạn là lỗi
    google_api_key: str = ""
    google_api_keys: Annotated[list[str], NoDecode] = []     # GOOGLE_API_KEYS=key1,key2,… để xoay vòng
    # Cổng Beeknoee (API kiểu OpenAI): model có tên dạng `beeknoee:<mã model>` được gọi qua đây thay vì gọi thẳng Google
    beeknoee_api_key: str = ""
    beeknoee_base_url: str = "https://platform.beeknoee.com/v1"
    beeknoee_max_tokens: int = 4096                 # token ra tối đa mỗi lần gọi; Beeknoee mặc định 1000 nếu không gửi

    # Embedding
    hf_embedding_model: str = "AITeamVN/Vietnamese_Embedding_v2"
    hf_token: str = ""                              # tuỳ chọn — token đọc của Hugging Face
    embedding_device: str = "auto"                  # auto = có GPU thì dùng GPU; đặt "cuda"/"cpu" để ép
    embedding_fp16: bool = True
    embedding_batch_size: int = 16

    # PostgreSQL · Redis · LangSmith
    # Mọi URI / mật khẩu mặc định ở đây và ở mục Neo4j, đặt lịch là của stack docker-compose.yml trên MÁY DEV;
    # môi trường thật phải đặt giá trị riêng trong .env.
    postgres_uri: str = "postgresql://admin:12345678@127.0.0.1:5433/smart_cosmetics"
    postgres_ro_uri: str = "postgresql://chatbot_ro:chatbot_ro_12345678@127.0.0.1:5433/smart_cosmetics"   # role chỉ đọc của MCP Toolbox
    postgres_app_password: str = "app_12345678"     # mật khẩu role app_rw (đọc / ghi nghiệp vụ)
    langgraph_pg_uri: str = "postgresql://admin:12345678@127.0.0.1:5433/langgraph"
    langgraph_strict_msgpack: bool = False
    redis_url: str = "redis://127.0.0.1:6379/0"
    langsmith_tracing: bool = False
    langsmith_api_key: str = ""
    langsmith_project: str = ""
    langsmith_endpoint: str = ""                    # tài khoản ngoài vùng US: https://apac.api.smith.langchain.com (APAC)
    langsmith_tracing_sampling_rate: float = 1.0     # tỉ lệ lượt chat được gửi trace (0-1), giảm để giữ hạn mức gói free

    # MCP server mà agent dùng (đặt lịch, đơn hàng)
    # Để trống (mặc định): backend tự chạy server như tiến trình con (stdio). Có URL: nối tới server đang chạy sẵn ở nơi khác
    # qua Streamable HTTP.
    mcp_booking_url: str = ""
    mcp_toolbox_url: str = ""

    # Lớp tính năng
    chatbot_features: str | None = None             # không khai báo = bật hết; chuỗi rỗng = tắt hết (bảng ablation)
    chatbot_stats: bool = False                     # in bộ đếm của Evaluator khi tiến trình kết thúc
    evaluator_model: str = "gemini-3.1-flash-lite"
    evaluator_timeout: float = 12                   # giây (Gemini API từ chối deadline < 10 s) — chậm hơn thì coi như lỗi và fail-open
    evaluator_pause: float = 300                    # giây Evaluator nghỉ sau một lỗi quá tải của Google (0 = không nghỉ)

    # Cửa hàng + đặt lịch tư vấn
    shop_name: str = "LuxBerry Beauty"
    shop_email: str = "luxberry.shop168@gmail.com"
    shop_address: str = "(chưa cấu hình SHOP_ADDRESS trong .env)"
    shop_hotline: str = ""
    shop_maps_url: str = ""
    booking_tz: str = "Asia/Ho_Chi_Minh"
    booking_open: str = "09:00"
    booking_close: str = "20:00"
    booking_slot_minutes: int = 30
    booking_consultants: int = 2
    booking_lead_minutes: int = 120
    booking_max_days_ahead: int = 14
    booking_max_active: int = 2
    booking_pg_uri: str = "postgresql://booking_rw:booking_12345678@127.0.0.1:5433/smart_cosmetics"
    booking_notify_mode: str = "auto"
    booking_verify_per_customer_day: int = 5       # thư mã xác minh email mỗi khách được nhận trong một ngày
    booking_verify_global_day: int = 200           # tổng thư mã xác minh cả cửa hàng gửi trong một ngày (Gmail giới hạn ~500)
    booking_calendar_id: str = ""
    google_oauth_client_file: str = "secrets/google/client_secret.json"     # tương đối so với backend/
    google_token_file: str = "secrets/google/token.json"

    # Ứng dụng (FastAPI + Next.js)
    # Chỉ đúng giá trị "dev" mới mở các đường dẫn thử (/auth/dev-login, /auth/demo-customers) và cho phép chạy tạm khi thiếu
    # checkpointer bền; mọi giá trị khác là môi trường thật. Mặc định là môi trường thật: quên đặt biến thì không mở gì thêm.
    app_env: str = "production"
    jwt_secret: str = ""                            # bắt buộc, tối thiểu 32 ký tự — server từ chối khởi động nếu thiếu
    jwt_expire_minutes: int = 720
    # Ba khoá dưới đây để khớp với token do backend CRM cấp (cùng JWT_SECRET, HS256). Để trống = không kiểm tra `iss` / `aud`.
    jwt_issuer: str = ""
    jwt_audience: str = ""
    jwt_customer_claim: str = "sub"                 # claim chứa mã khách (KH0169); khác "sub" thì thiếu claim = khách vãng lai
    frontend_url: str = "http://localhost:3000"
    demo_customer_ids: Annotated[list[str], NoDecode] = ["KH0169", "KH0164", "KH0018", "KH0401"]     # khách mẫu của GET /auth/demo-customers (chỉ khi APP_ENV=dev)
    warmup: bool = True                             # nạp sẵn Neo4j + model embedding lúc khởi động (tắt trong test / máy yếu)

    # Soi da (AI Skin Mirror)
    skin_model_dir: Path = BACKEND_DIR / "var" / "models" / "skin"     # tuỳ chọn: tệp model ở đây được ưu tiên hơn tệp đi kèm (backend/models/skin)
    skin_photo_dir: Path | None = None                                  # chỉ test / chạy offline: thư mục thay cho R2
    # Cloudflare R2 (bucket riêng tư) cho ảnh phân tích da: đủ bốn giá trị thì lưu lên R2 thay vì thư mục trên máy.
    r2_account_id: str = ""
    r2_bucket: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_prefix: str = "chatbot/skin-photos"                              # thư mục của chatbot trong bucket dùng chung
    skin_explain: bool = True                       # Gemini viết lời giải thích từ SỐ LIỆU (không gửi ảnh); lỗi thì dùng câu mẫu
    skin_guest_ttl_hours: int = 24                  # hồ sơ phân tích da của khách vãng lai giữ bao lâu nếu họ không đăng nhập

    # Tìm sản phẩm bằng ảnh
    product_image_dir: Path = BACKEND_DIR / "var" / "product_images"   # ảnh kho đã tải (cache/) + chỉ mục vector (index.npz)

    # Cắt chú thích cùng dòng theo ĐÚNG quy tắc python-dotenv (khoảng trắng rồi '#').
    # Bẫy: VS Code tự nạp .env vào tiến trình bằng parser RIÊNG, không cắt phần "# ...", mà biến môi trường thắng file
    # -> GEMINI_THINKING_LEVEL thành 'minimal   # minimal | low | medium | high', không phải 'minimal'.
    @field_validator("*", mode="before")
    @classmethod
    def _strip_inline_comment(cls, value: Any, info: ValidationInfo) -> Any:
        name = info.field_name
        if not isinstance(value, str) or name in _VERBATIM:
            return value
        value = re.split(r"\s+#", value)[0].strip()
        field = cls.model_fields[name]
        if value == "" and field.annotation in (int, float, bool):
            return field.get_default()
        return value.lower() if name in _LOWERCASE else value

    @field_validator("google_api_keys", "demo_customer_ids", mode="before")
    @classmethod
    def _split_list(cls, value: Any, info: ValidationInfo) -> Any:
        if not isinstance(value, str):
            return value
        if info.field_name == "demo_customer_ids":
            value = re.split(r"\s+#", value)[0].upper()
        return [k.strip() for k in value.split(",") if k.strip()]

    @property
    def features(self) -> set[str]:
        raw = self.chatbot_features
        if raw is None:
            return set(ALL_FEATURES)
        return {f for f in re.split(r"[,\s]+", re.split(r"\s+#", raw)[0].strip().lower()) if f in ALL_FEATURES}

    @property
    def is_dev(self) -> bool:
        return self.app_env == "dev"

    def role_password(self, role: str) -> str:
        """Mật khẩu của một role PostgreSQL do migration tạo. Role nào ứng dụng dùng để kết nối thì lấy từ chính URI kết nối đó,
        nên mật khẩu migration đặt và mật khẩu ứng dụng dùng luôn là một."""
        if role == "app_rw":
            return self.postgres_app_password
        env_name, uri = {"chatbot_ro": ("POSTGRES_RO_URI", self.postgres_ro_uri),
                         "booking_rw": ("BOOKING_PG_URI", self.booking_pg_uri)}[role]
        info = conninfo_to_dict(uri)
        if info.get("user") != role or not info.get("password"):
            raise ValueError(f"{env_name} phải là URI kết nối của role {role} và có mật khẩu: migration tạo role này với mật khẩu lấy từ đó.")
        return info["password"]

    @property
    def toolbox_env(self) -> dict[str, str]:
        """Thông tin kết nối mà backend/mcp-toolbox/tools.yaml đọc từ biến môi trường, lấy từ POSTGRES_RO_URI."""
        info = conninfo_to_dict(self.postgres_ro_uri)
        return {"TOOLBOX_PG_HOST": str(info.get("host") or "127.0.0.1"), "TOOLBOX_PG_PORT": str(info.get("port") or 5432),
                "TOOLBOX_PG_DATABASE": str(info.get("dbname") or ""), "TOOLBOX_PG_USER": str(info.get("user") or ""),
                "TOOLBOX_PG_PASSWORD": str(info.get("password") or "")}

    @property
    def chat_model(self) -> str:
        return self.gemini_chat_model

    @property
    def first_google_api_key(self) -> str:
        return self.google_api_key or (self.google_api_keys[0] if self.google_api_keys else "")

    @cached_property
    def booking(self) -> BookingConfig:
        return BookingConfig(
            shop_name=self.shop_name, shop_email=self.shop_email, shop_address=self.shop_address,
            shop_hotline=self.shop_hotline, shop_maps_url=self.shop_maps_url,
            tz=ZoneInfo(self.booking_tz), open_at=_hhmm(self.booking_open), close_at=_hhmm(self.booking_close),
            slot_minutes=self.booking_slot_minutes, consultants=self.booking_consultants,
            lead_minutes=self.booking_lead_minutes, max_days_ahead=self.booking_max_days_ahead,
            max_active_per_customer=self.booking_max_active, pg_uri=self.booking_pg_uri,
            notify_mode=self.booking_notify_mode, verify_per_customer_day=self.booking_verify_per_customer_day,
            verify_global_day=self.booking_verify_global_day,
            oauth_client_file=BACKEND_DIR / self.google_oauth_client_file, token_file=BACKEND_DIR / self.google_token_file,
            calendar_id=self.booking_calendar_id, outbox_dir=BACKEND_DIR / "var" / "outbox",
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


def export_runtime_env() -> None:
    """Đưa ra `os.environ` những giá trị mà thư viện ngoài tự đọc ở đó. Phải chạy TRƯỚC khi import langgraph:
    langgraph đọc LANGGRAPH_STRICT_MSGPACK ngay lúc import."""
    s = get_settings()
    exported = {
        "GOOGLE_API_KEY": s.first_google_api_key,           # ChatGoogleGenerativeAI đọc GOOGLE_API_KEY
        "HF_TOKEN": s.hf_token,                             # bỏ cảnh báo "unauthenticated requests", tăng hạn tải của HF Hub
        "LANGSMITH_TRACING": "true" if s.langsmith_tracing else "false",
        "LANGSMITH_API_KEY": s.langsmith_api_key,
        "LANGSMITH_PROJECT": s.langsmith_project,
        "LANGSMITH_ENDPOINT": s.langsmith_endpoint,
        "LANGSMITH_TRACING_SAMPLING_RATE": str(s.langsmith_tracing_sampling_rate) if s.langsmith_tracing_sampling_rate < 1 else "",
        "LANGGRAPH_STRICT_MSGPACK": "true" if s.langgraph_strict_msgpack else "false",
    }
    os.environ.update({key: value for key, value in exported.items() if value})


def child_process_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Môi trường cho tiến trình con (MCP server chạy stdio): thừa hưởng của tiến trình cha, ép UTF-8 cho stdout."""
    return {**os.environ, "PYTHONIOENCODING": "utf-8", **(extra or {})}
