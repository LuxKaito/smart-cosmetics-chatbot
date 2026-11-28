"""Hàm dùng chung của các tool: đọc customer_id từ context của phiên, gọi MCP server, câu trả về khi chưa đăng nhập."""
import json
import logging
import re

from langchain.tools import ToolRuntime

from chatbot.mcp.client import McpToolError, client

log = logging.getLogger(__name__)


def _json(data) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def _last_user_text(runtime) -> str:
    """Câu khách vừa nói trong lượt này (rỗng khi tool chạy ngoài một cuộc trò chuyện)."""
    try:
        msgs = (runtime.state or {}).get("messages") or []
        for m in reversed(msgs):
            if m.type == "human":
                return m.text if hasattr(m, "text") else str(m.content)
    except Exception:
        pass
    return ""


def _cid(runtime: ToolRuntime) -> str | None:
    ctx = getattr(runtime, "context", None)
    return getattr(ctx, "customer_id", None) if ctx else None


NOT_LOGGED_IN = ("Bạn chưa đăng nhập nên tôi không có lịch sử mua hàng để cá nhân hoá. "
                 "Hãy hỏi khách về nhu cầu (loại sản phẩm), khoảng giá và loại da/tình trạng da, rồi dùng filter_products hoặc search_products_semantic.")
NO_HISTORY = ("Khách đã đăng nhập nhưng CHƯA có lịch sử mua hàng (khách mới). Không suy đoán sở thích. "
              "Hãy hỏi khách 1-2 câu về nhu cầu, khoảng giá, loại da/tình trạng da rồi dùng filter_products / search_products_semantic / build_my_routine(skin_type=...).")


NEED_LOGIN = "Khách CHƯA đăng nhập nên không dùng được chức năng này. Hãy mời khách đăng nhập tài khoản rồi thử lại."


def _mcp(server: str, tool_name: str, args: dict, *, write: bool = False) -> str:
    """Gọi một tool của MCP server. `write=True` cho tool ghi: khi server không trả lời thì KHÔNG biết thao tác đã ghi hay chưa."""
    try:
        return client(server).call(tool_name, args)
    except McpToolError as exc:                           # lỗi nghiệp vụ: đưa nguyên thông báo (có hướng xử lý) cho model
        return f"KHÔNG THỰC HIỆN ĐƯỢC — {re.sub(r'^Error executing tool \w+: ', '', str(exc))}"
    except Exception as exc:                              # server chết / timeout: nói thật, không để model bịa kết quả
        log.error(f"MCP {server}.{tool_name} lỗi: {type(exc).__name__}: {exc}")
        if write:
            return (f"LỖI HỆ THỐNG ({type(exc).__name__}) — KHÔNG RÕ thao tác đã được ghi hay chưa. Gọi list_my_consultations để "
                    "xem lịch hiện có của khách rồi mới trả lời; chưa kiểm tra thì không nói là đã làm hay chưa làm.")
        return f"LỖI HỆ THỐNG ({type(exc).__name__}) — chưa thực hiện được. Xin lỗi khách và mời thử lại sau ít phút."
