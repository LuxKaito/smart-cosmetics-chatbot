"""Email nhận thư của khách: khách tự thêm và xác minh bằng mã 6 số gửi tới chính địa chỉ đó; thư lịch hẹn chỉ gửi tới email đã
xác minh (`BookingService.contact`).

Chống lạm dụng hộp thư của cửa hàng: mã chỉ lưu dạng HMAC, hết hạn sau 10 phút, sai 5 lần phải xin mã mới; mỗi khách đợi 60 giây
giữa hai lần gửi và có hạn mức thư mỗi ngày (theo khách và toàn cửa hàng); mã không bao giờ nằm trong phản hồi API.
Khi đổi email, email cũ vẫn nhận thư cho tới khi email mới được xác minh.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
from collections.abc import Callable
from datetime import datetime
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from html import escape

from psycopg_pool import ConnectionPool

from chatbot.core.config import BookingConfig, get_settings
from chatbot.core.errors import AppError

log = logging.getLogger(__name__)

CODE_TTL_MINUTES = 10
RESEND_AFTER_SECONDS = 60
MAX_ATTEMPTS = 5
EMAIL_RE = re.compile(r"^[a-z0-9._%+\-]+@[a-z0-9\-]+(\.[a-z0-9\-]+)+$")
CODE_RE = re.compile(r"^\d{6}$")

Sender = Callable[[str, str, str], str]          # (địa chỉ nhận, mã, tên khách) -> "live" | "dry_run"


def normalize_email(raw: str) -> str:
    email = (raw or "").strip().lower()
    if len(email) > 254 or not EMAIL_RE.match(email):
        raise AppError("INVALID_EMAIL", "Email chưa đúng định dạng, ví dụ: ten@gmail.com.", 422)
    return email


def _hash(customer_id: str, email: str, code: str) -> str:
    key = get_settings().jwt_secret.encode()
    return hmac.new(key, f"{customer_id}|{email}|{code}".encode(), hashlib.sha256).hexdigest()


_STATE_SQL = f"""
    SELECT c.notify_email, c.notify_email_verified_at, v.email AS pending_email, v.code_hash, v.attempts,
           GREATEST(0, CEIL(EXTRACT(EPOCH FROM v.expires_at - now())))::int AS expires_in,
           GREATEST(0, CEIL(EXTRACT(EPOCH FROM v.sent_at + interval '{RESEND_AFTER_SECONDS} seconds' - now())))::int AS resend_in
    FROM customers c LEFT JOIN email_verifications v USING (customer_id)
    WHERE c.customer_id = %s"""


def get_state(pool: ConnectionPool, customer_id: str) -> dict:
    """Trạng thái cho trang Tài khoản: email đã xác minh (nếu có) và mã đang chờ (nếu có)."""
    with pool.connection() as conn:
        row = conn.execute(_STATE_SQL, (customer_id,)).fetchone()
    if row is None:
        raise AppError("CUSTOMER_NOT_FOUND", "Không tìm thấy tài khoản khách hàng.", 404)
    pending = bool(row["code_hash"]) and (row["expires_in"] or 0) > 0 and (row["attempts"] or 0) < MAX_ATTEMPTS
    verified = row["notify_email"] if row["notify_email_verified_at"] else None
    return {
        "email": verified,
        "verified_at": row["notify_email_verified_at"],
        "pending_email": row["pending_email"] if pending else None,
        "expires_in": row["expires_in"] if pending else 0,
        "resend_in": row["resend_in"] or 0,
        "delivery": "live" if get_settings().booking.live else "dry_run",
    }


def request_code(pool: ConnectionPool, customer_id: str, raw_email: str, send: Sender) -> dict:
    """Gửi mã tới `raw_email`. Thư gửi trong cùng giao dịch: gửi lỗi thì không có mã nào được lưu và không bị tính lượt."""
    email = normalize_email(raw_email)
    cfg = get_settings().booking
    with pool.connection() as conn, conn.transaction():
        cust = conn.execute("SELECT full_name, notify_email, notify_email_verified_at FROM customers WHERE customer_id = %s FOR UPDATE",
                            (customer_id,)).fetchone()
        if cust is None:
            raise AppError("CUSTOMER_NOT_FOUND", "Không tìm thấy tài khoản khách hàng.", 404)
        if cust["notify_email_verified_at"] and cust["notify_email"] == email:
            raise AppError("ALREADY_VERIFIED", "Email này đã được xác minh cho tài khoản của bạn.", 409)
        row = conn.execute(
            "SELECT sends_day = CURRENT_DATE AS today, sends_count, "
            f"GREATEST(0, CEIL(EXTRACT(EPOCH FROM sent_at + interval '{RESEND_AFTER_SECONDS} seconds' - now())))::int AS wait "
            "FROM email_verifications WHERE customer_id = %s FOR UPDATE", (customer_id,)).fetchone()
        if row and row["wait"] > 0:
            raise AppError("TOO_SOON", f"Vui lòng đợi {row['wait']} giây rồi gửi lại mã.", 429)
        sent_today = row["sends_count"] if row and row["today"] else 0
        if sent_today >= cfg.verify_per_customer_day:
            raise AppError("DAILY_LIMIT", f"Hôm nay bạn đã yêu cầu mã {sent_today} lần. Vui lòng thử lại vào ngày mai.", 429)
        total = conn.execute("SELECT COALESCE(SUM(sends_count), 0) AS n FROM email_verifications WHERE sends_day = CURRENT_DATE").fetchone()
        if total["n"] >= cfg.verify_global_day:
            log.warning(f"[account] đã chạm giới hạn {cfg.verify_global_day} thư mã xác minh trong ngày")
            raise AppError("SHOP_DAILY_LIMIT", "Hôm nay hệ thống đã gửi quá nhiều mã xác minh. Vui lòng thử lại vào ngày mai.", 429)
        code = f"{secrets.randbelow(1_000_000):06d}"
        conn.execute(
            "INSERT INTO email_verifications (customer_id, email, code_hash, expires_at, attempts, sent_at, sends_day, sends_count) "
            f"VALUES (%s, %s, %s, now() + interval '{CODE_TTL_MINUTES} minutes', 0, now(), CURRENT_DATE, %s) "
            "ON CONFLICT (customer_id) DO UPDATE SET email = EXCLUDED.email, code_hash = EXCLUDED.code_hash, "
            "expires_at = EXCLUDED.expires_at, attempts = 0, sent_at = EXCLUDED.sent_at, sends_day = EXCLUDED.sends_day, "
            "sends_count = EXCLUDED.sends_count",
            (customer_id, email, _hash(customer_id, email, code), sent_today + 1))
        try:
            send(email, code, cust["full_name"])
        except Exception as exc:
            log.warning(f"[account] chưa gửi được thư mã xác minh cho {customer_id}: {type(exc).__name__}: {exc}")
            raise AppError("EMAIL_SEND_FAILED", "Chưa gửi được thư chứa mã. Vui lòng thử lại sau ít phút.", 502) from None
    return get_state(pool, customer_id)


def confirm_code(pool: ConnectionPool, customer_id: str, raw_code: str) -> dict:
    code = (raw_code or "").strip()
    if not CODE_RE.match(code):
        raise AppError("INVALID_CODE", "Mã xác minh gồm 6 chữ số.", 422)
    error = None
    with pool.connection() as conn, conn.transaction():
        row = conn.execute("SELECT email, code_hash, attempts, expires_at > now() AS alive FROM email_verifications "
                           "WHERE customer_id = %s FOR UPDATE", (customer_id,)).fetchone()
        if row is None or not row["code_hash"]:
            raise AppError("NO_PENDING_CODE", "Chưa có mã nào đang chờ. Hãy nhập email rồi bấm Gửi mã.", 409)
        if not row["alive"]:
            raise AppError("CODE_EXPIRED", "Mã đã hết hạn. Bấm Gửi lại mã để nhận mã mới.", 410)
        if row["attempts"] >= MAX_ATTEMPTS:
            raise AppError("TOO_MANY_ATTEMPTS", f"Bạn đã nhập sai {MAX_ATTEMPTS} lần. Bấm Gửi lại mã để nhận mã mới.", 429)
        if hmac.compare_digest(row["code_hash"], _hash(customer_id, row["email"], code)):
            conn.execute("UPDATE customers SET notify_email = %s, notify_email_verified_at = now() WHERE customer_id = %s",
                         (row["email"], customer_id))
            conn.execute("UPDATE email_verifications SET code_hash = '', expires_at = now() WHERE customer_id = %s", (customer_id,))
        else:
            # lượt sai phải được LƯU, nên ghi xong rồi mới báo lỗi (ném lỗi trong giao dịch sẽ huỷ luôn lần đếm này)
            conn.execute("UPDATE email_verifications SET attempts = attempts + 1 WHERE customer_id = %s", (customer_id,))
            left = MAX_ATTEMPTS - row["attempts"] - 1
            error = AppError("WRONG_CODE", f"Mã chưa đúng. Bạn còn {left} lần thử." if left else
                             f"Mã chưa đúng. Bạn đã nhập sai {MAX_ATTEMPTS} lần, bấm Gửi lại mã để nhận mã mới.", 400)
    if error:
        raise error
    return get_state(pool, customer_id)


def cancel_pending(pool: ConnectionPool, customer_id: str) -> dict:
    """Huỷ mã đang chờ (khách gõ nhầm email). Không xoá dòng: giới hạn gửi trong ngày vẫn giữ nguyên."""
    with pool.connection() as conn:
        conn.execute("UPDATE email_verifications SET code_hash = '', expires_at = now() WHERE customer_id = %s", (customer_id,))
    return get_state(pool, customer_id)


def remove_email(pool: ConnectionPool, customer_id: str) -> dict:
    """Gỡ email nhận thư: từ giờ không gửi thư lịch hẹn cho khách này nữa."""
    with pool.connection() as conn, conn.transaction():
        conn.execute("UPDATE customers SET notify_email = NULL, notify_email_verified_at = NULL WHERE customer_id = %s", (customer_id,))
        conn.execute("UPDATE email_verifications SET code_hash = '', expires_at = now() WHERE customer_id = %s", (customer_id,))
    return get_state(pool, customer_id)


# thư chứa mã
def build_code_mime(to_email: str, code: str, full_name: str, cfg: BookingConfig) -> EmailMessage:
    from chatbot.booking.emails import LOGO_CID, LOGO_PATH

    name = full_name or "bạn"
    msg = EmailMessage()
    msg["Subject"] = f"{code} là mã xác minh email của bạn tại {cfg.shop_name}"
    msg["From"] = formataddr((cfg.shop_name, cfg.shop_email))
    msg["To"] = to_email
    msg["Reply-To"] = cfg.shop_email
    msg["Message-ID"] = make_msgid(domain=cfg.shop_email.split("@")[-1])
    msg.set_content(
        f"Chào {name},\n\nMã xác minh email nhận thư của bạn tại {cfg.shop_name} là: {code}\n\n"
        f"Mã có hiệu lực trong {CODE_TTL_MINUTES} phút. Sau khi xác minh, thư xác nhận lịch hẹn sẽ được gửi tới địa chỉ này.\n"
        "Nếu bạn không yêu cầu mã, hãy bỏ qua thư này: email của bạn sẽ không được thêm vào tài khoản nào.\n\n"
        f"{cfg.shop_name}\n{cfg.shop_address}\n")
    html = f"""<!doctype html><html lang="vi"><body style="margin:0;background:#FBF4F7;font-family:Arial,Helvetica,sans-serif;color:#3B2A33">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#FBF4F7;padding:24px 12px"><tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:480px;background:#ffffff;border-radius:16px;padding:28px">
