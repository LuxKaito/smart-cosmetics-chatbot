"""Xác nhận của khách trước khi ghi (human-in-the-loop): thẻ xác nhận cho tool đặt / đổi / huỷ lịch và cách đọc câu
trả lời của khách khi thẻ đang chờ."""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import timedelta

from langchain.agents.middleware import HumanInTheLoopMiddleware

from chatbot.agent.middleware._shared import _norm
from chatbot.agent.tools.booking import WRITE_TOOLS
from chatbot.booking.views import format_when, local
from chatbot.core import shop_settings


def _when(start: str, service_code: str) -> str:
    """'Thứ Ba, 06/10/2026 · 14:00–14:30' theo thời lượng của dịch vụ trong Cài đặt; chưa biết thời lượng (chưa đọc được cài
    đặt, mã lạ) thì chỉ nêu giờ bắt đầu — không tự đặt ra giờ kết thúc."""
    try:
        dt = local(start)
    except ValueError:
        return start
    service = shop_settings.find_service(service_code)
    if service is None:
        return format_when(dt, dt).rsplit("–", 1)[0]
    return format_when(dt, dt + timedelta(minutes=service.minutes))


def describe_action(tool_call, state=None, runtime=None) -> str:
    """Nội dung thẻ xác nhận hiện cho KHÁCH (không phải cho nhân viên) — dựng từ đúng tham số sắp được thực thi."""
    a, name = tool_call["args"], tool_call["name"]
    settings = shop_settings.current()             # chưa đọc được cài đặt: địa điểm "chưa có thông tin"
    if name == "book_consultation":
        svc = shop_settings.find_service(a.get("service_code", ""))
        return ("**Bạn xác nhận đặt lịch này nhé?**\n"
                f"- Dịch vụ: {svc.name if svc else a.get('service_code')}\n"
                f"- Thời gian: {_when(a.get('start', ''), a.get('service_code', ''))}\n"
                f"- Địa điểm: {settings.shop.location if settings else shop_settings.NO_INFO}\n"
                + (f"- Ghi chú: {a['note']}\n" if a.get("note") else "")
                + "\nTrả lời **\"xác nhận\"** để đặt, hoặc cho mình biết nếu bạn muốn đổi giờ.")
    if name == "reschedule_my_consultation":
        return (f"**Bạn xác nhận đổi lịch {a.get('appointment_id', '')} sang giờ mới nhé?**\n"
                f"- Giờ mới bắt đầu: {_when(a.get('new_start', ''), '').split('–')[0]}\n\n"
                "Trả lời **\"xác nhận\"** để đổi, hoặc cho mình biết nếu bạn muốn giữ lịch cũ.")
    return (f"**Bạn chắc chắn muốn huỷ lịch hẹn {a.get('appointment_id', '')} chứ?**\n"
            + (f"- Lý do: {a['reason']}\n" if (a.get("reason") or "").strip() else "")
            + "\nTrả lời **\"xác nhận\"** để huỷ, hoặc \"không\" để giữ lịch.")


def make_confirmation_middleware() -> HumanInTheLoopMiddleware:
    """Tool ghi dừng lại chờ khách: approve = thực thi, reject = không thực thi và trả ý khách về cho model.
    Cần checkpointer (trạng thái tạm dừng được lưu theo thread_id) — xem chatbot/db/checkpointer.py."""
    return HumanInTheLoopMiddleware(
        interrupt_on={name: {"allowed_decisions": ["approve", "reject"], "description": describe_action} for name in WRITE_TOOLS},
        description_prefix="Cần khách xác nhận")


# Câu đồng ý được so trên chữ CÒN DẤU: "đúng" (đồng ý) và "đừng" / "dừng" (từ chối) chỉ khác nhau ở dấu, bỏ dấu là thành một chữ.
# Mỗi từ nhận hai cách gõ: đủ dấu đúng chính tả, hoặc không dấu nếu dạng không dấu đó không đọc ra được từ nào khác.
# Từ gõ sai dấu là một từ khác nên không khớp và thành reject.
_AGREE = ("xác nhận", "đồng ý", "ok", "oke", "okay", "okie", "được", "đúng", "chốt", "đặt", "có", "ừ", "ừm", "uh", "uhm",
          "vâng", "dạ", "yes", "y", "chắc chắn",
          "đúng rồi", "được rồi", "ok rồi", "oke rồi")       # "rồi" chỉ đi với các từ này: "đặt rồi" / "có rồi" nghĩa là "đã đặt" / "đã có"
# Tiếng thưa lễ phép đứng trước câu đồng ý ("dạ xác nhận", "vâng, được ạ").
_LEADS = ("dạ", "vâng")
# Từ đệm cuối câu và từ gọi người nghe. Không có "mình": đó là mở đầu của một câu khác ("dạ mình muốn đổi giờ").
_PARTICLES = ("nhé", "nha", "ạ", "đi", "luôn", "bạn", "shop", "em")
# Không dấu thì đọc được thành từ khác — phải gõ đủ dấu mới tính là đồng ý:
#   dung = đúng / đừng / dừng / dùng        co   = có / cô / cỡ / cố          da    = dạ / đã / đá
#   dat  = đặt / đắt / đạt                  vang = vâng / vàng / vắng        u, um = ừ, ừm / ứ (không chịu)
_NEEDS_ACCENTS = {"đúng", "có", "dạ", "đặt", "vâng", "ừ", "ừm"}
# Động từ đặt lịch: trước thẻ HUỶ, "đặt" / "chốt" có thể là "cứ giữ lịch đã đặt", nên thẻ huỷ chỉ nhận câu đồng ý chung.
_BOOKING_VERBS = {"đặt", "chốt"}
_CANCEL_TOOLS = {"cancel_my_consultation"}


def _spellings(word: str) -> str:
    plain = _norm(word)
    return word if plain == word or word in _NEEDS_ACCENTS else f"(?:{word}|{plain})"


def _phrase(phrase: str) -> str:
    return " ".join(_spellings(word) for word in phrase.split())


def _yes_pattern(heads) -> re.Pattern:
    lead, head, tail = ("|".join(_phrase(x) for x in group) for group in (_LEADS, heads, _PARTICLES))
    return re.compile(rf"^(?:(?:{lead}),? )?(?:{head})(?: (?:{tail}))*[.! ]*$")


YES = _yes_pattern(_AGREE)
YES_TO_CANCEL = _yes_pattern(h for h in _AGREE if h not in _BOOKING_VERBS)


def decision_from_reply(text: str, actions: tuple[str, ...] = ()) -> dict:
    """Câu trả lời của khách khi đang có thẻ xác nhận -> quyết định cho HITL. Chỉ câu đồng ý NGẮN, rõ mới là approve;
    mọi câu khác (đổi giờ, hỏi thêm, từ chối) = reject kèm nguyên văn để model xử lý tiếp — thà hỏi lại còn hơn đặt nhầm.
    `actions`: tên các tool đang chờ trên thẻ; có thao tác huỷ thì "đặt" / "chốt" không được tính là đồng ý."""
    reply = " ".join(unicodedata.normalize("NFC", text).lower().split())
    pattern = YES_TO_CANCEL if _CANCEL_TOOLS & set(actions) else YES
    if pattern.match(reply):
        return {"type": "approve"}
    return {"type": "reject", "message": ("Khách CHƯA xác nhận nên thao tác KHÔNG được thực hiện. Khách vừa nói: "
                                          f"{json.dumps(text, ensure_ascii=False)}. Làm theo ý khách (đổi giờ thì tìm khung giờ "
                                          "khác; không muốn nữa thì dừng và xác nhận là chưa có gì thay đổi).")}
