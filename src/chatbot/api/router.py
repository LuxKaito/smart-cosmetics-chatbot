"""Ghép các router dưới /api/v1. Nhóm `internal` (token dịch vụ) có ở mọi APP_ENV.
Chatbot không có đường đăng nhập riêng: token do BFF của cửa hàng ký (cùng JWT_SECRET). Lịch hẹn tư vấn (của khách và của nhân
viên) là nghiệp vụ của dịch vụ `booking` của cửa hàng nên chatbot không còn route `/appointments`, `/staff`."""
from fastapi import APIRouter

from chatbot.api.routes import auth, chat, health, internal, memory, skin, vision

API_PREFIX = "/api/v1"


def build_api_router() -> APIRouter:
    api = APIRouter(prefix=API_PREFIX)
    api.include_router(health.router)
    api.include_router(auth.router)
    api.include_router(chat.router)
    api.include_router(skin.router)
    api.include_router(vision.router)
    api.include_router(memory.router)
    api.include_router(internal.router)
    return api
