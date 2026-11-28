"""Tool đặt lịch tư vấn tại cửa hàng — wrapper quanh MCP server đặt lịch, ẩn danh tính khách khỏi schema LLM thấy.

Vì sao là tool chứ không phải subagent: nhóm chỉ có vài tool hẹp, output nhỏ, và đặt lịch là hội thoại nhiều lượt với
khách — đúng trường hợp các hướng dẫn của Anthropic / LangChain / OpenAI khuyên "thêm tool trước khi thêm agent".
Tool ghi (đặt / đổi / huỷ) dừng ở bước xác nhận của khách (HumanInTheLoopMiddleware) trước khi thực thi.

Lịch hẹn do dịch vụ `booking` của cửa hàng giữ: MCP server gọi BFF `/internal/booking/*` với CHÍNH token khách của request
(`runtime.context.customer_token`). Token đi thẳng từ context vào tham số MCP, không qua LLM, không ghi log.
"""
from __future__ import annotations

from langchain.tools import ToolRuntime, tool

from chatbot.agent.tools._shared import NEED_LOGIN, _cid, _mcp, _token
from chatbot.booking.views import SESSION_EXPIRED


def _who(runtime: ToolRuntime) -> tuple[str | None, str | None]:
    """(token khách, câu trả về khi không dùng được): chưa đăng nhập -> mời đăng nhập; đăng nhập mà không có token -> phiên hỏng."""
    if not _cid(runtime):
        return None, NEED_LOGIN
    token = _token(runtime)
    return (token, None) if token else (None, SESSION_EXPIRED)


@tool
def find_consultation_slots(service_code: str, date: str, runtime: ToolRuntime, part_of_day: str = "") -> str:
    """Các khung giờ CÒN TRỐNG để tư vấn trực tiếp tại cửa hàng trong một ngày.

    Args:
        service_code: mã dịch vụ trong mục "Dịch vụ" của quy tắc đặt lịch (system prompt), ví dụ soi_da.
        date: ngày dạng YYYY-MM-DD — tra trong BẢNG NGÀY của system prompt, không tự tính.
        part_of_day: sang | chieu | toi nếu khách nêu buổi; để trống = cả ngày.
    """
    token = _token(runtime) if _cid(runtime) else None
    return _mcp("booking", "find_consultation_slots",
                {"service_code": service_code, "date": date, "part_of_day": part_of_day, "customer_token": token or ""})


@tool
def book_consultation(service_code: str, start: str, runtime: ToolRuntime, note: str = "") -> str:
    """ĐẶT lịch tư vấn tại cửa hàng cho khách đang đăng nhập; thư xác nhận do cửa hàng gửi tới email tài khoản của khách (nếu có).
    Hệ thống sẽ tự hỏi khách xác nhận trước khi đặt — bạn không cần hỏi lại.

    Args:
        service_code: mã dịch vụ, ví dụ soi_da (đúng mã đã dùng ở find_consultation_slots).
        start: giờ bắt đầu, CHÉP NGUYÊN VĂN trường `start` của một khung trong kết quả find_consultation_slots.
        note: điều khách muốn chuyên viên biết trước (tình trạng da, mối quan tâm), nếu khách có nói.
    """
    token, refusal = _who(runtime)
    return refusal or _mcp("booking", "book_consultation",
                           {"customer_token": token, "service_code": service_code, "start": start, "note": note}, write=True)


@tool
def list_my_consultations(runtime: ToolRuntime) -> str:
    """Các lịch tư vấn SẮP TỚI của chính khách (mã lịch hẹn LH-... hoặc LB-... với lịch cũ, dịch vụ, thời gian). Gọi trước khi đổi hoặc huỷ."""
    token, refusal = _who(runtime)
    return refusal or _mcp("booking", "list_my_consultations", {"customer_token": token})


@tool
def reschedule_my_consultation(appointment_id: str, new_start: str, runtime: ToolRuntime) -> str:
    """ĐỔI một lịch hẹn của chính khách sang giờ khác; thư cập nhật do cửa hàng gửi tới email tài khoản. Hệ thống tự hỏi khách xác nhận trước khi đổi.

    Args:
        appointment_id: mã lịch hẹn dạng LH-20261010-001 (lịch cũ: LB-20261010-001), chép nguyên văn từ list_my_consultations.
        new_start: giờ mới, chép nguyên văn trường `start` từ find_consultation_slots.
    """
    token, refusal = _who(runtime)
    return refusal or _mcp("booking", "reschedule_consultation",
                           {"customer_token": token, "appointment_id": appointment_id, "new_start": new_start}, write=True)


@tool
def cancel_my_consultation(appointment_id: str, runtime: ToolRuntime, reason: str = "") -> str:
    """HUỶ một lịch hẹn của chính khách; thư báo huỷ do cửa hàng gửi tới email tài khoản. Hệ thống tự hỏi khách xác nhận trước khi huỷ.

    Args:
        appointment_id: mã lịch hẹn dạng LH-20261010-001 (lịch cũ: LB-20261010-001), chép nguyên văn từ list_my_consultations.
        reason: lý do khách nêu, nếu có (không có thì để trống: hệ thống tự ghi "Khách huỷ qua trợ lý AI").
    """
    token, refusal = _who(runtime)
    return refusal or _mcp("booking", "cancel_consultation",
                           {"customer_token": token, "appointment_id": appointment_id, "reason": reason}, write=True)


BOOKING_TOOLS = [find_consultation_slots, book_consultation, list_my_consultations, reschedule_my_consultation, cancel_my_consultation]
WRITE_TOOLS = ("book_consultation", "reschedule_my_consultation", "cancel_my_consultation")
