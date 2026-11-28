"""Câu khách gõ khi thẻ xác nhận đang chờ: chỉ câu đồng ý ngắn, rõ mới là approve; còn lại là reject kèm nguyên văn.
Tiếng Việt bỏ dấu thì "đúng" (đồng ý) và "đừng" / "dừng" (từ chối) thành cùng một chữ, nên quyết định phải dựa trên chữ còn dấu."""
import unicodedata

import pytest

from chatbot.agent.middleware.confirmation import decision_from_reply
from chatbot.chat.service import pending_tools, reject_decision

APPROVE = [
    "xác nhận", "Xác nhận", "XÁC NHẬN", "xac nhan", "xác nhan", "xác nhận nhé", "xac nhan nha", "  xác   nhận  ", "xác nhận!",
    "Đồng ý", "dong y", "đồng ý ạ",
    "ok", "OK", "oke nhé", "ok nhe", "okay", "okie ạ", "ok shop", "ok rồi", "ok luôn",
    "được", "duoc", "được rồi", "duoc roi", "được ạ",
    "đúng", "Đúng rồi", "đúng rồi nhé", "đúng rồi em",
    "chốt", "chot luon",
    "đặt", "đặt luôn", "đặt đi", "đặt nhé",
    "có", "có ạ", "ừ", "ừm", "uh", "uhm", "vâng", "vâng ạ", "dạ", "dạ vâng", "dạ xác nhận", "dạ, được ạ", "vâng, đồng ý",
    "yes", "y", "chắc chắn", "chac chan",
    unicodedata.normalize("NFD", "xác nhận"),                # bàn phím gõ dấu rời
]

REJECT = [
    # từ chối trùng mặt chữ với "đúng" khi bỏ dấu
    "Đừng", "đừng", "ĐỪNG", "đừng nhé", "Đừng nha!", "đừng ạ", "đừng bạn", "Đừng em", "đừng đi", "đừng đặt",
    "Dừng", "dừng nhé", "Dừng lại", "dùng", unicodedata.normalize("NFD", "đừng"),
    # gõ không dấu mà đọc được thành từ khác
    "dung", "dung roi", "dung nhe", "co", "da", "dat", "dat luon", "vang", "u", "um",
    # cùng mặt chữ nhưng dấu khác = từ khác
    "cỡ", "cô", "cố", "đã", "đá", "đắt", "đắt luôn", "đạt", "vàng", "vắng", "ứ", "ý", "dược", "xác nhân", "chót",
    # từ chối / chần chừ
    "không", "khong", "ko", "k", "no", "khoan", "khoan đã", "thôi", "chưa", "huỷ", "hủy", "không được", "chưa chắc chắn",
    # có chữ đồng ý nhưng không phải lời đồng ý
    "ok đừng", "ok nhưng đổi sang thứ 7", "được không", "được không?", "đặt rồi", "có rồi", "dạ mình", "dạ không", "dạ đừng",
    "đổi sang 3 giờ chiều được không", "để mình nghĩ thêm", "xác nhận giúp mình giờ khác",
    "", "   ", "?",
]


@pytest.mark.parametrize("text", APPROVE)
def test_a_short_clear_yes_approves(text):
    assert decision_from_reply(text) == {"type": "approve"}


@pytest.mark.parametrize("text", REJECT)
def test_everything_else_rejects_and_carries_the_customers_words(text):
    decision = decision_from_reply(text)
    assert decision["type"] == "reject"
    assert "CHƯA xác nhận" in decision["message"] and text.replace('"', '\\"') in decision["message"]


def test_the_table_covers_both_outcomes_widely():
    assert len(APPROVE) >= 25 and len(REJECT) >= 25
    assert not set(APPROVE) & set(REJECT)


@pytest.mark.parametrize("text, actions, kind", [
    ("đặt", ("cancel_my_consultation",), "reject"),          # trước thẻ huỷ, "đặt" có thể là "cứ giữ lịch đã đặt"
    ("đặt luôn", ("cancel_my_consultation",), "reject"),
    ("chốt", ("cancel_my_consultation",), "reject"),
    ("chot nhe", ("cancel_my_consultation",), "reject"),
    ("xác nhận", ("cancel_my_consultation",), "approve"),
    ("có", ("cancel_my_consultation",), "approve"),
    ("ok", ("cancel_my_consultation",), "approve"),
    ("Đừng", ("cancel_my_consultation",), "reject"),
    ("đặt luôn", ("reschedule_my_consultation",), "approve"),
    ("chốt", ("book_consultation",), "approve"),
    ("đặt", ("book_consultation", "cancel_my_consultation"), "reject"),
])
def test_booking_verbs_do_not_approve_a_cancellation(text, actions, kind):
    assert decision_from_reply(text, actions)["type"] == kind


def test_pending_tools_lists_every_action_waiting_on_the_card():
    class Interrupt:
        def __init__(self, *names):
            self.value = {"action_requests": [{"name": n, "args": {}} for n in names]}

    assert pending_tools([Interrupt("book_consultation"), Interrupt("cancel_my_consultation")]) == (
        "book_consultation", "cancel_my_consultation")
    assert pending_tools([]) == ()


def test_the_reject_button_never_approves_whatever_the_note_says():
    for note in (None, "", "xác nhận", "ok", "Đừng", "đổi sang chiều thứ Sáu nhé"):
        assert reject_decision(note)["type"] == "reject"
