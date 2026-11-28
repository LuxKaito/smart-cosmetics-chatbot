"""Ghép các router dưới /api/v1. Nhóm `auth (dev)` chỉ có khi APP_ENV=dev; nhóm `internal` (token dịch vụ) và
`staff` (token nhân viên) có ở mọi APP_ENV."""
from fastapi import APIRouter

from chatbot.api.routes import account, appointments, auth, chat, health, internal, memory, skin, staff, vision

API_PREFIX = "/api/v1"


def build_api_router(*, dev: bool) -> APIRouter:
    api = APIRouter(prefix=API_PREFIX)
    api.include_router(health.router)
    api.include_router(auth.router)
    if dev:
        api.include_router(auth.dev_router)
    api.include_router(chat.router)
    api.include_router(appointments.router)
    api.include_router(skin.router)
    api.include_router(vision.router)
    api.include_router(memory.router)
    api.include_router(account.router)
    api.include_router(internal.router)
    api.include_router(staff.router)
    return api
