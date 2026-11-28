"""Nghiệp vụ đặt lịch: tìm giờ trống, đặt, đổi, huỷ. PostgreSQL là nguồn ghi duy nhất.

Mọi quy tắc kiểm được bằng mã (giờ mở cửa, không ở quá khứ, sức chứa, trùng giờ) đều kiểm ở đây và ở ràng buộc DB,
không giao cho LLM. Lỗi trả về là câu tiếng Việt nói rõ phải làm gì tiếp để agent chuyển lại cho khách.

Giờ nhận lịch, số chuyên viên, địa chỉ… lấy từ cài đặt cửa hàng (chatbot.core.shop_settings), mỗi thao tác đọc MỘT bản. Chưa đọc
được cài đặt thì thao tác ghi / tìm giờ trả lỗi SETTINGS_UNAVAILABLE; xem lịch đã có vẫn được (địa điểm để trống).
Đặt / đổi / huỷ ghi thư vào `notification_outbox` trong cùng transaction (chatbot.booking.outbox).
"""
from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta, timezone
from urllib.parse import urlencode

import psycopg
from psycopg.errors import ExclusionViolation, UniqueViolation
from psycopg.rows import dict_row

from chatbot.booking import outbox
from chatbot.core import shop_settings
from chatbot.core.config import SERVICES, BookingConfig, Service, get_settings
from chatbot.core.shop_settings import BookingRules, ShopSettings

CUSTOMER_CONSTRAINT = "appointments_customer_no_overlap"
WEEKDAYS = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]
# Mã lịch hẹn mới: LH-YYYYMMDD-NNN. Trước đây là LB-..., trùng tiền tố với mã chuyển khoản của cửa hàng (LB + 6 chữ số),
# nên đổi sang LH; các mã LB-... đã cấp vẫn hợp lệ ở mọi nơi (xem, đổi, huỷ, tool của agent, nhân viên chốt lịch).
CODE_PREFIX = "LH"
LEGACY_CODE_PREFIXES = ("LB",)
CODE_PREFIXES = (CODE_PREFIX, *LEGACY_CODE_PREFIXES)
# [0-9] thay vì \d: không nhận chữ số Unicode
APPOINTMENT_ID_RE = re.compile(rf"^(?:{'|'.join(CODE_PREFIXES)})-[0-9]{{8}}-[0-9]{{3,}}$")
PARTS_OF_DAY = {"sang": (0, 12), "chieu": (12, 17), "toi": (17, 24)}   # [giờ bắt đầu, giờ kết thúc)
SETTINGS_UNAVAILABLE = ("Hệ thống chưa đọc được giờ nhận lịch của cửa hàng nên chưa đặt, đổi hay huỷ lịch được lúc này. "
                        "Báo khách thử lại sau ít phút; không tự nêu khung giờ nào.")


