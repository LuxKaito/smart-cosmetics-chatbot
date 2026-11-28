from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class EmailState(BaseModel):
    """Email nhận thư của khách đang đăng nhập. Không bao giờ chứa mã xác minh."""
    email: str | None = Field(description="email đã xác minh; null = chưa có, thư lịch hẹn sẽ không được gửi")
    verified_at: datetime | None
    pending_email: str | None = Field(description="email đang chờ nhập mã; null = không có mã nào đang chờ")
    expires_in: int = Field(description="số giây còn lại của mã đang chờ")
    resend_in: int = Field(description="số giây phải đợi trước khi xin mã mới")
    delivery: Literal["live", "dry_run"] = Field(description="dry_run = chưa nối Gmail, thư được ghi ra backend/var/outbox/")


class EmailRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class CodeRequest(BaseModel):
    code: str = Field(min_length=1, max_length=12)
