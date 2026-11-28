from typing import Literal

from pydantic import BaseModel


class AppointmentSummary(BaseModel):
    appointment_id: str
    status: str
    service_code: str
    service: str
    start: str                  # ISO 8601, giờ cửa hàng (+07:00)
    end: str
    when: str                   # "Thứ Ba, 06/10/2026 · 14:00–14:30"
    date_label: str             # "06/10/2026"
    time_label: str             # "14:00 – 14:30"
    minutes: int
    location: str
    note: str


class AppointmentDetail(BaseModel):
    appointment_id: str
    status: str
    service_code: str
    service: str
    date_label: str
    weekday: str
    time_label: str
    start: str
    end: str
    minutes: int
    location: str
    customer_name: str
    note: str
    gcal_url: str
    maps_url: str
    stage: str                  # confirmed | upcoming | completed | cancelled


class StaffAppointment(BaseModel):
    """Một lịch hẹn trên màn hình nhân viên cửa hàng (/staff/appointments)."""
    appointment_id: str         # LH-YYYYMMDD-NNN (lịch cũ: LB-YYYYMMDD-NNN)
    status: str                 # confirmed | cancelled | completed | no_show
    service_code: str
    service: str
    start: str                  # ISO 8601, giờ cửa hàng (+07:00)
    end: str
    date_label: str             # "29/11/2026"
    time_label: str             # "09:00 – 09:30"
    minutes: int
    location: str
    note: str
    seat: int                   # ghế / chuyên viên tư vấn thứ mấy
    customer_id: str
    customer_name: str
    customer_phone: str | None  # None = khách chưa có số điện thoại


class StaffOutcome(BaseModel):
    """Kết quả buổi hẹn do nhân viên chốt."""
    status: Literal["completed", "no_show"]
