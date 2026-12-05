"""Thông tin công khai của cửa hàng mà trợ lý trả lời được bằng dữ liệu thật (thay cho câu "liên hệ CSKH"):
- giao hàng: phí nội thành / toàn quốc, ngưỡng miễn phí, số ngày giao — `GET /shop` (nhóm `shipping`, chatbot.core.shop_settings);
- thanh toán: phương thức đang bật — `GET /shop` (nhóm `payment`);
- khuyến mãi: voucher đang chạy — `GET {SHOP_API_URL}/vouchers` (công khai);
- đổi trả: bài chính sách (loại POLICY) — `GET {SHOP_API_URL}/content/posts/chinh-sach-doi-tra` (HTML -> chữ thường);
- liên hệ: hotline, email, giờ mở cửa, địa chỉ — `GET /shop`; kèm dòng nút gọi / email / chỉ đường (`topic_actions`).

Voucher và bài chính sách được giữ trong bộ nhớ như cài đặt cửa hàng (5 phút, lỗi thì dùng bản gần nhất, chưa từng đọc được thì
không ghi nhớ lỗi). Chưa đọc được thì các hàm `*_text` trả None: người gọi nói "chưa có thông tin" / mời liên hệ CSKH, không bịa.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from html.parser import HTMLParser

from chatbot.core import shop_settings
from chatbot.core.config import get_settings
from chatbot.core.shop_settings import ShopSettings, ShopSettingsSource, fetch_from_bff

RETURN_POLICY_SLUG = "chinh-sach-doi-tra"
TOPICS = ("giao_hang", "khuyen_mai", "doi_tra", "thanh_toan", "lien_he")
PAYMENT_LABELS = {"cod": "thanh toán khi nhận hàng (COD)", "sepay": "chuyển khoản ngân hàng qua mã QR (SePay)"}


def money(amount: int | float) -> str:
    """285000 -> '285.000đ'."""
    return f"{int(round(amount)):,}".replace(",", ".") + "đ"


# ---------- voucher ----------
@dataclass(frozen=True)
class Voucher:
    code: str
    name: str
    description: str
    discount_type: str            # percent | fixed
    discount_value: float
    min_order_value: int
    max_discount: int | None
    end_date: str                 # ISO
    remaining: int | None         # số lượt còn lại (None = không rõ)

    @property
    def benefit(self) -> str:
        if self.discount_type == "percent":
            value = f"{self.discount_value:g}%"
            return f"giảm {value}" + (f" (tối đa {money(self.max_discount)})" if self.max_discount else "")
        return f"giảm {money(self.discount_value)}"


def parse_vouchers(data: dict) -> tuple[Voucher, ...]:
    """Phần `data` của `GET /vouchers` (`{items: [...]}`) -> các voucher đang chạy. Mục sai dạng bị bỏ qua."""
    items = data.get("items")
    if not isinstance(items, list):
        raise ValueError("phản hồi /vouchers không có items")
    out = []
    for v in items:
        try:
            if v.get("isActive") is False:
                continue
            limit, used = v.get("usageLimit"), v.get("usedCount")
            remaining = max(0, int(limit) - int(used or 0)) if isinstance(limit, int) and limit > 0 else None
            out.append(Voucher(code=str(v["code"]).strip(), name=str(v.get("name") or "").strip(),
                               description=str(v.get("description") or "").strip(),
                               discount_type=str(v["discountType"]), discount_value=float(v["discountValue"]),
                               min_order_value=int(v.get("minOrderValue") or 0),
                               max_discount=int(v["maxDiscount"]) if v.get("maxDiscount") else None,
                               end_date=str(v.get("endDate") or ""), remaining=remaining))
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return tuple(out)


# ---------- bài chính sách ----------
@dataclass(frozen=True)
class PolicyPost:
    title: str
    text: str


class _TextExtractor(HTMLParser):
    """HTML của bài viết -> chữ thường: tiêu đề và đoạn văn thành dòng riêng, mục danh sách có gạch đầu dòng."""
    BLOCKS = {"p", "div", "br", "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr", "section", "blockquote"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        elif tag in self.BLOCKS:
            self.parts.append("\n- " if tag == "li" else "\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(content: str) -> str:
    parser = _TextExtractor()
    parser.feed(content or "")
    parser.close()
    lines = [re.sub(r"[ \t ]+", " ", line).strip() for line in html.unescape("".join(parser.parts)).splitlines()]
    return "\n".join(line for line in lines if line and line != "-")


def parse_policy(data: dict) -> PolicyPost:
    """Phần `data` của `GET /content/posts/:slug` (`{post: {...}}`) -> tiêu đề + nội dung chữ thường."""
    post = data.get("post") if isinstance(data.get("post"), dict) else data
    content = str(post.get("content") or "")
    text = html_to_text(content) if str(post.get("contentFormat") or "HTML").upper() == "HTML" else content.strip()
    if not text:
        raise ValueError("bài chính sách không có nội dung")
    return PolicyPost(title=str(post.get("title") or "Chính sách đổi trả").strip(), text=text)


@lru_cache
def voucher_source() -> ShopSettingsSource[tuple[Voucher, ...]]:
    url = get_settings().shop_api_url
    return ShopSettingsSource(lambda: fetch_from_bff(url, path="vouchers"), parse=parse_vouchers, label="danh sách voucher")


@lru_cache
def policy_source() -> ShopSettingsSource[PolicyPost]:
    url = get_settings().shop_api_url
    return ShopSettingsSource(lambda: fetch_from_bff(url, path=f"content/posts/{RETURN_POLICY_SLUG}"), parse=parse_policy,
                              label="chính sách đổi trả")


def vouchers() -> tuple[Voucher, ...] | None:
    """Voucher đang chạy; None = chưa đọc được (khác với `()` = cửa hàng hiện không có voucher nào)."""
    return voucher_source().get()


def return_policy() -> PolicyPost | None:
    return policy_source().get()


# ---------- câu trả lời dựng từ dữ liệu ----------
def _date(iso: str) -> str:
    try:
        return f"{datetime.fromisoformat(iso.replace('Z', '+00:00')).astimezone(get_settings().booking.tz):%d/%m/%Y}"
    except ValueError:
        return ""


def shipping_text(settings: ShopSettings | None) -> str | None:
    if settings is None:
        return None
    ship = settings.shipping
    inner = ", ".join(ship.inner_provinces[:1]) or "nội thành"
    inner_days = f", giao khoảng {ship.inner_days.label}" if ship.inner_days else ""
    far_days = f", giao khoảng {ship.nationwide_days.label}" if ship.nationwide_days else ""
    free = (f"**Miễn phí giao hàng** cho đơn từ {money(ship.free_shipping_threshold)}."
            if ship.free_shipping_threshold > 0 else "")
    return (f"Phí giao hàng của {settings.shop.name}: khu vực {inner} {money(ship.inner_hcm_fee)}{inner_days}; "
            f"các tỉnh / thành khác {money(ship.nationwide_fee)}{far_days}. {free}").strip()


def payment_text(settings: ShopSettings | None) -> str | None:
    if settings is None or not settings.payment_methods:
        return None
    names = [PAYMENT_LABELS.get(m, m) for m in settings.payment_methods]
    return f"{settings.shop.name} đang nhận thanh toán: " + "; ".join(names) + "."


# ---------- nút hành động ----------
# Dòng cuối của câu trả lời chỉ gồm liên kết Markdown "[Nhãn](href) [Nhãn](href)": giao diện chat vẽ thành hàng nút
# (Chỉ đường / Gọi / Email / Đặt lịch) thay cho URL thô dài. Mỗi liên kết một nút, biểu tượng chọn theo kiểu href.
BOOKING_PATH = "/appointments/new"
LINK = r"\[([^\]\n]+)\]\(([^)\s]+)\)"
ACTION_LINE = re.compile(r"(?:\n\n|^)((?:\[[^\]\n]+\]\([^)\s]+\)[ \t]*)+)$")


def action_line(links: list[tuple[str, str]]) -> str:
    """[(nhãn, href)] -> '[nhãn](href) [nhãn](href)'; trùng href thì giữ một."""
    seen: dict[str, str] = {}
    for label, href in links:
        seen.setdefault(href, label)
    return " ".join(f"[{label}]({href})" for href, label in seen.items())


def split_actions(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Tách dòng nút ở cuối câu trả lời: (phần chữ, [(nhãn, href)])."""
    m = ACTION_LINE.search(text)
    if not m:
        return text, []
    return text[:m.start()].rstrip(), re.findall(LINK, m.group(1))


