"""Đọc / dọn lịch hẹn THẬT của khách thử ở dịch vụ booking của cửa hàng (qua BFF `/internal/booking/*`), cho tests/api và
tests/integration. Lịch hẹn không còn nằm trong database của chatbot.

Cần: BFF đang chạy ở SHOP_API_URL (chạy trên máy: http://localhost:3300/api/v1), và JWT_SECRET / JWT_ISSUER / JWT_AUDIENCE của
chatbot trùng CHATBOT_JWT_* của backend — token do `create_access_token` ký khi đó được BFF nhận như token khách thật. Khách thử
phải có tài khoản ở user-access của cửa hàng (dữ liệu mẫu KH0001…).

Dọn = HUỶ (cửa hàng không xoá lịch): test chỉ dùng ngày cách hôm nay >= 10 ngày nên luôn huỷ được.
"""
from __future__ import annotations

from datetime import datetime

from chatbot.booking.shop_client import BookingClient
from chatbot.core.config import get_settings
from chatbot.core.security import create_access_token

CLEANUP_REASON = "Dọn lịch thử của bộ test chatbot"
_client: BookingClient | None = None


def shop() -> BookingClient:
    global _client
    if _client is None:
        _client = BookingClient(get_settings().shop_api_url)
    return _client


def token_for(customer_id: str) -> str:
    return create_access_token(customer_id)


def appointments_of(customer_id: str) -> list[tuple[str, str]]:
    """[(mã lịch, trạng thái)] các lịch ĐANG HIỆU LỰC (confirmed, chưa kết thúc) của khách ở cửa hàng."""
    now = datetime.now(get_settings().booking.tz)
    return [(a["code"], a["status"]) for a in shop().my(token_for(customer_id))
            if a["status"] == "confirmed" and datetime.fromisoformat(a["endsAt"]) > now]


def cancel_all(customer_ids) -> None:
    """Huỷ mọi lịch đang hiệu lực của các khách thử (thư báo huỷ đi Mailpit khi MAIL_HOST trống)."""
    for customer_id in customer_ids:
        token = token_for(customer_id)
        for code, _ in appointments_of(customer_id):
            shop().cancel(token, code, CLEANUP_REASON)
