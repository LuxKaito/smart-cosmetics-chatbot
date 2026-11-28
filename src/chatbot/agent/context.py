"""Security context của phiên chat. `customer_id` đến từ phiên đăng nhập, truyền qua `context=CustomerContext(...)`;
tool đọc bằng `ToolRuntime[CustomerContext]`. Không tool nào nhận `customer_id` làm tham số, nên LLM không thể tra khách khác.

`customer_token` là token khách mà BFF gửi kèm request (HS256, `sub = KH…`): tool đặt lịch chuyển tiếp NGUYÊN token này cho cửa
hàng (`/internal/booking/*`) để cửa hàng tự xác minh khách. Runtime context không được checkpoint lưu và không đi vào prompt;
trường này không hiện trong `repr` để không lọt vào log.
"""
from dataclasses import dataclass, field


@dataclass
class CustomerContext:
    """Security context của một phiên chat — do backend gán sau khi xác thực, KHÔNG do LLM quyết định."""
    customer_id: str | None = None   # None = khách vãng lai chưa đăng nhập
    role: str = "customer"           # customer | admin (admin dùng agent riêng, ngoài gói này)
    customer_token: str | None = field(default=None, repr=False)   # token khách của request; None = vãng lai / chạy ngoài HTTP
