"""Ghép các router dưới /api/v1. Nhóm `internal` (token dịch vụ) và `staff` (token nhân viên) có ở mọi APP_ENV.
Chatbot không có đường đăng nhập riêng: token do BFF của cửa hàng ký (cùng JWT_SECRET)."""
from fastapi import APIRouter

from chatbot.api.routes import appointments, auth, chat, health, internal, memory, skin, staff, vision

API_PREFIX = "/api/v1"


def build_api_router() -> APIRouter:
    api = APIRouter(prefix=API_PREFIX)
    api.include_router(health.router)
    api.include_router(auth.router)
    api.include_router(chat.router)
    api.include_router(appointments.router)
    api.include_router(skin.router)
    api.include_router(vision.router)
    api.include_router(memory.router)
    api.include_router(internal.router)
    api.include_router(staff.router)
    return api
