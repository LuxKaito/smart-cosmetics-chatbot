"""Hàm dùng chung của nhiều middleware: chuẩn hoá chữ, đọc ràng buộc giá trong câu khách, ToolMessage của lượt hiện tại,
phát sự kiện ra luồng stream."""
import re
import time
import unicodedata
from contextlib import contextmanager

from langgraph.config import get_stream_writer


def emit(event: dict) -> None:
    """Đẩy một sự kiện ra luồng `custom` của LangGraph; API đọc luồng này để báo cho giao diện (tầng nào trả lời, Evaluator
    chấm gì). Không có ai đang nghe (`invoke`, CLI, test) thì bỏ qua — không bao giờ làm hỏng lượt chạy."""
    try:
        get_stream_writer()(event)
    except Exception:
        pass


@contextmanager
def stage(name: str):
    """Báo giao diện một giai đoạn đang chạy (`status: start`) và khi xong (`status: end`, kèm `ms`)."""
    started = time.perf_counter()
    emit({"type": "stage", "name": name, "status": "start"})
    try:
        yield
    finally:
        emit({"type": "stage", "name": name, "status": "end", "ms": int((time.perf_counter() - started) * 1000)})


def _norm(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn").lower()


MONEY = r"(\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)\s*(k|nghìn|ngàn|triệu|tr|đ|₫|vnđ|vnd)?"
_MAX = re.compile(r"(dưới|không quá|tối đa|<=|<|trong khoảng|tầm|khoảng|ngân sách(?: mỗi món)?)\s*" + MONEY, re.IGNORECASE)
_MIN = re.compile(r"(trên|>=|>|ít nhất)\s*" + MONEY, re.IGNORECASE)
# Số KHÔNG phải tiền: theo sau là đơn vị khác ("30ml", "30 tuổi", "3 món", "4.5 sao") hoặc đứng sau chỉ số ("SPF trên 50",
# "đánh giá trên 4.5"). Số trần không đơn vị vẫn là tiền: "dưới 300" = 300.000đ.
_NOT_MONEY_UNIT = re.compile(r"\s*(ml|l|lít|g|gr|gram|kg|mg|oz|cm|mm|tuổi|năm|tháng|tuần|ngày|giờ|phút|lần|món|bước|miếng|"
                             r"cái|cây|thỏi|chai|hũ|tuýp|lọ|hộp|gói|viên|sao|điểm|%|spf|pa\b|người|khách|màu|tông|size)(?![a-zà-ỹ])",
                             re.IGNORECASE)
_NOT_MONEY_BEFORE = re.compile(r"(spf|pa|đánh giá|rating|điểm|sao|uv|ph)\s*[:]?\s*$", re.IGNORECASE)


def _money_matches(pattern: re.Pattern, text: str):
    """Các lần khớp `pattern` mà số đúng là tiền (bỏ số có đơn vị khác hoặc đứng sau chỉ số SPF / đánh giá)."""
    for m in pattern.finditer(text):
        if not m.group(3) and _NOT_MONEY_UNIT.match(text, m.end()):
            continue
        if _NOT_MONEY_BEFORE.search(text[max(0, m.start() - 14):m.start()]):
            continue
        yield m

def _to_vnd(num: str, unit: str | None) -> int | None:
    unit = (unit or "").lower()
    try:
        if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", num):      # 300.000 / 1,294,000
            v = float(re.sub(r"[.,]", "", num))
        else:
            v = float(num.replace(",", "."))
    except ValueError:
        return None
    if unit in ("k", "nghìn", "ngàn"):
        v *= 1_000
    elif unit in ("triệu", "tr"):
        v *= 1_000_000
    elif v < 1000:                                          # "dưới 300" -> 300k
        v *= 1_000
    return int(v)


_AMOUNT = re.compile(r"(\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)\s*(k|nghìn|ngàn|nghin|ngan|triệu|trieu|tr|đ|₫|vnđ|vnd)(?![a-zà-ỹ])",
                     re.IGNORECASE)


def money_amounts(text: str) -> set[int]:
    """Mọi số tiền khách viết kèm đơn vị ("300k", "1,5 triệu", "250.000đ", gõ không dấu cũng nhận) -> VNĐ."""
    unit = {"nghin": "nghìn", "ngan": "ngàn", "trieu": "triệu"}
    return {v for m in _AMOUNT.finditer(text) if (v := _to_vnd(m.group(1), unit.get(m.group(2).lower(), m.group(2))))}


def parse_price_constraints(text: str) -> dict:
    """'dưới 300k' -> {'max_price': 300000}; 'trên 1 triệu' -> {'min_price': 1000000}; 'giá rẻ' -> {'price_segment': 'Giá rẻ'}."""
    out = {}
    if (m := next(_money_matches(_MAX, text), None)) and (v := _to_vnd(m.group(2), m.group(3))):
        out["max_price"] = v
    if (m := next(_money_matches(_MIN, text), None)) and (v := _to_vnd(m.group(2), m.group(3))):
        out["min_price"] = v
    if not out:
        low = text.lower()
        for kw, seg in (("giá rẻ", "Giá rẻ"), ("bình dân", "Giá rẻ"), ("tầm trung", "Tầm trung"), ("cao cấp", "Giá cao"), ("giá cao", "Giá cao")):
            if kw in low:
                out["price_segment"] = seg
                break
    return out


def _turn_tool_messages(messages) -> list:
    """Các ToolMessage SAU tin nhắn người dùng cuối cùng (= tool đã chạy trong lượt này)."""
    out = []
    for m in reversed(messages):
        if m.type == "human":
            break
        if m.type == "tool":
            out.append(m)
    return out


def _any_tool_called_this_turn(messages) -> bool:
    return bool(_turn_tool_messages(messages))


# Khách hỏi về lịch tư vấn tại cửa hàng (câu đã chuẩn hoá bằng _norm): bộ chặn tầng 2 và lời nhắc cho khách vãng lai cùng dùng
GUEST_BOOKING = re.compile(r"(dat|doi|huy|xem|kiem tra)\s+(lich|hen)|lich hen|hen lich|(lich|buoi|hen) (tu van|soi da)")

