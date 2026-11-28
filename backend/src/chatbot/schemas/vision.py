from __future__ import annotations

from pydantic import BaseModel, Field

from chatbot.schemas.skin import MAX_IMAGE_CHARS


class PhotoIn(BaseModel):
    image: str = Field(max_length=MAX_IMAGE_CHARS, description="Ảnh JPEG/PNG dạng data URL hoặc base64 (trình duyệt đã vẽ lại ra canvas).")
