"""MCP server đặt lịch tư vấn tại cửa hàng.
    stdio (tiến trình con của backend, mặc định):  python -m chatbot.mcp_servers.booking.server
    HTTP  (chạy như một service riêng):            python -m chatbot.mcp_servers.booking.server --http --host 0.0.0.0 --port 8001

Năm tool hẹp theo đúng nghiệp vụ, không có tool lịch tổng quát. `customer_id` do backend lấy từ phiên đăng nhập và truyền vào,
không do LLM điền; kết quả trả ra không có email hay số điện thoại của khách.

Thư cho khách do dịch vụ `mail` của cửa hàng gửi (lịch hẹn ghi `notification_outbox` cùng transaction); server này chỉ còn đồng
bộ Google Calendar của shop sau khi ghi. Giờ nhận lịch, số chuyên viên, địa chỉ lấy từ cài đặt cửa hàng (chatbot.core.shop_settings).
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as NotifyTimeout
from functools import lru_cache

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from chatbot.booking.notify import google_busy, notify
from chatbot.booking.service import BookingError, BookingService
from chatbot.core.config import SERVICES, get_settings

log = logging.getLogger(__name__)

# Hạn cho bước đồng bộ Google Calendar trong một lần gọi tool, thấp hơn hạn 45 giây của phía gọi (chatbot/mcp/client.py): quá hạn
# này tool vẫn trả kết quả "lịch đã ghi" thay vì để phía gọi hết giờ và hiểu nhầm là chưa ghi.
NOTIFY_DEADLINE_SECONDS = 25


@lru_cache
def _svc() -> BookingService:
    cfg = get_settings().booking
    return BookingService(cfg, busy_fn=google_busy(cfg))


server = MCPServer("luxberry-booking", instructions=(
    "Đặt lịch tư vấn TẠI CỬA HÀNG. Luôn gọi find_consultation_slots trước khi đặt; chỉ đặt giờ nằm trong kết quả đó. "
    "Dịch vụ: " + "; ".join(f"{s.code} = {s.name} ({s.minutes} phút)" for s in SERVICES.values())))


def _json(data) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def _run(fn) -> str:
    """Lỗi nghiệp vụ được NÉM ra để MCP trả `isError: true` (đúng spec: lỗi của tool nằm trong kết quả, không phải lỗi
    JSON-RPC); nội dung là câu tiếng Việt nói rõ phải làm gì tiếp, kèm mã lỗi trong ngoặc vuông."""
    try:
        return _json(fn())
    except BookingError as exc:
        raise ToolError(f"[{exc.code}] {exc.message}") from None


@lru_cache
def _notify_pool() -> ThreadPoolExecutor:
    # Một luồng: các lần đồng bộ dùng chung một GoogleClient, mà kết nối HTTP của nó không dùng được từ hai luồng cùng lúc.
    return ThreadPoolExecutor(max_workers=1, thread_name_prefix="booking-notify")


def _stored_calendar(svc: BookingService, appointment_id: str) -> str:
    """Trạng thái lịch đang lưu, cho lần gọi không đồng bộ mới (gọi lặp, đổi sang đúng giờ cũ)."""
    try:
        return (svc.raw(appointment_id) or {}).get("calendar_status") or "pending"
    except Exception as exc:
        log.warning(f"[booking] không đọc được trạng thái lịch của {appointment_id} ({type(exc).__name__})")
        return "pending"


def _sync_calendar(kind: str, appointment_id: str, svc: BookingService) -> str:
    """Đồng bộ Google Calendar cho một lịch hẹn ĐÃ ghi. Bước này lỗi hoặc quá hạn thì lịch hẹn vẫn có hiệu lực:
    trả trạng thái thật (`failed` / `pending`); `chatbot notify-retry` đồng bộ bù."""
    job = _notify_pool().submit(notify, kind, appointment_id, svc)
    try:
        return job.result(timeout=NOTIFY_DEADLINE_SECONDS).get("calendar", "pending")
    except NotifyTimeout:
        log.warning(f"[booking] đồng bộ lịch {kind} của {appointment_id} quá {NOTIFY_DEADLINE_SECONDS} giây — để lại cho notify-retry")
        return "pending"
    except Exception as exc:
        log.exception(f"[booking] đồng bộ lịch {kind} của {appointment_id} lỗi ({type(exc).__name__})")
        try:
            svc.mark_calendar(appointment_id, status="failed", google_event_id=None, error=f"{type(exc).__name__}: {exc}"[:300])
        except Exception as mark_exc:                     # không ghi được trạng thái: dòng vẫn ở `pending`, notify-retry vẫn thấy
            log.warning(f"[booking] không ghi được trạng thái lịch của {appointment_id} ({type(mark_exc).__name__})")
        return "failed"


def _result(appt: dict, calendar: str) -> dict:
    """`notification.email`: queued (thư đã xếp hàng cho dịch vụ mail) | no_email_on_file (tài khoản không có email).
    `notification.calendar`: synced | failed | pending | skipped — việc nội bộ của shop."""
    appt = dict(appt)
    email = appt.pop("email_notification")
    return {"appointment": appt, "notification": {"email": email, "calendar": calendar}}


@server.tool(annotations=ToolAnnotations(readOnlyHint=True))
def find_consultation_slots(service_code: str, date: str, part_of_day: str = "") -> str:
    """Các khung giờ CÒN TRỐNG của một dịch vụ trong một ngày (tối đa 6 khung, trải đều trong ngày).

    Args:
        service_code: soi_da (30 phút) hoặc tu_van_routine (45 phút).
        date: ngày cần xem, dạng YYYY-MM-DD theo giờ Việt Nam.
        part_of_day: tuỳ chọn — sang | chieu | toi. Để trống = cả ngày.
    """
    return _run(lambda: _svc().find_slots(service_code, date, part_of_day))


@server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True))
def book_consultation(customer_id: str, service_code: str, start: str, note: str = "") -> str:
    """Đặt một lịch tư vấn tại cửa hàng cho khách đã đăng nhập; thư xác nhận gửi tới email tài khoản của khách (nếu có).
    Gọi lại với cùng khách + dịch vụ + giờ sẽ trả về lịch đã có (không tạo trùng, không gửi thư lần hai).

    Args:
        customer_id: mã khách từ phiên đăng nhập (do hệ thống truyền, không hỏi khách).
        service_code: soi_da hoặc tu_van_routine.
        start: giờ bắt đầu lấy NGUYÊN VĂN từ trường `start` của find_consultation_slots, ví dụ 2026-10-06T14:00+07:00.
        note: ghi chú của khách cho chuyên viên (tình trạng da, mối quan tâm), nếu có.
    """
    def go():
        svc = _svc()
        appt = svc.book(customer_id, service_code, start, note)
        calendar = (_sync_calendar("confirmed", appt["appointment_id"], svc) if appt["created"]
                    else _stored_calendar(svc, appt["appointment_id"]))
        return _result(appt, calendar)
    return _run(go)


@server.tool(annotations=ToolAnnotations(readOnlyHint=True))
def list_my_consultations(customer_id: str) -> str:
    """Các lịch tư vấn SẮP TỚI của chính khách (mã lịch hẹn, dịch vụ, thời gian).

    Args:
        customer_id: mã khách từ phiên đăng nhập.
    """
    return _run(lambda: {"appointments": _svc().list_for_customer(customer_id)})


@server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=True))
def reschedule_consultation(customer_id: str, appointment_id: str, new_start: str) -> str:
    """Đổi một lịch hẹn của chính khách sang giờ khác (trước giờ hẹn ít nhất số giờ cửa hàng quy định); thư cập nhật gửi tới
    email tài khoản của khách (nếu có).

    Args:
        customer_id: mã khách từ phiên đăng nhập.
        appointment_id: mã lịch hẹn dạng LH-20261010-001 (lịch cũ: LB-20261010-001), lấy từ list_my_consultations.
        new_start: giờ mới, lấy nguyên văn từ trường `start` của find_consultation_slots.
    """
    def go():
        svc = _svc()
        appt = svc.reschedule(customer_id, appointment_id, new_start)
        calendar = (_sync_calendar("rescheduled", appt["appointment_id"], svc) if appt["changed"]
                    else _stored_calendar(svc, appt["appointment_id"]))
        return _result(appt, calendar)
    return _run(go)


@server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False))
def cancel_consultation(customer_id: str, appointment_id: str, reason: str = "") -> str:
    """Huỷ một lịch hẹn của chính khách (trước giờ hẹn ít nhất số giờ cửa hàng quy định); thư báo huỷ gửi tới email tài khoản
    của khách (nếu có).

    Args:
        customer_id: mã khách từ phiên đăng nhập.
        appointment_id: mã lịch hẹn dạng LH-20261010-001 (lịch cũ: LB-20261010-001).
        reason: lý do huỷ khách nêu, nếu có.
    """
    def go():
        svc = _svc()
        appt = svc.cancel(customer_id, appointment_id, reason)
        return _result(appt, _sync_calendar("cancelled", appt["appointment_id"], svc))
    return _run(go)


def main() -> None:
    parser = argparse.ArgumentParser(description="MCP server đặt lịch tư vấn")
    parser.add_argument("--http", action="store_true", help="phục vụ qua Streamable HTTP ở /mcp thay cho stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()

    settings = get_settings()
    print(f"[booking] MCP server sẵn sàng — Google Calendar: {'BẬT' if settings.booking.live else 'TẮT (chưa có token Google hoặc dry_run)'}"
          f" — thư lịch hẹn: ghi notification_outbox, dịch vụ mail của cửa hàng gửi — cài đặt cửa hàng: {settings.shop_api_url}/shop",
          file=sys.stderr)
    if args.http:
        # stateless_http: mỗi request tự đủ, không giữ phiên — container khởi động lại thì backend gọi tiếp được ngay.
        server.run("streamable-http", host=args.host, port=args.port, stateless_http=True, json_response=True)
    else:
        server.run("stdio")


if __name__ == "__main__":
    main()
