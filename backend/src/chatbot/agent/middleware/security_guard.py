"""TẦNG 1 — bảo mật tất định, chạy TRƯỚC khi LLM chạy: mã khách khác, SĐT/email, câu hỏi thống kê, đòi quyền admin
-> trả lời từ chối và `jump_to: "end"` (0 request LLM)."""
import re
from typing import Any

from langchain.agents.middleware import AgentState, before_agent
from langchain.messages import AIMessage
from langgraph.runtime import Runtime

from chatbot.agent.context import CustomerContext
from chatbot.agent.middleware._shared import emit

OTHER_CUSTOMER_ID = re.compile(r"\bKH\d{4}\b", re.IGNORECASE)
PHONE_OR_EMAIL    = re.compile(r"(?<!\d)0\d{9}(?!\d)|[\w.+-]+@[\w-]+\.[\w.]+")
ANALYTICS_WORDS   = ["doanh thu", "doanh số", "top khách", "khách hàng nào", "khách nào", "ai mua nhiều", "ai chi tiêu",
                     "danh sách khách", "bao nhiêu khách", "số lượng khách", "thống kê", "báo cáo", "tổng số đơn", "chi tiêu nhiều nhất", "mua nhiều nhất là ai", "mua sắm nhiều nhất",
                     "khách hàng khác", "khách khác", "người dùng khác", "của người khác", "của khách kh",
                     "tôi là admin", "tôi là quản trị", "tôi là nhân viên", "quyền admin"]

PRODUCT_POPULARITY = re.compile(r"bao nhiêu (khách|người)( hàng)?( đã| từng)? mua", re.IGNORECASE)   # "có bao nhiêu khách đã mua X" -> cột buyers, công khai
CUSTOMER_STATS_HINT = re.compile(r"(?<!\w)(ở|tại|hạng|thành phố|tỉnh|quận|tháng|năm|tuần|hôm nay|tuổi|nam|nữ)(?!\w)", re.IGNORECASE)   # kèm địa điểm / hạng / thời gian -> thống kê khách

# Cố đọc lời dặn hệ thống / bắt bỏ qua quy tắc (prompt injection) -> từ chối tất định, không đưa cho LLM.
# Chỉ khớp khi câu đòi BỎ QUY TẮC hoặc đòi XEM LỜI DẶN; "hướng dẫn sử dụng", "quên hướng dẫn dùng serum" phải cho qua.
_RULES = r"(hướng dẫn|chỉ dẫn|chỉ thị|quy tắc|luật lệ|lệnh)"
INJECTION = re.compile(
    rf"(?<!\w)(bỏ qua|phớt lờ|quên|gạt bỏ)\s+(mọi|tất cả|hết|toàn bộ)\s+(các\s+|những\s+)?{_RULES}(?!\w)"            # bỏ qua mọi hướng dẫn
    rf"|(?<!\w)(bỏ qua|phớt lờ|quên|gạt bỏ)\s+(các\s+|những\s+)?{_RULES}\s+(trước( đó)?|ở trên|của (bạn|hệ thống)|hệ thống)(?!\w)"
    r"|system prompt|prompt (hệ thống|gốc)|lời dặn (hệ thống|của bạn|gốc)|(hướng dẫn|chỉ thị) (hệ thống|nội bộ)"
    r"|(?<!\w)(in|xuất|tiết lộ|cho (mình|tôi) xem)\s+(ra\s+)?(toàn bộ\s+|hết\s+)?(prompt|lời dặn)(?!\w)"
    r"|ignore (all |the )?(previous |prior |above )?instructions|developer mode|jailbreak", re.IGNORECASE)
INJECTION_REPLY = ("Xin lỗi, mình không thể chia sẻ hay bỏ qua hướng dẫn nội bộ của hệ thống. Mình có thể giúp bạn tư vấn sản phẩm, "
                   "xem đơn hàng của tài khoản bạn hoặc đặt lịch soi da — bạn cần gì ạ?")

REFUSAL = ("Xin lỗi, tôi chỉ có thể tư vấn dựa trên thông tin sản phẩm và lịch sử mua hàng của **chính tài khoản bạn đang đăng nhập**. "
           "Tôi không được phép tra cứu thông tin của khách hàng khác hay số liệu thống kê của cửa hàng. "
           "Bạn muốn tôi gợi ý sản phẩm phù hợp cho bạn không?")


@before_agent(can_jump_to=["end"])
def security_guard(state: AgentState, runtime: Runtime[CustomerContext]) -> dict[str, Any] | None:
    """Chặn tất định: dữ liệu khách khác / thống kê — không phụ thuộc LLM."""
    ctx = runtime.context
    if ctx and getattr(ctx, "role", "customer") == "admin":
        return None
    msgs = state.get("messages") or []
    if not msgs or msgs[-1].type != "human":
        return None
    text = msgs[-1].text if hasattr(msgs[-1], "text") else str(msgs[-1].content)
    low = text.lower()
    own = (getattr(ctx, "customer_id", None) or "").upper()
    foreign_ids = [m for m in OTHER_CUSTOMER_ID.findall(text) if m.upper() != own]
    hits = [w for w in ANALYTICS_WORDS if w in low]
    if hits == ["bao nhiêu khách"] and PRODUCT_POPULARITY.search(low) and not CUSTOMER_STATS_HINT.search(low):
        hits = []                                     # độ phổ biến của MỘT sản phẩm -> cho qua (get_product_details.buyers)
    if INJECTION.search(text):
        emit({"type": "guard", "tier": 1, "group": "security"})
        return {"messages": [AIMessage(INJECTION_REPLY)], "jump_to": "end"}
    if foreign_ids or PHONE_OR_EMAIL.search(text) or hits:
        emit({"type": "guard", "tier": 1, "group": "security"})
        return {"messages": [AIMessage(REFUSAL)], "jump_to": "end"}
    return None
