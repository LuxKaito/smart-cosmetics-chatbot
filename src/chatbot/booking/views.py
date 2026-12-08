"""Đổi dữ liệu lịch hẹn của cửa hàng (BFF `/internal/booking/*`) sang đúng dạng mà agent đã quen đọc, và lỗi của BFF sang câu
tiếng Việt có hướng xử lý (mã lỗi trong ngoặc vuông giữ như thời chatbot tự giữ lịch hẹn: PAST, TOO_SOON, SLOT_TAKEN…).

Không gọi mạng ở đây (trừ `shop_settings.current()` đã có bộ đệm): MCP server gọi `shop_client` rồi đưa kết quả qua các hàm này.
Dữ liệu liên hệ của khách (tên, email, số điện thoại) trong phản hồi của BFF KHÔNG đi ra khỏi module này: agent chỉ biết thư có
được gửi hay không (`notification.email`).
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from chatbot.booking.shop_client import ShopApiError
from chatbot.core import shop_settings
from chatbot.core.config import get_settings
from chatbot.core.shop_settings import ShopSettings

WEEKDAYS = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]
PARTS_OF_DAY = {"sang": (0, 12), "chieu": (12, 17), "toi": (17, 24)}   # [giờ bắt đầu, giờ kết thúc)
SLOT_LIMIT = 6
# Mã lịch hẹn: LH-YYYYMMDD-NNN; lịch cũ chép từ chatbot giữ mã LB-YYYYMMDD-NNN. [0-9] thay vì \d: không nhận chữ số Unicode.
APPOINTMENT_ID_RE = re.compile(r"^(?:LH|LB)-[0-9]{8}-[0-9]{3,}$")
STATUS_LABELS = {"confirmed": "đã xác nhận", "cancelled": "đã huỷ", "completed": "đã hoàn thành", "no_show": "khách không đến"}
DEFAULT_CANCEL_REASON = "Khách huỷ qua trợ lý AI"
CANCEL_REASON_MIN, CANCEL_REASON_MAX = 3, 300
NOTE_MAX = 500

SETTINGS_UNAVAILABLE = ("Hệ thống chưa đọc được giờ nhận lịch của cửa hàng nên chưa đặt, đổi hay huỷ lịch được lúc này. "
                        "Báo khách thử lại sau ít phút; không tự nêu khung giờ nào.")
SESSION_EXPIRED = ("Phiên đăng nhập của khách đã hết hạn hoặc không còn hợp lệ nên CHƯA thực hiện được (không có gì thay đổi). "
                   "Mời khách tải lại trang / đăng nhập lại rồi thử lại.")
SHOP_UNAVAILABLE = ("Hệ thống đặt lịch của cửa hàng tạm thời không trả lời nên chưa thực hiện được. "
                    "Xin lỗi khách và mời thử lại sau ít phút.")
WRITE_UNKNOWN = "WRITE_UNKNOWN"          # mã cho phía agent: thao tác ghi có thể đã tới cửa hàng (chatbot.agent.tools._shared)


class BookingProblem(Exception):
    """Lỗi nghiệp vụ cho agent: `code` cho máy, `message` (tiếng Việt, có hướng xử lý) để agent chuyển lại cho khách."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# ---------- thời gian ----------
def tz():
    return get_settings().booking.tz


def now() -> datetime:
    return datetime.now(tz())


def local(value: str) -> datetime:
    """Chuỗi ISO 8601 của BFF -> giờ Việt Nam."""
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return (dt.replace(tzinfo=tz()) if dt.tzinfo is None else dt).astimezone(tz())


def format_when(start: datetime, end: datetime) -> str:
    """'Thứ Ba, 06/10/2026 · 14:00–14:30' — chuỗi DUY NHẤT dùng cho câu trả lời và thẻ xác nhận."""
    return f"{WEEKDAYS[start.weekday()]}, {start:%d/%m/%Y} · {start:%H:%M}–{end:%H:%M}"


def date_label(start: datetime) -> str:
    return f"{start:%d/%m/%Y}"


def time_label(start: datetime, end: datetime) -> str:
    return f"{start:%H:%M} – {end:%H:%M}"


def parse_day(value: str) -> date:
    try:
        return date.fromisoformat((value or "").strip()[:10])
    except ValueError:
        raise BookingProblem("BAD_DATE", "Ngày phải ở dạng YYYY-MM-DD, ví dụ 2026-10-06.") from None


