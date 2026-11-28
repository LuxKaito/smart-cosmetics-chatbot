"""Security context của phiên chat. `customer_id` đến từ phiên đăng nhập, truyền qua `context=CustomerContext(...)`;
tool đọc bằng `ToolRuntime[CustomerContext]`. Không tool nào nhận `customer_id` làm tham số, nên LLM không thể tra khách khác."""
from dataclasses import dataclass


@dataclass
class CustomerContext:
    """Security context của một phiên chat — do backend gán sau khi xác thực, KHÔNG do LLM quyết định."""
    customer_id: str | None = None   # None = khách vãng lai chưa đăng nhập
    role: str = "customer"           # customer | admin (admin dùng agent riêng, ngoài gói này)
