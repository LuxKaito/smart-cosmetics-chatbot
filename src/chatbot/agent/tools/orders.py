"""Tool đơn hàng của chính khách — đọc PostgreSQL qua MCP Toolbox (SQL cố định, role chỉ đọc).

Không tool nào có tham số `customer_id` trong schema LLM thấy: wrapper đọc `runtime.context.customer_id` rồi mới gọi MCP server.
"""
from __future__ import annotations

from langchain.tools import ToolRuntime, tool

from chatbot.agent.tools._shared import NEED_LOGIN, _cid, _mcp


@tool
def get_my_orders(runtime: ToolRuntime, limit: int = 5) -> str:
    """Danh sách ĐƠN HÀNG gần nhất của chính khách đang đăng nhập: mã đơn, ngày đặt, trạng thái, tổng tiền, số món,
    trạng thái thanh toán bằng tiếng Việt (`payment_status_label`; trống = đơn cũ chưa có dữ liệu) và `refund_note` nếu cửa hàng
    đang hoàn tiền.
    Khách hỏi đã đặt BAO NHIÊU đơn -> trả lời theo cột total_orders (tổng mọi đơn), không đếm số dòng của danh sách.

    Args:
        limit: số đơn muốn xem (1-10).
    """
    cid = _cid(runtime)
    return _mcp("postgres", "get_my_orders", {"customer_id": cid, "limit": max(1, min(limit, 10))}) if cid else NEED_LOGIN


@tool
def get_my_order_detail(order_id: str, runtime: ToolRuntime) -> str:
    """Chi tiết MỘT đơn hàng của chính khách: trạng thái, phương thức + trạng thái thanh toán (`payment_status_label`, tiếng
    Việt), ghi chú hoàn tiền (`refund_note`), địa chỉ giao, từng sản phẩm, số lượng, giá, phí, tổng.
    Trả rỗng nếu mã đơn không thuộc khách này.

    Args:
        order_id: mã đơn dạng DH000123, lấy từ câu khách nói hoặc từ get_my_orders.
    """
    cid = _cid(runtime)
    if not cid:
        return NEED_LOGIN
    out = _mcp("postgres", "get_order_detail", {"order_id": order_id.strip().upper(), "customer_id": cid})
    return out if out.strip() not in ("", "null", "[]") else f"Không có đơn {order_id} trong tài khoản của khách."


ORDER_TOOLS = [get_my_orders, get_my_order_detail]