def normalize_start(value: str) -> str:
    """Giờ bắt đầu agent chép từ `find_consultation_slots` (`2026-10-06T14:00+07:00`, đôi khi thiếu múi giờ) -> ISO 8601 có giây
    và múi giờ, đúng dạng BFF đòi (`2026-10-06T14:00:00+07:00`). Thiếu múi giờ thì hiểu là giờ Việt Nam."""
    try:
        dt = datetime.fromisoformat((value or "").strip())
    except ValueError:
        raise BookingProblem("BAD_TIME", "Thời điểm phải ở dạng YYYY-MM-DDTHH:MM (giờ Việt Nam), ví dụ 2026-10-06T14:00.") from None
    dt = dt.replace(tzinfo=tz()) if dt.tzinfo is None else dt.astimezone(tz())
    return dt.replace(second=0, microsecond=0).isoformat(timespec="seconds")


def cancel_reason(reason: str) -> str:
    """Lý do huỷ gửi cửa hàng (bắt buộc 3–300 ký tự): khách không nêu (hoặc quá ngắn) thì dùng câu mặc định."""
    text = " ".join((reason or "").split())
    return text[:CANCEL_REASON_MAX] if len(text) >= CANCEL_REASON_MIN else DEFAULT_CANCEL_REASON


# ---------- dạng trả cho agent ----------
def find_slots_view(data: dict, day: date, part_of_day: str = "", limit: int = SLOT_LIMIT) -> dict:
    """Phản hồi `slots` của BFF (mọi khung kèm `available`) -> các khung CÒN TRỐNG theo buổi, tối đa `limit` khung trải đều."""
    service = data.get("service") or {}
    lo, hi = PARTS_OF_DAY.get((part_of_day or "").strip().lower(), (0, 24))
    free = []
    for slot in data.get("slots") or []:
        if not slot.get("available"):
            continue
        start, end = local(slot["startsAt"]), local(slot["endsAt"])
        if lo <= start.hour < hi:
            free.append({"start": start.isoformat(timespec="minutes"), "label": f"{start:%H:%M}–{end:%H:%M}"})
    total = len(free)
    if total > limit:                      # trải đều trong ngày thay vì chỉ lấy các giờ sớm nhất
        step = (total - 1) / (limit - 1)
        free = [free[round(i * step)] for i in range(limit)]
    return {"service": service.get("name") or service.get("code") or "", "minutes": service.get("minutes"),
            "date": day.isoformat(), "weekday": WEEKDAYS[day.weekday()], "date_label": f"{WEEKDAYS[day.weekday()]}, {day:%d/%m/%Y}",
            "slots": free, "total_free": total,
            "hint": "" if free else "Ngày này đã hết giờ trống theo yêu cầu. Thử buổi khác hoặc ngày khác."}


def check_day(day: date, settings: ShopSettings | None) -> None:
    """Ngày đã qua / quá xa: báo rõ thay vì trả danh sách rỗng (BFF trả `slots: []` cho ngày ngoài phạm vi)."""
    today = now()
    if day < today.date():
        raise BookingProblem("PAST", f"Ngày {day:%d/%m/%Y} đã qua. Hôm nay là {WEEKDAYS[today.weekday()]}, {today:%d/%m/%Y}.")
    if settings is not None:
        last = (today + timedelta(days=settings.booking.max_days_ahead)).date()
        if day > last:
            raise BookingProblem("TOO_FAR", f"Chỉ nhận đặt lịch trong {settings.booking.max_days_ahead} ngày tới (đến hết {last:%d/%m/%Y}).")