<tr><td><img src="cid:{LOGO_CID}" width="180" alt="{escape(cfg.shop_name)}" style="display:block;margin-bottom:20px"></td></tr>
<tr><td style="font-size:16px;line-height:1.6">Chào {escape(name)},<br>Đây là mã xác minh email nhận thư của bạn:</td></tr>
<tr><td style="padding:18px 0"><div style="font-size:34px;font-weight:700;letter-spacing:8px;color:#C2386A;background:#FDE6EE;
border-radius:12px;padding:14px 0;text-align:center">{code}</div></td></tr>
<tr><td style="font-size:14px;line-height:1.6;color:#6B5560">Mã có hiệu lực trong {CODE_TTL_MINUTES} phút. Sau khi xác minh, thư xác nhận
lịch hẹn sẽ được gửi tới địa chỉ này.<br><br>Nếu bạn không yêu cầu mã, hãy bỏ qua thư này: email của bạn sẽ không được thêm vào
tài khoản nào.</td></tr>
<tr><td style="padding-top:20px;font-size:12px;color:#9C8793">{escape(cfg.shop_name)} · {escape(cfg.shop_address)}</td></tr>
</table></td></tr></table></body></html>"""
    msg.add_alternative(html, subtype="html")
    msg.get_payload()[-1].add_related(LOGO_PATH.read_bytes(), "image", "png", cid=f"<{LOGO_CID}>",
                                      filename="luxberry-logo.png", disposition="inline")
    return msg


def mail_sender(cfg: BookingConfig | None = None) -> Sender:
    """Gửi thật qua Gmail của cửa hàng khi đã nối Google; chưa nối (dry_run) thì ghi thư ra backend/var/outbox/."""
    cfg = cfg or get_settings().booking

    def send(to_email: str, code: str, full_name: str) -> str:
        msg = build_code_mime(to_email, code, full_name, cfg)
        if cfg.live:
            from chatbot.booking.notify import _google
            _google(cfg).send(msg)
            return "live"
        cfg.outbox_dir.mkdir(parents=True, exist_ok=True)
        (cfg.outbox_dir / f"verify-{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(3)}.eml").write_bytes(msg.as_bytes())
        return "dry_run"
    return send
