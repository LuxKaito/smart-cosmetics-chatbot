"""Mọi lỗi trả về dạng JSON `{code, message}` (AppError có thể thêm trường riêng, ví dụ `photo`): lỗi nghiệp vụ, lỗi xác thực,
HTTPException, dữ liệu vào sai."""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from chatbot.booking.service import BookingError
from chatbot.core.errors import AppError, http_status

log = logging.getLogger(__name__)

HTTP_CODES = {400: "BAD_REQUEST", 401: "UNAUTHORIZED", 403: "FORBIDDEN", 404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED",
              409: "CONFLICT", 422: "VALIDATION_ERROR", 503: "UNAVAILABLE"}


def _body(code: str, message: str, details: dict | None = None) -> dict:
    return {"code": code, "message": message, **(details or {})}


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error(request: Request, exc: AppError):
        headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
        return JSONResponse(_body(exc.code, exc.message, exc.details), status_code=exc.status_code, headers=headers)

    @app.exception_handler(BookingError)
    async def booking_error(request: Request, exc: BookingError):
        return JSONResponse(_body(exc.code, exc.message), status_code=http_status(exc.code))

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        code = HTTP_CODES.get(exc.status_code, f"HTTP_{exc.status_code}")
        return JSONResponse(_body(code, str(exc.detail)), status_code=exc.status_code, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", ()) if p != "body")
        return JSONResponse(_body("VALIDATION_ERROR", f"{where}: {first.get('msg', 'dữ liệu không hợp lệ')}".strip(": ")), status_code=422)

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception):
        log.exception(f"lỗi không lường trước ở {request.method} {request.url.path}")
        return JSONResponse(_body("INTERNAL_ERROR", "Hệ thống gặp sự cố. Vui lòng thử lại sau."), status_code=500)