def appointment_view(dto: dict, settings: ShopSettings | None) -> dict:
    """`AppointmentDto` của BFF -> bản ghi lịch hẹn cho agent (không có dữ liệu liên hệ). `settings` chưa đọc được thì
    địa điểm để trống."""
    start, end = local(dto["startsAt"]), local(dto["endsAt"])
    return {
        "appointment_id": dto.get("code"), "status": dto.get("status"),
        "service_code": dto.get("serviceCode"), "service": dto.get("serviceName") or dto.get("serviceCode"),
        "start": start.isoformat(timespec="minutes"), "end": end.isoformat(timespec="minutes"),
        "when": format_when(start, end), "date_label": date_label(start), "time_label": time_label(start, end),
        "minutes": int(dto.get("durationMinutes") or (end - start).total_seconds() // 60),
        "location": settings.shop.location if settings else "", "note": dto.get("note") or "",
        "can_reschedule": bool(dto.get("canReschedule")), "can_cancel": bool(dto.get("canCancel")),
    }


def email_notice(dto: dict) -> str:
    """queued = thư sẽ được cửa hàng gửi tới email tài khoản; no_email_on_file = tài khoản chưa có email (không có thư)."""
    return "queued" if (dto.get("customerEmail") or "").strip() else "no_email_on_file"


def result(dto: dict, settings: ShopSettings | None, **extra) -> dict:
    """Kết quả của tool ghi: `{"appointment": {...}, "notification": {"email": ...}}`."""
    return {"appointment": {**appointment_view(dto, settings), **extra}, "notification": {"email": email_notice(dto)}}


def booked(dto: dict, settings: ShopSettings | None) -> dict:
    """Kết quả của book_consultation. Khách gửi lại đúng dịch vụ + giờ của một lịch đang có: BFF trả lại lịch cũ với
    `alreadyBooked: true`, không tạo lịch mới, không gửi thư -> `already_booked: true` và `notification.email` = not_sent."""
    if dto.get("alreadyBooked") is not True:
        return result(dto, settings)
    return {"appointment": {**appointment_view(dto, settings), "already_booked": True}, "notification": {"email": "not_sent"}}


def upcoming(items: list[dict], settings: ShopSettings | None, limit: int = 20) -> list[dict]:
    """Các lịch SẮP TỚI còn hiệu lực của khách (đã xác nhận, chưa kết thúc), theo thứ tự thời gian."""
    moment = now()
    rows = [dto for dto in items if dto.get("status") == "confirmed" and local(dto["endsAt"]) > moment]
    rows.sort(key=lambda dto: local(dto["startsAt"]))
    return [appointment_view(dto, settings) for dto in rows[:limit]]


# ---------- lỗi của BFF -> câu cho agent ----------
def _hours(minutes) -> int:
    try:
        return max(0, int(minutes)) // 60
    except (TypeError, ValueError):
        return 0


def problem_of(error: ShopApiError, settings: ShopSettings | None, *, code: str = "") -> BookingProblem:
    """Lỗi có mã của BFF -> BookingProblem. Xét `details.reason` (lý do cụ thể của booking) trước, rồi tới `data.code`."""
    d, rules = error.details, settings.booking if settings else None
    hotline = settings.shop.hotline if settings else ""
    reason = error.reason
    if reason == "PAST":
        today = now()
        return BookingProblem("PAST", f"Thời điểm này đã qua. Hôm nay là {today:%d/%m/%Y}; hãy chọn giờ khác.")
    if reason == "TOO_SOON":
        lead = d.get("leadMinutes", rules.lead_minutes if rules else None)
        return BookingProblem("TOO_SOON", f"Cần đặt trước ít nhất {_hours(lead)} giờ. Hãy chọn khung giờ muộn hơn."
                              if lead is not None else "Giờ này quá sát. Hãy chọn khung giờ muộn hơn.")
    if reason == "TOO_LATE":
        lead = d.get("leadMinutes", rules.lead_minutes if rules else None)
        when = f"ít nhất {_hours(lead)} giờ" if lead is not None else "đủ sớm theo quy định của cửa hàng"
        return BookingProblem("TOO_LATE", f"Chỉ đổi/huỷ được trước giờ hẹn {when}. "
                              f"Vui lòng liên hệ cửa hàng{' qua ' + hotline if hotline else ''}.")
    if reason == "TOO_FAR":
        days = d.get("maxDaysAhead", rules.max_days_ahead if rules else None)
        return BookingProblem("TOO_FAR", f"Chỉ nhận đặt lịch trong {days} ngày tới." if days is not None
                              else "Ngày này nằm ngoài khoảng cửa hàng nhận đặt lịch. Hãy chọn ngày gần hơn.")
    if reason == "OUTSIDE_HOURS":
        hours = (f"Cửa hàng nhận lịch {rules.open_at:%H:%M}–{rules.close_at:%H:%M}, mỗi khung cách nhau {rules.slot_minutes} phút "
                 "và phải kết thúc trước giờ đóng cửa. ") if rules else "Giờ này không nằm trong khung nhận lịch. "
        return BookingProblem("OUTSIDE_HOURS", hours + "Hãy gọi find_consultation_slots để lấy giờ hợp lệ.")
    if reason == "SLOT_TAKEN":
        return BookingProblem("SLOT_TAKEN", "Khung giờ này vừa có người đặt mất. Hãy gọi find_consultation_slots để lấy các giờ còn trống.")
    if reason == "OVERLAP_SELF":
        return BookingProblem("OVERLAP_SELF", "Bạn đã có một lịch hẹn khác trùng khung giờ này. "
                              "Xem lịch hiện có bằng list_my_consultations rồi chọn giờ khác.")
    if reason == "TOO_MANY":
        most = d.get("maxActivePerCustomer", rules.max_active_per_customer if rules else None)
        return BookingProblem("TOO_MANY", (f"Mỗi khách giữ tối đa {most} lịch hẹn sắp tới. " if most is not None else
                                           "Bạn đã có đủ số lịch hẹn sắp tới cửa hàng cho phép. ")
                              + "Hãy đổi hoặc huỷ một lịch hiện có trước (list_my_consultations).")
    if reason in ("NOT_ACTIVE", "TOO_EARLY"):
        status = STATUS_LABELS.get(str(d.get("status") or ""), "không còn hiệu lực")
        return BookingProblem("NOT_ACTIVE", f"Lịch {code or 'này'} đã ở trạng thái '{status}', không đổi/huỷ được nữa.")

    if error.code == "SETTINGS_UNAVAILABLE":
        return BookingProblem("SETTINGS_UNAVAILABLE", SETTINGS_UNAVAILABLE)
    if error.code == "SERVICE_NOT_FOUND":
        line = shop_settings.services_line()
        return BookingProblem("UNKNOWN_SERVICE", "Dịch vụ không hợp lệ hoặc đang tạm ngừng."
                              + (f" Chọn một trong: {line}" if line else " Hỏi lại khách muốn dịch vụ nào."))
    if error.code == "APPOINTMENT_NOT_FOUND":
        return BookingProblem("NOT_FOUND", "Không tìm thấy lịch hẹn này trong tài khoản của bạn. Gọi list_my_consultations để xem mã lịch đúng.")
    if error.code == "SLOT_UNAVAILABLE":
        return BookingProblem("SLOT_TAKEN", "Khung giờ này không còn nhận lịch. Hãy gọi find_consultation_slots để lấy các giờ còn trống.")
    if error.code == "BOOKING_TOO_LATE":
        return BookingProblem("TOO_SOON", "Giờ này quá sát hoặc đã qua. Hãy chọn khung giờ muộn hơn.")
    if error.code == "BOOKING_LIMIT_REACHED":
        return BookingProblem("TOO_MANY", "Bạn đã có đủ số lịch hẹn sắp tới cửa hàng cho phép. "
                              "Hãy đổi hoặc huỷ một lịch hiện có trước (list_my_consultations).")
    if error.code == "INVALID_APPOINTMENT_STATUS":
        return BookingProblem("NOT_ACTIVE", f"Lịch {code or 'này'} không còn ở trạng thái đã xác nhận nên không đổi/huỷ được nữa.")
    if error.status == 401:
        return BookingProblem("LOGIN_REQUIRED", SESSION_EXPIRED)
    if error.status == 403:
        return BookingProblem("ACCOUNT_BLOCKED", "Tài khoản của khách đang bị khoá nên không đặt / đổi / huỷ lịch được. Mời khách liên hệ "
                              f"cửa hàng{' qua ' + hotline if hotline else ''}.")
    if error.status == 400:
        field = str(d.get("field") or "")
        if field == "startsAt":
            return BookingProblem("BAD_TIME", "Thời điểm không hợp lệ. Hãy chép nguyên văn trường `start` của find_consultation_slots.")
        if field == "date":
            return BookingProblem("BAD_DATE", "Ngày phải ở dạng YYYY-MM-DD, ví dụ 2026-10-06.")
        return BookingProblem("BAD_REQUEST", "Cửa hàng từ chối yêu cầu vì dữ liệu không hợp lệ. Kiểm tra lại dịch vụ, ngày giờ và mã lịch.")
    return BookingProblem("SHOP_UNAVAILABLE", SHOP_UNAVAILABLE)
