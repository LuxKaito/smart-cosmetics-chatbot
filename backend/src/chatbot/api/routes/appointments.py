from fastapi import APIRouter

from chatbot.api.deps import BookingDep, CustomerIdDep
from chatbot.schemas.appointments import AppointmentDetail, AppointmentSummary

router = APIRouter(prefix="/appointments", tags=["appointments"])


@router.get("", response_model=list[AppointmentSummary])
def list_appointments(customer_id: CustomerIdDep, booking: BookingDep, include_past: bool = False):
    """Lịch hẹn sắp tới của khách đang đăng nhập (khách vãng lai: 401). `?include_past=true`: kèm lịch sử (đã qua,
    đã huỷ, đã đến, không đến) để trang lịch hẹn của cửa hàng hiện kết quả nhân viên đã chốt."""
    return booking.list_for_customer(customer_id, include_past=include_past)


@router.get("/{appointment_id}", response_model=AppointmentDetail)
def get_appointment(appointment_id: str, customer_id: CustomerIdDep, booking: BookingDep):
    """Chi tiết một lịch hẹn. Lịch của khách khác và mã không tồn tại đều trả 404 như nhau."""
    return booking.get_for_customer(customer_id, appointment_id)
