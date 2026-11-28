"""Ảnh khách gửi lên API (data URL hoặc base64) -> bytes / ảnh PIL; lỗi thì 422 kèm lời nhắc tiếng Việt."""
from __future__ import annotations

import base64
import binascii

from PIL import Image

from chatbot.core.errors import AppError
from chatbot.skin.analysis import ImageError, decode_image


def image_bytes(data: str) -> bytes:
    if data.startswith("data:"):
        data = data.split(",", 1)[-1]
    try:
        return base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError):
        raise AppError("BAD_IMAGE", ImageError.message, 422) from None


def load_image(data: str) -> Image.Image:
    try:
        return decode_image(image_bytes(data))
    except ImageError:
        raise AppError("BAD_IMAGE", ImageError.message, 422) from None
