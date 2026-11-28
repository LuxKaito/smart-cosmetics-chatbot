"""Lỗi có mã của tầng API (`AppError`): trả về dạng JSON `{code, message}` (xem chatbot.api.errors)."""
from __future__ import annotations


class AppError(Exception):
    """Lỗi có mã cho máy (`code`) và câu tiếng Việt cho người dùng (`message`); `details`: trường thêm vào thân JSON."""

    def __init__(self, code: str, message: str, status_code: int = 400, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}

