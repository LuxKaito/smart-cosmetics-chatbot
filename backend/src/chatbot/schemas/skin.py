"""Hợp đồng HTTP của tính năng Phân tích da."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

MAX_IMAGE_CHARS = 8_000_000          # ~6 MB ảnh sau base64


class SkinPhotoIn(BaseModel):
    """Một ảnh da: có khuôn mặt (kèm điểm mốc, thẳng hoặc nghiêng) hoặc ảnh chụp cận da (không có điểm mốc)."""
    image: str = Field(description="Ảnh JPEG/PNG dạng data URL hoặc base64 (trình duyệt đã vẽ lại ra canvas: đúng chiều, không EXIF).",
                       max_length=MAX_IMAGE_CHARS)
    landmarks: list[list[float]] | None = Field(None, min_length=478, max_length=478,
                                                description="478 điểm MediaPipe Face Landmarker [x, y, z]; null = ảnh cận da.")


class SkinImageIn(BaseModel):
    photos: list[SkinPhotoIn] = Field(min_length=1, max_length=3, description="1–3 ảnh, mọi góc: thẳng, nghiêng trái / phải, cận da.")
    source: Literal["webcam", "upload", "scan"] = "upload"


class SkinAnswersIn(BaseModel):
    answers: dict[Literal["oil", "tight", "sensitive"], str] = Field(default_factory=dict)
    keep_photos: bool = Field(False, description="Khách đồng ý lưu ảnh để so sánh các lần sau. Mặc định không: ảnh bị xoá khi có kết quả.")


class SkinRoutineIn(BaseModel):
    max_price: int | None = Field(None, ge=10_000, le=5_000_000, description="Giá tối đa mỗi sản phẩm trong routine (VNĐ); null = không giới hạn.")


class SkinClaimIn(BaseModel):
    guest_token: str = Field(description="Token khách vãng lai mà trình duyệt đang giữ TRƯỚC khi đăng nhập.", max_length=2000)

