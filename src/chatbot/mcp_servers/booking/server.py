"""MCP server đặt lịch tư vấn tại cửa hàng.
    stdio (tiến trình con của backend, mặc định):  python -m chatbot.mcp_servers.booking.server
    HTTP  (chạy như một service riêng):            python -m chatbot.mcp_servers.booking.server --http --host 0.0.0.0 --port 8001

Năm tool hẹp theo đúng nghiệp vụ, không có tool lịch tổng quát. Lịch hẹn là nghiệp vụ của dịch vụ `booking` của cửa hàng: server
này chỉ gọi BFF (`chatbot.booking.shop_client`) rồi đổi kết quả sang dạng agent đọc (`chatbot.booking.views`). Thư xác nhận / đổi /
huỷ do cửa hàng gửi; Google Calendar (nếu bật) cũng do cửa hàng đồng bộ.

`customer_token` là token khách mà BFF gửi cho chatbot ở lượt chat đó; backend lấy từ request rồi truyền vào, KHÔNG do LLM điền.
Token không được ghi log và không có trong kết quả. Kết quả không có tên, email hay số điện thoại của khách.
"""
from __future__ import annotations

import argparse
import json
import sys

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from chatbot.booking import views
from chatbot.booking.shop_client import BookingClient, ShopApiError, ShopUnavailable, booking_client
from chatbot.core import shop_settings
from chatbot.core.config import get_settings

server = MCPServer("luxberry-booking", instructions=(
    "Đặt lịch tư vấn TẠI CỬA HÀNG. Luôn gọi find_consultation_slots trước khi đặt; chỉ đặt giờ nằm trong kết quả đó. "
    "Mã dịch vụ, tên và thời lượng lấy từ cài đặt cửa hàng (find_consultation_slots trả tên và số phút của dịch vụ)."))


def _client() -> BookingClient:
    return booking_client()


def _json(data) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def _fail(code: str, message: str):
    """Lỗi nghiệp vụ được NÉM ra để MCP trả `isError: true` (đúng spec: lỗi của tool nằm trong kết quả, không phải lỗi
    JSON-RPC); nội dung là câu tiếng Việt nói rõ phải làm gì tiếp, kèm mã lỗi trong ngoặc vuông."""
    raise ToolError(f"[{code}] {message}")


def _run(fn, *, write: bool = False, code: str = "") -> str:
    """Chạy một thao tác, đổi mọi lỗi sang câu cho agent. Thao tác ghi mà không rõ cửa hàng đã nhận hay chưa -> [WRITE_UNKNOWN]."""
    try:
        return _json(fn())
    except views.BookingProblem as exc:
        _fail(exc.code, exc.message)
    except ShopApiError as exc:
        if write and exc.status >= 500 and exc.code != "SETTINGS_UNAVAILABLE":
            _fail(views.WRITE_UNKNOWN, "Cửa hàng báo lỗi hệ thống giữa chừng nên không rõ thao tác đã được ghi hay chưa.")
        problem = views.problem_of(exc, shop_settings.current(), code=code)
        _fail(problem.code, problem.message)
    except ShopUnavailable as exc:
        if write and exc.maybe_written:
            _fail(views.WRITE_UNKNOWN, "Mất kết nối với cửa hàng giữa chừng nên không rõ thao tác đã được ghi hay chưa.")
        _fail("SHOP_UNAVAILABLE", views.SHOP_UNAVAILABLE)


def _require(token: str) -> str:
    token = (token or "").strip()
    if not token:
        raise views.BookingProblem("LOGIN_REQUIRED", views.SESSION_EXPIRED)
    return token


def _code(appointment_id: str) -> str:
    code = (appointment_id or "").strip().upper()
    if not views.APPOINTMENT_ID_RE.match(code):
        raise views.BookingProblem("NOT_FOUND", "Mã lịch hẹn không đúng dạng LH-YYYYMMDD-NNN. Gọi list_my_consultations để xem mã lịch đúng.")
    return code


@server.tool(annotations=ToolAnnotations(readOnlyHint=True))
def find_consultation_slots(service_code: str, date: str, part_of_day: str = "", customer_token: str = "") -> str:
    """Các khung giờ CÒN TRỐNG của một dịch vụ trong một ngày (tối đa 6 khung, trải đều trong ngày).

    Args:
        service_code: mã dịch vụ tư vấn trong cài đặt cửa hàng, ví dụ soi_da.
        date: ngày cần xem, dạng YYYY-MM-DD theo giờ Việt Nam.
        part_of_day: tuỳ chọn — sang | chieu | toi. Để trống = cả ngày.
        customer_token: token khách đang đăng nhập (hệ thống truyền); để trống = xem giờ công khai.
    """
    def go():
        day = views.parse_day(date)
        views.check_day(day, shop_settings.current())
        data = _client().slots((service_code or "").strip(), day.isoformat(), token=(customer_token or "").strip() or None)
        return views.find_slots_view(data, day, part_of_day)
    return _run(go)


