"""MCP server đặt lịch tư vấn tại cửa hàng.
    stdio (tiến trình con của backend, mặc định):  python -m chatbot.mcp_servers.booking.server
    HTTP  (chạy như một service riêng):            python -m chatbot.mcp_servers.booking.server --http --host 0.0.0.0 --port 8001

Năm tool hẹp theo đúng nghiệp vụ, không có tool lịch tổng quát. `customer_id` do backend lấy từ phiên đăng nhập và truyền vào,
không do LLM điền; kết quả trả ra chỉ có email đã che (n***@gmail.com).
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

# Hạn cho bước thông báo trong một lần gọi tool, thấp hơn hạn 45 giây của phía gọi (chatbot/mcp/client.py): quá hạn này tool
# vẫn trả kết quả "lịch đã ghi" thay vì để phía gọi hết giờ và hiểu nhầm là chưa ghi.
NOTIFY_DEADLINE_SECONDS = 25
# Lời nhắn kèm trạng thái thư chưa gửi được, theo loại thao tác: nói đúng việc ĐÃ xảy ra với lịch hẹn và thư nào còn nợ.
DONE = {"confirmed": ("ĐÃ được ghi vào hệ thống", "Thư xác nhận"), "rescheduled": ("ĐÃ được đổi sang giờ mới", "Thư cập nhật"),
        "cancelled": ("ĐÃ được huỷ", "Thư báo huỷ")}


def _note(kind: str) -> str:
    done, mail = DONE[kind]
    return (f"Lịch hẹn {done}. {mail} chưa gửi được lúc này và sẽ được gửi sau; báo khách là thao tác đã thành công và thư sẽ "
            "tới sau, không nói là thất bại.")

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
    # Một luồng: các lần thông báo dùng chung một GoogleClient, mà kết nối HTTP của nó không dùng được từ hai luồng cùng lúc.
    return ThreadPoolExecutor(max_workers=1, thread_name_prefix="booking-notify")


def _email_status(svc: BookingService, appointment_id: str) -> str:
    try:
        return (svc.raw(appointment_id) or {}).get("email_status") or "pending"
    except Exception as exc:
        log.warning(f"[booking] không đọc được trạng thái thư của {appointment_id} ({type(exc).__name__})")
        return "pending"


def _stored_notification(svc: BookingService, appointment_id: str) -> dict:
    """Trạng thái thư đang lưu của một lịch hẹn, cho lần gọi không gửi thư mới (gọi lặp, đổi sang đúng giờ cũ)."""
    status = _email_status(svc, appointment_id)
    if status == "skipped":
        return {"email": "no_email_on_file"}
    return {"email": status} if status in ("sent", "dry_run") else {"email": status, "note": _note("confirmed")}


def _notify(kind: str, appointment_id: str, svc: BookingService, previous_when: str = "") -> dict:
    """Thông báo cho một lịch hẹn ĐÃ ghi. Bước này lỗi hoặc quá hạn thì lịch hẹn vẫn có hiệu lực: trả trạng thái thật
    (`failed` / `pending`) để agent báo khách là thư sẽ tới sau; `chatbot notify-retry` gửi bù."""
    job = _notify_pool().submit(notify, kind, appointment_id, svc, previous_when)
    try:
        return job.result(timeout=NOTIFY_DEADLINE_SECONDS)
    except NotifyTimeout:
        log.warning(f"[booking] thông báo {kind} của {appointment_id} quá {NOTIFY_DEADLINE_SECONDS} giây — để lại cho notify-retry")
        return {"email": "pending", "calendar": "pending", "note": _note(kind)}
    except Exception as exc:
        log.exception(f"[booking] thông báo {kind} của {appointment_id} lỗi ({type(exc).__name__})")
        try:
            svc.mark_notified(appointment_id, email_status="failed", google_event_id=None, error=f"{type(exc).__name__}: {exc}"[:300])
        except Exception as mark_exc:                     # không ghi được trạng thái: dòng vẫn ở `pending`, notify-retry vẫn thấy
            log.warning(f"[booking] không ghi được trạng thái thư của {appointment_id} ({type(mark_exc).__name__})")
        return {"email": "failed", "calendar": "failed", "note": _note(kind)}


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
    """Đặt một lịch tư vấn tại cửa hàng cho khách đã đăng nhập, rồi gửi thư xác nhận tới email khách đã xác minh (nếu có).
    Gọi lại với cùng khách + dịch vụ + giờ sẽ trả về lịch đã có (không tạo trùng).

    Args:
        customer_id: mã khách từ phiên đăng nhập (do hệ thống truyền, không hỏi khách).
        service_code: soi_da hoặc tu_van_routine.
        start: giờ bắt đầu lấy NGUYÊN VĂN từ trường `start` của find_consultation_slots, ví dụ 2026-10-06T14:00+07:00.
        note: ghi chú của khách cho chuyên viên (tình trạng da, mối quan tâm), nếu có.
    """
    def go():
        svc = _svc()
        appt = svc.book(customer_id, service_code, start, note)
        return {"appointment": appt,
                "notification": (_notify("confirmed", appt["appointment_id"], svc) if appt["created"]
                                 else _stored_notification(svc, appt["appointment_id"]))}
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
    """Đổi một lịch hẹn của chính khách sang giờ khác (trước giờ hẹn ít nhất 2 giờ) và gửi thư cập nhật.

    Args:
        customer_id: mã khách từ phiên đăng nhập.
        appointment_id: mã lịch hẹn dạng LH-20261010-001 (lịch cũ: LB-20261010-001), lấy từ list_my_consultations.
        new_start: giờ mới, lấy nguyên văn từ trường `start` của find_consultation_slots.
    """
    def go():
        svc = _svc()
        appt = svc.reschedule(customer_id, appointment_id, new_start)
        return {"appointment": appt,
                "notification": (_notify("rescheduled", appt["appointment_id"], svc, appt.get("previous_when", ""))
                                 if appt["changed"] else _stored_notification(svc, appt["appointment_id"]))}
    return _run(go)


@server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False))
def cancel_consultation(customer_id: str, appointment_id: str, reason: str = "") -> str:
    """Huỷ một lịch hẹn của chính khách (trước giờ hẹn ít nhất 2 giờ) và gửi thư báo huỷ.

    Args:
        customer_id: mã khách từ phiên đăng nhập.
        appointment_id: mã lịch hẹn dạng LH-20261010-001 (lịch cũ: LB-20261010-001).
        reason: lý do huỷ khách nêu, nếu có.
    """
    def go():
        svc = _svc()
        appt = svc.cancel(customer_id, appointment_id, reason)
        return {"appointment": appt, "notification": _notify("cancelled", appt["appointment_id"], svc)}
    return _run(go)


def main() -> None:
    parser = argparse.ArgumentParser(description="MCP server đặt lịch tư vấn")
    parser.add_argument("--http", action="store_true", help="phục vụ qua Streamable HTTP ở /mcp thay cho stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()

    cfg = get_settings().booking
    if not cfg.address_ready:
        print("[booking] ⚠ chưa điền SHOP_ADDRESS trong .env — giữ chế độ DRY-RUN cho tới khi có địa chỉ cửa hàng", file=sys.stderr)
    print(f"[booking] MCP server sẵn sàng — thông báo: {'LIVE (Google)' if cfg.live else f'DRY-RUN -> {cfg.outbox_dir}'}"
          " — thư chỉ gửi tới email khách đã xác minh", file=sys.stderr)
    if args.http:
        # stateless_http: mỗi request tự đủ, không giữ phiên — container khởi động lại thì backend gọi tiếp được ngay.
        server.run("streamable-http", host=args.host, port=args.port, stateless_http=True, json_response=True)
    else:
        server.run("stdio")


if __name__ == "__main__":
    main()
