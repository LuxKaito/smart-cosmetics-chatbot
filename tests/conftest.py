"""Cấu hình chung của bộ test: chạy nhanh, KHÔNG gọi Gemini, KHÔNG gọi Google Calendar hay BFF, và CHỈ chạy trên dịch vụ của máy này.

Các biến môi trường dưới đây phải được đặt TRƯỚC khi gói `chatbot` được import (Settings đọc môi trường một lần rồi cache);
MCP server đặt lịch chạy như tiến trình con cũng thừa hưởng chúng.
"""
import os
import tempfile
from urllib.parse import urlsplit

import pytest
from psycopg.conninfo import conninfo_to_dict

os.environ["BOOKING_NOTIFY_MODE"] = "dry_run"       # không gọi Google Calendar (thư lịch hẹn chỉ ghi vào notification_outbox)
os.environ["LANGSMITH_TRACING"] = "false"           # lượt chạy bằng model kịch bản không đẩy trace lên LangSmith
os.environ["R2_BUCKET"] = ""                         # ảnh phân tích da ghi ra thư mục trên máy, không lên R2 thật
os.environ["SKIN_PHOTO_DIR"] = tempfile.mkdtemp(prefix="skin_photos_")   # ... và là thư mục tạm, không phải var/ của repo

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def non_local_targets(settings) -> list[str]:
    """Các kết nối đang trỏ ra ngoài máy này, dạng `TÊN_BIẾN -> máy chủ` (không kèm tài khoản hay mật khẩu)."""
    found = []
    for name in ("POSTGRES_URI", "POSTGRES_RO_URI", "BOOKING_PG_URI", "LANGGRAPH_PG_URI"):
        try:
            hosts = (conninfo_to_dict(getattr(settings, name.lower())).get("host") or "localhost").split(",")
        except Exception:
            hosts = ["(không đọc được chuỗi kết nối)"]
        found += [f"{name} -> {host}" for host in hosts if host not in LOCAL_HOSTS]
    neo4j_host = urlsplit(settings.neo4j_uri).hostname or "(không đọc được địa chỉ)"
    if neo4j_host not in LOCAL_HOSTS:
        found.append(f"NEO4J_URI -> {neo4j_host}")
    return found


def pytest_sessionstart(session):
    """Bộ test tạo và XOÁ lịch hẹn của khách KH0001–KH0015 bằng tài khoản admin (và đọc Neo4j thật):
    dừng ngay nếu có kết nối nào không trỏ về máy này."""
    from chatbot.core.config import get_settings

    outside = non_local_targets(get_settings())
    if outside:
        pytest.exit("Bộ test ghi và xoá dữ liệu thật nên chỉ chạy khi mọi database nằm trên máy này (localhost / 127.0.0.1). "
                    "Đang trỏ ra ngoài: " + "; ".join(outside) + ". Sửa .env hoặc biến môi trường rồi chạy lại.", returncode=2)


@pytest.fixture(scope="session")
def local_only_guard():
    """Hàm kiểm tra của bộ chặn ở trên, cho test của chính nó (chế độ importlib không cho import conftest trực tiếp)."""
    return non_local_targets


_sample_source = None


@pytest.fixture(autouse=True)
def shop_settings_offline(monkeypatch):
    """Mọi test đọc cài đặt cửa hàng từ tests/shop_sample.py thay vì gọi BFF (`GET /shop`). Test cần trường hợp chưa đọc được
    cài đặt thì tự thay `shop_settings.current`. MCP server chạy như tiến trình con (tests/integration) vẫn đọc BFF thật ở
    SHOP_API_URL."""
    global _sample_source
    from tests.shop_sample import SAMPLE_SHOP

    from chatbot.core import shop_settings

    if _sample_source is None:          # import `chatbot` chỉ sau khi đã đặt biến môi trường ở đầu file
        _sample_source = shop_settings.ShopSettingsSource(lambda: SAMPLE_SHOP)
    monkeypatch.setattr(shop_settings, "source", lambda: _sample_source)