@server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True))
def book_consultation(customer_token: str, service_code: str, start: str, note: str = "") -> str:
    """Đặt một lịch tư vấn tại cửa hàng cho khách đã đăng nhập; thư xác nhận do cửa hàng gửi tới email tài khoản (nếu có).
    Gọi lại với cùng khách + dịch vụ + giờ sẽ trả về lịch đã có (cửa hàng không tạo trùng, không gửi thư lần hai).

    Args:
        customer_token: token khách đang đăng nhập (do hệ thống truyền, không hỏi khách).
        service_code: mã dịch vụ, ví dụ soi_da.
        start: giờ bắt đầu lấy NGUYÊN VĂN từ trường `start` của find_consultation_slots, ví dụ 2026-10-06T14:00+07:00.
        note: ghi chú của khách cho chuyên viên (tình trạng da, mối quan tâm), nếu có.
    """
    def go():
        token, starts_at = _require(customer_token), views.normalize_start(start)
        dto = _client().create(token, (service_code or "").strip(), starts_at, (note or "").strip()[:views.NOTE_MAX])
        return views.result(dto, shop_settings.current())
    return _run(go, write=True)


@server.tool(annotations=ToolAnnotations(readOnlyHint=True))
def list_my_consultations(customer_token: str) -> str:
    """Các lịch tư vấn SẮP TỚI của chính khách (mã lịch hẹn, dịch vụ, thời gian).

    Args:
        customer_token: token khách đang đăng nhập (do hệ thống truyền).
    """
    return _run(lambda: {"appointments": views.upcoming(_client().my(_require(customer_token)), shop_settings.current())})


@server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=True))
def reschedule_consultation(customer_token: str, appointment_id: str, new_start: str) -> str:
    """Đổi một lịch hẹn của chính khách sang giờ khác (trước giờ hẹn ít nhất số giờ cửa hàng quy định); thư cập nhật do cửa
    hàng gửi tới email tài khoản của khách (nếu có).

    Args:
        customer_token: token khách đang đăng nhập (do hệ thống truyền).
        appointment_id: mã lịch hẹn dạng LH-20261010-001 (lịch cũ: LB-20261010-001), lấy từ list_my_consultations.
        new_start: giờ mới, lấy nguyên văn từ trường `start` của find_consultation_slots.
    """
    code = (appointment_id or "").strip().upper()

    def go():
        token, appt, starts_at = _require(customer_token), _code(appointment_id), views.normalize_start(new_start)
        client = _client()
        before = client.get(token, appt)                  # giờ cũ cho câu trả lời ("đã đổi từ … sang …")
        dto = client.reschedule(token, appt, starts_at)
        settings = shop_settings.current()
        previous = views.appointment_view(before, settings)
        changed = views.local(before["startsAt"]) != views.local(dto["startsAt"])
        return views.result(dto, settings, changed=changed, previous_when=previous["when"])
    return _run(go, write=True, code=code)


@server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False))
def cancel_consultation(customer_token: str, appointment_id: str, reason: str = "") -> str:
    """Huỷ một lịch hẹn của chính khách (trước giờ hẹn ít nhất số giờ cửa hàng quy định); thư báo huỷ do cửa hàng gửi tới
    email tài khoản của khách (nếu có). Cửa hàng bắt buộc có lý do: khách không nêu thì dùng "Khách huỷ qua trợ lý AI".

    Args:
        customer_token: token khách đang đăng nhập (do hệ thống truyền).
        appointment_id: mã lịch hẹn dạng LH-20261010-001 (lịch cũ: LB-20261010-001).
        reason: lý do huỷ khách nêu, nếu có.
    """
    code = (appointment_id or "").strip().upper()

    def go():
        token, appt = _require(customer_token), _code(appointment_id)
        dto = _client().cancel(token, appt, views.cancel_reason(reason))
        return views.result(dto, shop_settings.current())
    return _run(go, write=True, code=code)


def main() -> None:
    parser = argparse.ArgumentParser(description="MCP server đặt lịch tư vấn")
    parser.add_argument("--http", action="store_true", help="phục vụ qua Streamable HTTP ở /mcp thay cho stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()

    print(f"[booking] MCP server sẵn sàng — lịch hẹn do cửa hàng giữ: {get_settings().shop_api_url}/internal/booking", file=sys.stderr)
    if args.http:
        # stateless_http: mỗi request tự đủ, không giữ phiên — container khởi động lại thì backend gọi tiếp được ngay.
        server.run("streamable-http", host=args.host, port=args.port, stateless_http=True, json_response=True)
    else:
        server.run("stdio")


if __name__ == "__main__":
    main()