class BookingError(Exception):
    """Lỗi nghiệp vụ: `code` cho máy, `message` (tiếng Việt, có hướng xử lý) cho agent chuyển tới khách."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def format_when(start: datetime, end: datetime) -> str:
    """'Thứ Ba, 06/10/2026 · 14:00–14:30' — chuỗi DUY NHẤT dùng cho câu trả lời và thẻ xác nhận."""
    return f"{WEEKDAYS[start.weekday()]}, {start:%d/%m/%Y} · {start:%H:%M}–{end:%H:%M}"


def date_label(start: datetime) -> str:
    return f"{start:%d/%m/%Y}"


def time_label(start: datetime, end: datetime) -> str:
    return f"{start:%H:%M} – {end:%H:%M}"


class BookingService:
    def __init__(self, cfg: BookingConfig | None = None, *,
                 now_fn: Callable[[], datetime] | None = None,
                 busy_fn: Callable[[datetime, datetime], list[tuple[datetime, datetime]]] | None = None,
                 settings_fn: Callable[[], ShopSettings | None] | None = None):
        self.cfg = cfg or get_settings().booking
        self._now = now_fn or (lambda: datetime.now(self.cfg.tz))
        # busy_fn: các khoảng shop tự chặn trên Google Calendar chính (nghỉ lễ, đóng cửa sớm). None = không xét.
        self._busy = busy_fn
        # settings_fn: cài đặt cửa hàng hiện hành (None = chưa đọc được). Mặc định tra lúc gọi để bộ test thay được nguồn.
        self._settings_fn = settings_fn

    # cài đặt cửa hàng
    def shop(self) -> ShopSettings | None:
        return self._settings_fn() if self._settings_fn else shop_settings.current()

    def _settings_or_refuse(self) -> ShopSettings:
        """Bản cài đặt của một thao tác ghi / tìm giờ; chưa đọc được thì từ chối rõ ràng (không tự đoán giờ mở cửa)."""
        settings = self.shop()
        if settings is None:
            raise BookingError("SETTINGS_UNAVAILABLE", SETTINGS_UNAVAILABLE)
        return settings

    def rules(self) -> BookingRules:
        return self._settings_or_refuse().booking

    # tiện ích thời gian
    def now(self) -> datetime:
        return self._now().astimezone(self.cfg.tz)

    def service(self, code: str) -> Service:
        svc = SERVICES.get((code or "").strip())
        if svc is None:
            raise BookingError("UNKNOWN_SERVICE", "Dịch vụ không hợp lệ. Chọn một trong: "
                               + "; ".join(f"{s.code} = {s.name} ({s.minutes} phút)" for s in SERVICES.values()))
        return svc

    def parse_start(self, value: str) -> datetime:
        try:
            dt = datetime.fromisoformat((value or "").strip())
        except ValueError:
            raise BookingError("BAD_TIME", "Thời điểm phải ở dạng YYYY-MM-DDTHH:MM (giờ Việt Nam), ví dụ 2026-10-06T14:00.") from None
        return (dt.replace(tzinfo=self.cfg.tz) if dt.tzinfo is None else dt.astimezone(self.cfg.tz)).replace(second=0, microsecond=0)

    def parse_day(self, value: str) -> date:
        try:
            return date.fromisoformat((value or "").strip()[:10])
        except ValueError:
            raise BookingError("BAD_DATE", "Ngày phải ở dạng YYYY-MM-DD, ví dụ 2026-10-06.") from None

    def _check_start(self, start: datetime, svc: Service, cfg: BookingRules) -> datetime:
        """Kiểm tra tất định một thời điểm bắt đầu theo quy tắc `cfg`; trả về thời điểm kết thúc."""
        now = self.now()
        end = start + timedelta(minutes=svc.minutes)
        if start < now:
            raise BookingError("PAST", f"Thời điểm {start:%H:%M %d/%m/%Y} đã qua. Hôm nay là {now:%d/%m/%Y}; hãy chọn giờ khác.")
        if start < now + timedelta(minutes=cfg.lead_minutes):
            raise BookingError("TOO_SOON", f"Cần đặt trước ít nhất {cfg.lead_minutes // 60} giờ. Hãy chọn khung giờ muộn hơn.")
        if start.date() > (now + timedelta(days=cfg.max_days_ahead)).date():
            raise BookingError("TOO_FAR", f"Chỉ nhận đặt lịch trong {cfg.max_days_ahead} ngày tới.")
        if start.minute % cfg.slot_minutes or start.time() < cfg.open_at or end.time() > cfg.close_at or end.date() != start.date():
            raise BookingError("OUTSIDE_HOURS", f"Cửa hàng nhận lịch {cfg.open_at:%H:%M}–{cfg.close_at:%H:%M}, mỗi khung cách nhau "
                               f"{cfg.slot_minutes} phút và phải kết thúc trước giờ đóng cửa. Hãy gọi find_consultation_slots để lấy giờ hợp lệ.")
        return end

    # DB
    @contextmanager
    def _conn(self) -> Iterator[psycopg.Connection]:
        with psycopg.connect(self.cfg.pg_uri, row_factory=dict_row) as conn:
            yield conn

    def _contact(self, conn, customer_id: str) -> dict:
        """Mã, tên, email tài khoản cửa hàng (`customers.email`, ai-bridge đồng bộ) của khách — CHỈ dùng phía server (người nhận thư
        trong outbox, nhãn sự kiện lịch), không trả cho LLM."""
        row = conn.execute("SELECT customer_id, full_name, email FROM customers WHERE customer_id = %s", (customer_id,)).fetchone()
        if row is None:
            raise BookingError("UNKNOWN_CUSTOMER", "Không tìm thấy tài khoản khách hàng. Khách cần đăng nhập để đặt lịch.")
        return row

    def contact(self, customer_id: str) -> dict:
        with self._conn() as conn:
            return self._contact(conn, customer_id)

    def _public(self, row: dict, settings: ShopSettings | None = None) -> dict:
        """Bản ghi lịch hẹn ở dạng trả cho agent (không có dữ liệu liên hệ). `settings`: bản cài đặt của thao tác; chưa đọc
        được thì địa điểm để trống."""
        svc = SERVICES.get(row["service_code"])
        start, end = row["starts_at"].astimezone(self.cfg.tz), row["ends_at"].astimezone(self.cfg.tz)
        return {
            "appointment_id": row["appointment_id"], "status": row["status"],
            "service_code": row["service_code"], "service": svc.name if svc else row["service_code"],
            "start": start.isoformat(timespec="minutes"), "end": end.isoformat(timespec="minutes"),
            "when": format_when(start, end), "date_label": date_label(start),
            "time_label": time_label(start, end), "minutes": int((end - start).total_seconds() // 60),
            "location": settings.shop.location if settings else "", "note": row.get("note") or "",
        }

    # tìm giờ trống
    def find_slots(self, service_code: str, day: str, part_of_day: str = "", limit: int = 6) -> dict:
        svc, now = self.service(service_code), self.now()
        cfg = self.rules()
        d = self.parse_day(day)
        if d < now.date():
            raise BookingError("PAST", f"Ngày {d:%d/%m/%Y} đã qua. Hôm nay là {WEEKDAYS[now.weekday()]}, {now:%d/%m/%Y}.")
        if d > (now + timedelta(days=cfg.max_days_ahead)).date():
            raise BookingError("TOO_FAR", f"Chỉ nhận đặt lịch trong {cfg.max_days_ahead} ngày tới "
                               f"(đến hết {(now + timedelta(days=cfg.max_days_ahead)):%d/%m/%Y}).")
        lo, hi = PARTS_OF_DAY.get((part_of_day or "").strip().lower(), (0, 24))
        day_open = datetime.combine(d, cfg.open_at, self.cfg.tz)
        day_close = datetime.combine(d, cfg.close_at, self.cfg.tz)
        with self._conn() as conn:
            taken = conn.execute(
                "SELECT starts_at, ends_at FROM appointments WHERE status = 'confirmed' AND starts_at < %s AND ends_at > %s",
                (day_close, day_open)).fetchall()
        blocked = self._busy(day_open, day_close) if self._busy else []
        slots, t = [], day_open
        earliest = now + timedelta(minutes=cfg.lead_minutes)
        while t + timedelta(minutes=svc.minutes) <= day_close:
            end = t + timedelta(minutes=svc.minutes)
            if t >= earliest and lo <= t.hour < hi and not any(b0 < end and b1 > t for b0, b1 in blocked):
                used = sum(1 for r in taken if r["starts_at"] < end and r["ends_at"] > t)
                if used < cfg.consultants:
                    slots.append({"start": t.isoformat(timespec="minutes"), "label": f"{t:%H:%M}–{end:%H:%M}",
                                  "seats_left": cfg.consultants - used})
            t += timedelta(minutes=cfg.slot_minutes)
        total = len(slots)
        if total > limit:                      # trải đều trong ngày thay vì chỉ lấy các giờ sớm nhất
            step = (total - 1) / (limit - 1)
            slots = [slots[round(i * step)] for i in range(limit)]
        return {"service": svc.name, "minutes": svc.minutes, "date": d.isoformat(),
                "weekday": WEEKDAYS[d.weekday()], "date_label": f"{WEEKDAYS[d.weekday()]}, {d:%d/%m/%Y}",
                "slots": slots, "total_free": total,
                "hint": "" if slots else "Ngày này đã hết giờ trống theo yêu cầu. Thử buổi khác hoặc ngày khác."}

    # đặt / đổi / huỷ
    def _check_self_overlap(self, conn, customer_id: str, start: datetime, end: datetime, exclude_id: str = "") -> None:
        """Báo lỗi rõ ràng khi khách tự trùng lịch; ràng buộc EXCLUDE theo khách vẫn là chốt chặn cuối khi đặt đồng thời."""
        if conn.execute("SELECT 1 FROM appointments WHERE customer_id = %s AND status = 'confirmed' "
                        "AND starts_at < %s AND ends_at > %s AND appointment_id <> %s LIMIT 1",
                        (customer_id, end, start, exclude_id)).fetchone():
            raise BookingError("OVERLAP_SELF", "Bạn đã có một lịch hẹn khác trùng khung giờ này. "
                               "Xem lịch hiện có bằng list_my_consultations rồi chọn giờ khác.")

    def _next_code(self, conn, day: date, skip: int = 0) -> str:
        """Mã lịch hẹn LH-YYYYMMDD-NNN: NNN = số lớn nhất đã cấp trong ngày + 1, xét CHUNG mọi tiền tố (LH và LB cũ) và tính cả
        lịch đã huỷ. Nhờ vậy một số NNN chỉ thuộc về một lịch trong ngày dù tiền tố nào (ngày đã có LB-...-001 thì lịch mới
        là LH-...-002), và lấy số lớn nhất thay vì đếm nên không cấp lại số của một mã bị ghi lẻ ngoài service.
        Chỉ gọi khi đang giữ khoá advisory của ngày đó. `skip` > 0 chỉ dùng khi va chạm khoá UNIQUE (ghi ngoài service)
        để thử số kế tiếp."""
        stamp = f"{day:%Y%m%d}"
        same_day = f"^({'|'.join(CODE_PREFIXES)})-{stamp}-[0-9]+$"
        n = conn.execute("SELECT coalesce(max(substring(appointment_id FROM '[0-9]+$')::int), 0) AS n FROM appointments "
                         "WHERE appointment_id ~ %s", (same_day,)).fetchone()["n"]
        return f"{CODE_PREFIX}-{stamp}-{n + 1 + skip:03d}"

    def _insert_on_free_seat(self, conn, sql: str, params_for_seat: Callable[[int], tuple], day: date, consultants: int,
                             on_unique: Callable[[], None] | None = None) -> dict:
        """Thử lần lượt từng ghế trong SAVEPOINT; ràng buộc EXCLUDE quyết định ghế nào còn trống.
        Khoá advisory theo NGÀY xếp hàng các giao dịch ghi cùng ngày: nhiều giao dịch cùng dò ghế song song sẽ chờ
        chéo nhau ở bước kiểm tra EXCLUDE và bị PostgreSQL huỷ vì deadlock (test_concurrent_bookings bắt được lỗi này)."""
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"booking:{day.isoformat()}",))
        for seat in range(1, consultants + 1):
            for attempt in range(5):
                try:
                    with conn.transaction():
                        return conn.execute(sql, params_for_seat(seat)).fetchone()
                except UniqueViolation:           # trùng mã (hiếm: có người ghi mã ngoài service) -> lấy mã kế tiếp
                    if on_unique is None or attempt == 4:
                        raise
                    on_unique()
                    continue
                except ExclusionViolation as exc:
                    if exc.diag.constraint_name == CUSTOMER_CONSTRAINT:
                        raise BookingError("OVERLAP_SELF", "Bạn đã có một lịch hẹn khác trùng khung giờ này. "
                                           "Xem lịch hiện có bằng list_my_consultations rồi chọn giờ khác.") from None
                    break                          # ghế này đã có người: thử ghế kế tiếp
        raise BookingError("SLOT_TAKEN", "Khung giờ này vừa có người đặt mất. Hãy gọi find_consultation_slots để lấy các giờ còn trống.")

    def book(self, customer_id: str, service_code: str, start: str, note: str = "") -> dict:
        """Đặt lịch; trả bản ghi công khai + `created` + `email_notification` (queued | no_email_on_file). Thư xác nhận ghi
        vào outbox CÙNG transaction; gọi lặp trả lịch đã có và không ghi thư lần hai."""
        svc = self.service(service_code)
        settings = self._settings_or_refuse()
        cfg = settings.booking
        starts_at = self.parse_start(start)
        ends_at = self._check_start(starts_at, svc, cfg)
        with self._conn() as conn:
            contact = self._contact(conn, customer_id)
            same = conn.execute(
                "SELECT * FROM appointments WHERE customer_id = %s AND service_code = %s AND starts_at = %s AND status = 'confirmed'",
                (customer_id, svc.code, starts_at)).fetchone()
            if same:                            # gọi lặp (retry / resume) -> trả đúng lịch đã có, không tạo bản thứ hai
                return {**self._public(same, settings), "created": False,
                        "email_notification": outbox.stored_email_notice(same.get("email_status"))}
            active = conn.execute(
                "SELECT count(*) AS n FROM appointments WHERE customer_id = %s AND status = 'confirmed' AND starts_at > %s",
                (customer_id, self.now())).fetchone()["n"]
            if active >= cfg.max_active_per_customer:
                raise BookingError("TOO_MANY", f"Mỗi khách giữ tối đa {cfg.max_active_per_customer} lịch hẹn sắp tới. "
                                   "Hãy đổi hoặc huỷ một lịch hiện có trước (list_my_consultations).")
            self._check_self_overlap(conn, customer_id, starts_at, ends_at)
            skip = [0]                          # mã được tính SAU khi giữ khoá advisory của ngày (trong _insert_on_free_seat)
            row = self._insert_on_free_seat(
                conn,
                "INSERT INTO appointments (appointment_id, customer_id, service_code, seat, starts_at, ends_at, note) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING *",
                lambda seat: (self._next_code(conn, starts_at.date(), skip[0]), customer_id, svc.code, seat, starts_at, ends_at,
                              (note or "").strip()[:500] or None),
                starts_at.date(), cfg.consultants, on_unique=lambda: skip.__setitem__(0, skip[0] + 1))
            email = outbox.enqueue(conn, "confirmed", row, contact, self.cfg.tz)
        return {**self._public(row, settings), "created": True, "email_notification": email}

    def list_for_customer(self, customer_id: str, include_past: bool = False) -> list[dict]:
        """Các lịch hẹn SẮP TỚI còn hiệu lực của khách, theo thứ tự thời gian (trợ lý dùng mặc định này).
        include_past: thêm lịch sử (đã qua, đã huỷ, nhân viên đã chốt đã đến / không đến) cho trang "Lịch hẹn" của
        cửa hàng; sắp tới trước, lịch sử sau, mới nhất lên đầu."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM appointments WHERE customer_id = %s AND status = 'confirmed' AND ends_at > %s "
                "ORDER BY starts_at LIMIT 20", (customer_id, self.now())).fetchall()
            if include_past:
                upcoming = {r["appointment_id"] for r in rows}
                history = conn.execute(
                    "SELECT * FROM appointments WHERE customer_id = %s ORDER BY starts_at DESC LIMIT 50",
                    (customer_id,)).fetchall()
                rows = [*rows, *(r for r in history if r["appointment_id"] not in upcoming)]
        settings = self.shop()
        return [self._public(r, settings) for r in rows]

    STAGES = {"completed": "completed", "no_show": "cancelled", "cancelled": "cancelled"}

    def get_for_customer(self, customer_id: str, appointment_id: str) -> dict:
        """Chi tiết MỘT lịch hẹn của chính khách (cho trang chi tiết). Lịch của khách khác hoặc mã lạ -> NOT_FOUND như nhau."""
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM appointments WHERE appointment_id = %s AND customer_id = %s",
                               ((appointment_id or "").strip().upper(), customer_id)).fetchone()
            contact = conn.execute("SELECT full_name FROM customers WHERE customer_id = %s", (customer_id,)).fetchone()
        if row is None:
            raise BookingError("NOT_FOUND", "Không tìm thấy lịch hẹn này trong tài khoản của bạn. Gọi list_my_consultations để xem mã lịch đúng.")
        settings = self.shop()
        pub = self._public(row, settings)
        start, end = row["starts_at"].astimezone(self.cfg.tz), row["ends_at"].astimezone(self.cfg.tz)
        stage = self.STAGES.get(row["status"])
        if stage is None:                       # confirmed: "upcoming" từ ngày hẹn trở đi
            stage = "upcoming" if start.date() <= self.now().date() else "confirmed"
        shop = settings.shop if settings else None
        maps = shop.directions_url if shop else ""
        gcal = "https://calendar.google.com/calendar/render?" + urlencode({
            "action": "TEMPLATE", "text": f"{pub['service']} — {shop.name}" if shop else pub["service"],
            "dates": f"{start.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}/{end.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}",
            "details": f"{pub['service']}{' tại ' + shop.name if shop else ''}. Mã lịch hẹn: {row['appointment_id']}.",
            "location": f"{shop.name}, {shop.address}" if shop else ""})
        return {"appointment_id": pub["appointment_id"], "status": pub["status"], "service_code": pub["service_code"],
                "service": pub["service"], "date_label": pub["date_label"], "weekday": WEEKDAYS[start.weekday()],
                "time_label": pub["time_label"], "start": pub["start"], "end": pub["end"], "minutes": pub["minutes"],
                "location": pub["location"], "customer_name": (contact or {}).get("full_name") or "", "note": pub["note"],
                "gcal_url": gcal, "maps_url": maps, "stage": stage}

    def _own_upcoming(self, conn, customer_id: str, appointment_id: str, settings: ShopSettings) -> dict:
        row = conn.execute("SELECT * FROM appointments WHERE appointment_id = %s AND customer_id = %s FOR UPDATE",
                           ((appointment_id or "").strip().upper(), customer_id)).fetchone()
        if row is None:      # lịch của khách khác cũng trả đúng câu này — không tiết lộ nó có tồn tại hay không
            raise BookingError("NOT_FOUND", "Không tìm thấy lịch hẹn này trong tài khoản của bạn. Gọi list_my_consultations để xem mã lịch đúng.")
        if row["status"] != "confirmed":
            raise BookingError("NOT_ACTIVE", f"Lịch {row['appointment_id']} đã ở trạng thái '{row['status']}', không đổi/huỷ được nữa.")
        lead, hotline = settings.booking.lead_minutes, settings.shop.hotline
        if row["starts_at"] < self.now() + timedelta(minutes=lead):
            raise BookingError("TOO_LATE", f"Chỉ đổi/huỷ được trước giờ hẹn ít nhất {lead // 60} giờ. "
                               f"Vui lòng liên hệ cửa hàng{' qua ' + hotline if hotline else ''}.")
        return row

    def reschedule(self, customer_id: str, appointment_id: str, new_start: str) -> dict:
        """Đổi giờ; trả bản ghi công khai + `changed` + `previous_when` + `email_notification`. Thư cập nhật (kèm giờ cũ) ghi
        vào outbox cùng transaction, chỉ khi giờ thật sự đổi. Đặt lại `calendar_status` để Google Calendar được đồng bộ lại."""
        settings = self._settings_or_refuse()
        starts_at = self.parse_start(new_start)
        with self._conn() as conn:
            old = self._own_upcoming(conn, customer_id, appointment_id, settings)
            svc = self.service(old["service_code"])
            ends_at = self._check_start(starts_at, svc, settings.booking)
            if starts_at == old["starts_at"]:
                return {**self._public(old, settings), "changed": False,
                        "email_notification": outbox.stored_email_notice(old.get("email_status"))}
            contact = self._contact(conn, customer_id)
            self._check_self_overlap(conn, customer_id, starts_at, ends_at, exclude_id=old["appointment_id"])
            row = self._insert_on_free_seat(
                conn,
                "UPDATE appointments SET seat = %s, starts_at = %s, ends_at = %s, ics_sequence = ics_sequence + 1, "
                "email_status = 'pending', calendar_status = 'pending', notify_error = NULL WHERE appointment_id = %s RETURNING *",
                lambda seat: (seat, starts_at, ends_at, old["appointment_id"]),
                starts_at.date(), settings.booking.consultants)
            email = outbox.enqueue(conn, "rescheduled", row, contact, self.cfg.tz, previous=old)
        prev = self._public(old, settings)
        return {**self._public(row, settings), "changed": True, "previous_when": prev["when"], "email_notification": email}

    def cancel(self, customer_id: str, appointment_id: str, reason: str = "") -> dict:
        """Huỷ; thư báo huỷ (kèm lý do) ghi vào outbox cùng transaction. Trả bản ghi công khai + `email_notification`."""
        settings = self._settings_or_refuse()
        with self._conn() as conn:
            old = self._own_upcoming(conn, customer_id, appointment_id, settings)
            contact = self._contact(conn, customer_id)
            row = conn.execute(
                "UPDATE appointments SET status = 'cancelled', cancelled_at = now(), cancel_reason = %s, "
                "ics_sequence = ics_sequence + 1, email_status = 'pending', calendar_status = 'pending', notify_error = NULL "
                "WHERE appointment_id = %s RETURNING *", ((reason or "").strip()[:300] or None, old["appointment_id"])).fetchone()
            email = outbox.enqueue(conn, "cancelled", row, contact, self.cfg.tz)
        return {**self._public(row, settings), "email_notification": email}

    # nhân viên cửa hàng: lịch trong ngày, chốt kết quả buổi hẹn (/staff/appointments)
    STAFF_OUTCOMES = ("completed", "no_show")
    STATUS_LABELS = {"confirmed": "đã xác nhận", "cancelled": "đã huỷ", "completed": "đã hoàn thành", "no_show": "khách không đến"}
    _STAFF_SELECT = ("SELECT a.*, c.full_name AS customer_name, c.phone AS customer_phone FROM appointments a "
                     "LEFT JOIN customers c ON c.customer_id = a.customer_id ")

    def _staff_item(self, row: dict, settings: ShopSettings | None) -> dict:
        """Bản ghi cho màn hình nhân viên: như `_public` thêm ghế và tên, số điện thoại của khách. Chỉ route /staff/* dùng —
        không bao giờ trả cho agent / LLM."""
        return {**self._public(row, settings), "seat": row["seat"], "customer_id": row["customer_id"],
                "customer_name": row.get("customer_name") or "", "customer_phone": row.get("customer_phone") or None}

    def list_for_day(self, day: date) -> list[dict]:
        """Mọi lịch hẹn (mọi trạng thái) bắt đầu trong NGÀY `day` theo giờ Việt Nam, theo thứ tự giờ bắt đầu."""
        lo = datetime.combine(day, time(0), self.cfg.tz)
        hi = datetime.combine(day + timedelta(days=1), time(0), self.cfg.tz)
        with self._conn() as conn:
            rows = conn.execute(self._STAFF_SELECT + "WHERE a.starts_at >= %s AND a.starts_at < %s "
                                "ORDER BY a.starts_at, a.seat, a.appointment_id", (lo, hi)).fetchall()
        settings = self.shop()                  # một bản cài đặt cho cả danh sách
        return [self._staff_item(r, settings) for r in rows]

    def _check_outcome(self, row: dict, status: str) -> bool:
        """Quy tắc chốt kết quả: True = cần ghi, False = đã đúng trạng thái này (gọi lặp, không đổi gì). Chỉ chốt được lịch
        đang `confirmed` và chỉ từ giờ hẹn trở đi; lịch đã huỷ hay đã chốt kết quả kia -> INVALID_STATUS, chưa tới giờ -> TOO_EARLY."""
        if status not in self.STAFF_OUTCOMES:
            raise BookingError("BAD_STATUS", "Trạng thái chỉ được là completed (đã hoàn thành) hoặc no_show (khách không đến).")
        current, code = row["status"], row["appointment_id"]
        if current == status:
            return False
        if current != "confirmed":
            raise BookingError("INVALID_STATUS", f"Lịch {code} {self.STATUS_LABELS.get(current, current)} nên không chuyển sang "
                               f"'{self.STATUS_LABELS[status]}' được. Chỉ lịch đang ở trạng thái đã xác nhận mới chốt được kết quả.")
        start = row["starts_at"].astimezone(self.cfg.tz)
        if self.now() < start:
            raise BookingError("TOO_EARLY", f"Lịch {code} bắt đầu lúc {start:%H:%M} ngày {start:%d/%m/%Y}; chỉ chốt kết quả "
                               "(đã hoàn thành / khách không đến) từ giờ hẹn trở đi.")
        return True

    def set_outcome(self, appointment_id: str, status: str) -> dict:
        """Nhân viên chốt kết quả một lịch hẹn: `completed` hoặc `no_show`. Chỉ đổi cột status — không gửi thư cho khách,
        không đụng ics_sequence / sự kiện Google Calendar."""
        code = (appointment_id or "").strip().upper()
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM appointments WHERE appointment_id = %s FOR UPDATE", (code,)).fetchone()
            if row is None:
                raise BookingError("NOT_FOUND", f"Không tìm thấy lịch hẹn {code}. Kiểm tra lại mã trong danh sách lịch của ngày.")
            if self._check_outcome(row, status):
                conn.execute("UPDATE appointments SET status = %s WHERE appointment_id = %s", (status, code))
            out = conn.execute(self._STAFF_SELECT + "WHERE a.appointment_id = %s", (code,)).fetchone()
        return self._staff_item(out, self.shop())

    # trạng thái Google Calendar
    def raw(self, appointment_id: str) -> dict:
        with self._conn() as conn:
            return conn.execute("SELECT * FROM appointments WHERE appointment_id = %s", (appointment_id,)).fetchone()

    def mark_calendar(self, appointment_id: str, *, status: str, google_event_id: str | None, error: str | None) -> None:
        with self._conn() as conn:
            conn.execute("UPDATE appointments SET calendar_status = %s, google_event_id = COALESCE(%s, google_event_id), "
                         "notify_error = %s WHERE appointment_id = %s", (status, google_event_id, error, appointment_id))

    def pending_calendar(self) -> list[dict]:
        """Lịch hẹn còn nợ đồng bộ Google Calendar. Lịch nhân viên đã đánh dấu "đã đến" / "không đến" thì buổi hẹn đã qua:
        không đồng bộ bù nữa."""
        with self._conn() as conn:
            return conn.execute("SELECT * FROM appointments WHERE calendar_status IN ('pending', 'failed') "
                                "AND status IN ('confirmed', 'cancelled') ORDER BY updated_at").fetchall()
