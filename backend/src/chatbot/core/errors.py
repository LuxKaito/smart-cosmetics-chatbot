"""Lỗi nghiệp vụ -> mã HTTP. Tầng API dùng bảng này để trả lỗi nhất quán; tầng nghiệp vụ không biết gì về HTTP."""
from __future__ import annotations


class AppError(Exception):
    """Lỗi có mã cho máy (`code`) và câu tiếng Việt cho người dùng (`message`); `details`: trường thêm vào thân JSON."""

    def __init__(self, code: str, message: str, status_code: int = 400, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


# Mã của `chatbot.booking.service.BookingError`; mã không có trong bảng là dữ liệu vào không hợp lệ (422).
BOOKING_STATUS = {
    "NOT_FOUND": 404, "UNKNOWN_CUSTOMER": 404,
    "SLOT_TAKEN": 409, "OVERLAP_SELF": 409, "TOO_MANY": 409, "NOT_ACTIVE": 409, "TOO_LATE": 409,
    "INVALID_STATUS": 409, "TOO_EARLY": 409,             # nhân viên chốt kết quả lịch hẹn (/staff/appointments)
    "SETTINGS_UNAVAILABLE": 503,                         # chưa đọc được cài đặt cửa hàng từ BFF
}


def http_status(code: str) -> int:
    return BOOKING_STATUS.get(code, 422)
