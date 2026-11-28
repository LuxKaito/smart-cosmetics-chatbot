"""Route cho nhân viên cửa hàng: xem lịch tư vấn trong ngày và chốt kết quả buổi hẹn. Chỉ nhận token nhân viên
(`role: "staff"`, sub = `staff:<userId>`, do backend cửa hàng ký bằng cùng JWT_SECRET); có ở mọi APP_ENV.

Thiếu / sai / hết hạn token -> 401; token khách, khách vãng lai, token dịch vụ -> 403.
"""
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from chatbot.api.deps import BookingDep, StaffDep
from chatbot.core.errors import AppError
from chatbot.schemas.appointments import StaffAppointment, StaffOutcome

router = APIRouter(prefix="/staff", tags=["staff"])

# `date` là tên tham số trên URL; [0-9] thay vì \d để không nhận chữ số Unicode
DateQuery = Annotated[str | None, Query(alias="date", pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$",
                                        description="Ngày theo giờ Việt Nam, dạng YYYY-MM-DD; bỏ trống = hôm nay")]


@router.get("/appointments", response_model=list[StaffAppointment])
def list_day_appointments(_staff: StaffDep, booking: BookingDep, day: DateQuery = None):
    """Mọi lịch hẹn (mọi trạng thái) bắt đầu trong ngày `date` (giờ Việt Nam, mặc định hôm nay), theo thứ tự giờ bắt đầu."""
    if day is None:
        chosen = booking.now().date()
    else:
        try:
            chosen = date.fromisoformat(day)
        except ValueError:          # đúng dạng nhưng không có ngày đó (2026-02-30)
            raise AppError("VALIDATION_ERROR", f"date: ngày {day} không tồn tại; dùng dạng YYYY-MM-DD.", 422) from None
    return booking.list_for_day(chosen)


@router.patch("/appointments/{appointment_id}", response_model=StaffAppointment)
def set_appointment_outcome(appointment_id: str, body: StaffOutcome, _staff: StaffDep, booking: BookingDep):
    """Chốt kết quả buổi hẹn: `completed` (đã hoàn thành) hoặc `no_show` (khách không đến). Chỉ từ lịch `confirmed` và từ
    giờ hẹn trở đi; gọi lại với đúng trạng thái đã chốt -> 200, không đổi gì. Lịch đã huỷ / đã chốt kết quả kia ->
    409 INVALID_STATUS; chưa tới giờ hẹn -> 409 TOO_EARLY; mã không tồn tại -> 404. Không gửi thư cho khách."""
    return booking.set_outcome(appointment_id, body.status)