def call_link(settings: ShopSettings) -> list[tuple[str, str]]:
    digits = re.sub(r"[^\d+]", "", settings.shop.hotline)
    return [(f"Gọi {settings.shop.hotline}", f"tel:{digits}")] if digits else []


def directions_link(settings: ShopSettings) -> list[tuple[str, str]]:
    return [("Chỉ đường", settings.shop.directions_url)] if settings.shop.address else []


def booking_link(settings: ShopSettings) -> list[tuple[str, str]]:
    """Nút đặt lịch: dịch vụ soi da đang nhận lịch thì mở sẵn dịch vụ đó; không có dịch vụ nào đang mở thì không có nút."""
    active = settings.booking.active_services
    if not active:
        return []
    soi_da = next((s for s in active if s.code == "soi_da"), None)
    if soi_da:
        return [("Đặt lịch soi da", f"{BOOKING_PATH}?service=soi_da")]
    return [("Đặt lịch tư vấn", BOOKING_PATH)]


def contact_text(settings: ShopSettings | None) -> str | None:
    if settings is None:
        return None
    shop = settings.shop
    parts = [f"Hotline: **{shop.hotline}**" if shop.hotline else "", f"email: {shop.email}" if shop.email else "",
             f"giờ mở cửa: {shop.opening_hours}" if shop.opening_hours else "", f"địa chỉ: {shop.address}" if shop.address else ""]
    parts = [p for p in parts if p]
    return f"Liên hệ {shop.name} — " + "; ".join(parts) + "." if parts else None


