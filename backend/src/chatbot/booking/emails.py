"""Dựng thư xác nhận lịch hẹn: HTML (bảng + CSS inline), bản text thuần và link "Thêm vào Google Calendar".

Một lịch hẹn có ba loại thư: confirmed (đặt mới) · rescheduled (đổi giờ) · cancelled (huỷ).
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from pathlib import Path
from urllib.parse import quote, urlencode

from jinja2 import Environment, FileSystemLoader, select_autoescape

from chatbot.booking.service import WEEKDAYS
from chatbot.booking.service import date_label as fmt_date
from chatbot.booking.service import time_label as fmt_time
from chatbot.core.config import SERVICES, BookingConfig, get_settings

_env = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"),
                   autoescape=select_autoescape(["html"]), trim_blocks=True, lstrip_blocks=True)

LOGO_PATH = Path(__file__).parent / "templates" / "assets" / "logo-luxberry.png"
LOGO_CID = "luxberry-logo"
LOGO_SIZE = (260, 71)           # hiển thị (px); tệp gốc 520x142 cho màn hình mật độ cao

KINDS = {
    "confirmed": dict(status_label="Đã xác nhận lịch tư vấn", pill_fg="#C2386A", pill_bg="#FDE6EE", dot_bg="#E0457B", dot="&#10003;",
                      headline="Hẹn bạn tại buổi tư vấn|chăm sóc da cùng LuxBerry", footer_reason="đặt lịch tư vấn",
                      intro="lịch hẹn của bạn đã được ghi nhận thành công."),
    "rescheduled": dict(status_label="Đã đổi lịch tư vấn", pill_fg="#A5522F", pill_bg="#FDEBDD", dot_bg="#E58A4E", dot="&#8635;",
                        headline="Lịch tư vấn của bạn đã được đổi sang giờ mới", footer_reason="đổi lịch tư vấn",
                        intro="lịch hẹn của bạn đã được cập nhật sang thời gian mới."),
    "cancelled": dict(status_label="Đã huỷ lịch tư vấn", pill_fg="#7A6370", pill_bg="#F1E8EC", dot_bg="#9C8793", dot="&#10005;",
                      headline="Lịch tư vấn của bạn đã được huỷ", footer_reason="huỷ lịch tư vấn",
                      intro="lịch hẹn của bạn đã được huỷ theo yêu cầu."),
}


@dataclass
class EmailContent:
    subject: str
    text: str
    html: str
    gcal_url: str
    detail_url: str = ""


def google_event_id(appointment_id: str) -> str:
    """ID sự kiện do client tự đặt (chỉ ký tự base32hex a-v, 0-9): cùng một lịch hẹn luôn ra cùng một ID, nên gọi lại
    events.insert sau khi mạng rớt sẽ nhận 409 thay vì tạo sự kiện thứ hai."""
    return hashlib.sha1(f"luxberry-appointment:{appointment_id}".encode()).hexdigest()


def _utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def google_calendar_url(appt: dict, cfg: BookingConfig, details: str) -> str:
    return "https://calendar.google.com/calendar/render?" + urlencode({
        "action": "TEMPLATE", "text": f"{appt['service_name']} — {cfg.shop_name}",
        "dates": f"{_utc(appt['starts_at'])}/{_utc(appt['ends_at'])}",
        "details": details, "location": f"{cfg.shop_name}, {cfg.shop_address}"})


def render_email(kind: str, appt: dict, customer_name: str, cfg: BookingConfig, previous_when: str = "",
                 logo_src: str = f"cid:{LOGO_CID}") -> EmailContent:
    """appt: bản ghi appointments (starts_at/ends_at là datetime có múi giờ). `logo_src` mặc định là cid: của ảnh đính kèm
    inline; chỉ đổi khi xem thử trong trình duyệt."""
    k = KINDS[kind]
    svc = SERVICES.get(appt["service_code"])
    start, end = appt["starts_at"].astimezone(cfg.tz), appt["ends_at"].astimezone(cfg.tz)
    appt = {**appt, "service_name": svc.name if svc else appt["service_code"], "starts_at": start, "ends_at": end}
    code = appt["appointment_id"]
    day_label = f"{WEEKDAYS[start.weekday()]}, {fmt_date(start)}"
    time_label = fmt_time(start, end)
    hours = cfg.lead_minutes // 60
    contact = f" hoặc gọi {cfg.shop_hotline}" if cfg.shop_hotline else ""
    details = (f"{appt['service_name']} tại {cfg.shop_name}. Mã lịch hẹn: {code}. "
               f"Đổi/huỷ trước giờ hẹn ít nhất {hours} giờ.")
    gcal = google_calendar_url(appt, cfg, details)
    maps = cfg.shop_maps_url or "https://www.google.com/maps/search/?api=1&query=" + quote(f"{cfg.shop_name} {cfg.shop_address}")
    detail_url = f"{get_settings().frontend_url.rstrip('/')}/appointments/{quote(code)}"
    location = f"{cfg.shop_name}, {cfg.shop_address}"
    # (nhãn, giá trị, biểu tượng) — biểu tượng là ký tự trong ô hồng, vẫn hiện khi trình đọc thư chặn ảnh
    rows = [("Dịch vụ", appt["service_name"], "&#10047;"), ("Ngày", day_label, "&#9638;"), ("Giờ", time_label, "&#9719;"),
            ("Địa điểm", location, "&#8962;"), ("Mã lịch", code, "#")]
    if previous_when:
        rows.append(("Lịch cũ", previous_when, "&#8634;"))
    if appt.get("note") and kind != "cancelled":
        rows.append(("Ghi chú", appt["note"], "&#9998;"))
    subject = {"confirmed": "Xác nhận lịch hẹn", "rescheduled": "Lịch hẹn đã đổi", "cancelled": "Đã huỷ lịch hẹn"}[kind]         + f" · {start:%H:%M} {WEEKDAYS[start.weekday()]} {start:%d/%m} · {cfg.shop_name}"
    greeting = f"Xin chào {customer_name}, {k['intro']}"
    support = f"Nếu cần hỗ trợ hoặc đổi lịch, vui lòng liên hệ {cfg.shop_name.split()[0]}{contact}."
    reason = (f"Bạn nhận thư này vì vừa {k['footer_reason']} bằng tài khoản {cfg.shop_name} của mình (mã lịch {code}). "
              "Đây là thư giao dịch, không phải thư quảng cáo.")
    ctx = dict(k, kind=kind, subject=subject, shop_name=cfg.shop_name, shop_address=cfg.shop_address,
               customer_name=customer_name, greeting=greeting, rows=rows, previous_when=previous_when,
               minutes=int((end - start).total_seconds() // 60), time_label=time_label, gcal_url=gcal, maps_url=maps,
               detail_url=detail_url, support=support, reason=reason, logo_src=logo_src,
               logo_w=LOGO_SIZE[0], logo_h=LOGO_SIZE[1], appointment_id=code,
               preheader=f"{appt['service_name']} · {day_label} lúc {start:%H:%M} tại {cfg.shop_name}. Mã lịch {code}.")
    html = _env.get_template("appointment.html").render(**ctx)
    text_rows = "\n".join(f"  {label}: {value}" for label, value, _ in rows)
    text = (f"{cfg.shop_name.upper()}\n{k['status_label'].upper()}\n\n{k['headline'].replace('|', ' ')}\n\n{greeting}\n\n"
            f"THÔNG TIN LỊCH HẸN\n{text_rows}\n\n"
            f"Xem chi tiết lịch hẹn: {detail_url}\n"
            + ("" if kind == "cancelled" else
               f"Thêm vào Google Calendar: {gcal}\n"
               "Gợi ý: đến sớm 5–10 phút; có thể đổi lịch nếu cần.\n")
            + f"\n{support}\n\n{cfg.shop_name} — Chăm sóc làn da bằng sự thấu hiểu.\n{cfg.shop_address}\n{reason}\n")
    return EmailContent(subject=subject, text=text, html=html, gcal_url=gcal, detail_url=detail_url)


def build_mime(content: EmailContent, to_email: str, cfg: BookingConfig) -> EmailMessage:
    """multipart/alternative[ text, multipart/related[ html, logo.png (cid) ] ]
    — bản text cho trình đọc thư không hiện HTML; logo đính kèm inline nên hiện ngay, không cần host ảnh ngoài."""
    msg = EmailMessage()
    msg["Subject"] = content.subject
    msg["From"] = formataddr((cfg.shop_name, cfg.shop_email))
    msg["To"] = to_email
    msg["Reply-To"] = cfg.shop_email
    msg["Message-ID"] = make_msgid(domain=cfg.shop_email.split("@")[-1])
    msg.set_content(content.text)
    msg.add_alternative(content.html, subtype="html")
    if f"cid:{LOGO_CID}" in content.html:
        msg.get_payload()[-1].add_related(LOGO_PATH.read_bytes(), "image", "png", cid=f"<{LOGO_CID}>",
                                          filename="luxberry-logo.png", disposition="inline")
    return msg