def contact_actions(settings: ShopSettings | None) -> str:
    """Dòng nút của câu trả lời liên hệ: gọi hotline, gửi email, chỉ đường; '' khi chưa đọc được cài đặt."""
    if settings is None:
        return ""
    mail = [("Gửi email", f"mailto:{settings.shop.email}")] if settings.shop.email else []
    return action_line(call_link(settings) + mail + directions_link(settings))


def topic_actions(topic: str) -> str:
    """Dòng nút đi kèm câu trả lời của chủ đề (chỉ chủ đề liên hệ có); '' khi không có."""
    return contact_actions(shop_settings.current()) if topic == "lien_he" else ""


def vouchers_text(items: tuple[Voucher, ...] | None, shop: str) -> str | None:
    if items is None:
        return None
    if not items:
        return (f"Hiện {shop} chưa có voucher / mã giảm giá nào đang chạy. Giá đang bán của từng sản phẩm đã gồm phần giảm giá "
                "(nếu có).")
    lines = []
    for v in items:
        cond = f" cho đơn từ {money(v.min_order_value)}" if v.min_order_value > 0 else ""
        until = f", hạn đến {_date(v.end_date)}" if _date(v.end_date) else ""
        left = f", còn {v.remaining} lượt" if v.remaining is not None else ""
        label = f" — {v.name}" if v.name else ""
        lines.append(f"- **{v.code}**{label}: {v.benefit}{cond}{until}{left}.")
    return (f"Voucher đang chạy ở {shop}:\n" + "\n".join(lines)
            + "\nLưu voucher vào ví ở trang Khuyến mãi (cần đăng nhập) rồi chọn khi thanh toán.")


def return_policy_text(post: PolicyPost | None) -> str | None:
    return f"**{post.title}**\n{post.text}" if post else None


def topic_text(topic: str) -> str | None:
    """Câu trả lời dựng từ dữ liệu thật cho một chủ đề trong `TOPICS`; None khi chưa đọc được dữ liệu của chủ đề đó."""
    settings = shop_settings.current()
    if topic == "giao_hang":
        return shipping_text(settings)
    if topic == "thanh_toan":
        return payment_text(settings)
    if topic == "lien_he":
        return contact_text(settings)
    if topic == "khuyen_mai":
        return vouchers_text(vouchers(), shop_settings.shop_name())
    if topic == "doi_tra":
        return return_policy_text(return_policy())
    raise ValueError(f"chủ đề không hợp lệ: {topic}")
