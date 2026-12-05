"""Cài đặt cửa hàng đọc từ BFF (`GET /shop`): giữ 5 phút, lỗi thì dùng bản đọc được gần nhất, chưa từng đọc được thì không
ghi nhớ lỗi; và những chỗ dùng cài đặt nói "chưa có thông tin" thay vì tự đặt ra số liệu. Không gọi mạng thật."""
from __future__ import annotations

import copy
from datetime import time

import httpx
import pytest
from tests.shop_sample import SAMPLE_POLICY, SAMPLE_SHOP, SAMPLE_VOUCHERS

from chatbot.core import shop_content, shop_settings


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class Fetch:
    """`fetch` giả: trả lần lượt các giá trị trong `answers`; phần tử là Exception thì ném ra."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), 0

    def __call__(self):
        self.calls += 1
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer


def renamed(name: str) -> dict:
    data = copy.deepcopy(SAMPLE_SHOP)
    data["shop"]["name"] = name
    return data


def test_parse_reads_every_group_of_the_public_shop_info():
    s = shop_settings.parse(SAMPLE_SHOP)
    assert (s.shop.name, s.shop.hotline, s.shop.website_url) == ("LuxBerry Beauty", "19006750", "http://localhost:3000")
    assert (s.booking.open_at, s.booking.close_at, s.booking.slot_minutes, s.booking.consultants) == (time(9), time(20), 30, 2)
    assert (s.booking.lead_minutes, s.booking.max_days_ahead, s.booking.max_active_per_customer) == (120, 14, 2)
    assert s.shipping.free_shipping_threshold == 500000
    assert s.shop.location == "LuxBerry Beauty — 225 Đường Phạm Văn Chiêu, An Hội Tây, Hồ Chí Minh, Vietnam"


def test_parse_reads_services_delivery_days_and_payment_methods():
    s = shop_settings.parse(SAMPLE_SHOP)
    assert [(v.code, v.minutes) for v in s.booking.active_services] == [("soi_da", 30), ("tu_van_routine", 45)]
    assert s.booking.service("tu_van_routine").prepare[0].startswith("Nghĩ trước mục tiêu")
    assert s.shipping.inner_days.label == "1–2 ngày" and s.shipping.nationwide_days.label == "3–5 ngày"
    assert s.shipping.inner_provinces[0] == "Hồ Chí Minh" and s.payment_methods == ("cod", "sepay")


def test_groups_added_later_may_be_missing_without_losing_the_whole_settings():
    old = copy.deepcopy(SAMPLE_SHOP)
    del old["booking"]["services"], old["shipping"]["innerDays"], old["payment"]
    old["shipping"]["nationwideDays"] = {"min": 5, "max": 3}                  # sai: bỏ, không đoán
    s = shop_settings.parse(old)
    assert s.booking.services == () and s.shipping.inner_days is None and s.shipping.nationwide_days is None
    assert s.payment_methods == ()
    mixed = copy.deepcopy(SAMPLE_SHOP)
    mixed["booking"]["services"] = [{"code": "x"}, {"code": "tam_dung", "name": "Tạm dừng", "minutes": 20, "active": False},
                                    *SAMPLE_SHOP["booking"]["services"]]
    rules = shop_settings.parse(mixed).booking
    assert [v.code for v in rules.services] == ["tam_dung", "soi_da", "tu_van_routine"]          # mục sai dạng bị bỏ
    assert [v.code for v in rules.active_services] == ["soi_da", "tu_van_routine"] and rules.service("tam_dung").name == "Tạm dừng"


def test_service_helpers_read_the_current_settings(monkeypatch):
    assert shop_settings.find_service("soi_da").minutes == 30 and shop_settings.find_service("khong_co") is None
    assert shop_settings.services_line() == "soi_da = Soi da & tư vấn chăm sóc da 1:1 (30 phút); tu_van_routine = Tư vấn routine & sản phẩm cá nhân hoá (45 phút)"
    monkeypatch.setattr(shop_settings, "current", lambda: None)
    assert shop_settings.booking_services() == () and shop_settings.find_service("soi_da") is None


def test_parse_rejects_incomplete_data_instead_of_guessing():
    broken = copy.deepcopy(SAMPLE_SHOP)
    del broken["booking"]["open"]
    with pytest.raises(ValueError):
        shop_settings.parse(broken)
    bad_hours = copy.deepcopy(SAMPLE_SHOP)
    bad_hours["booking"].update(open="20:00", close="09:00")
    with pytest.raises(ValueError):
        shop_settings.parse(bad_hours)


def test_directions_fall_back_to_a_search_on_the_configured_name_and_address():
    data = copy.deepcopy(SAMPLE_SHOP)
    data["shop"]["mapsUrl"] = ""
    url = shop_settings.parse(data).shop.directions_url
    assert url.startswith("https://www.google.com/maps/search/?api=1&query=") and "LuxBerry" in url


def test_a_fresh_copy_is_kept_for_five_minutes_then_read_again():
    clock, fetch = Clock(), Fetch(renamed("A"), renamed("B"))
    source = shop_settings.ShopSettingsSource(fetch, clock=clock)
    assert source.get().shop.name == "A" and source.get().shop.name == "A" and fetch.calls == 1
    clock.now += shop_settings.TTL_SECONDS - 1
    assert source.get().shop.name == "A" and fetch.calls == 1
    clock.now += 2
    assert source.get().shop.name == "B" and fetch.calls == 2


def test_an_error_keeps_the_last_good_copy_and_waits_before_asking_again():
    clock, fetch = Clock(), Fetch(renamed("A"), httpx.ConnectError("bff tắt"), httpx.ConnectError("bff tắt"), renamed("C"))
    source = shop_settings.ShopSettingsSource(fetch, clock=clock)
    assert source.get().shop.name == "A"
    clock.now += shop_settings.TTL_SECONDS + 1
    assert source.get().shop.name == "A" and fetch.calls == 2           # lỗi -> dùng bản gần nhất
    assert source.get().shop.name == "A" and fetch.calls == 2           # không hỏi lại ngay ở mỗi lượt
    clock.now += shop_settings.RETRY_SECONDS + 1
    assert source.get().shop.name == "A" and fetch.calls == 3           # vẫn lỗi
    clock.now += shop_settings.RETRY_SECONDS + 1
    assert source.get().shop.name == "C" and fetch.calls == 4


def test_an_error_before_any_success_is_not_remembered():
    clock, fetch = Clock(), Fetch(httpx.ConnectError("bff tắt"), ValueError("thiếu trường"), renamed("A"))
    source = shop_settings.ShopSettingsSource(fetch, clock=clock)
    assert source.get() is None and source.get() is None and fetch.calls == 2     # mỗi lần dùng đều hỏi lại, không chờ
    assert source.get().shop.name == "A" and fetch.calls == 3


def test_fetch_reads_the_data_envelope_of_the_bff():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, json={"success": True, "message": "ok", "data": SAMPLE_SHOP})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert shop_settings.fetch_from_bff("http://bff:3300/api/v1/", client=client) == SAMPLE_SHOP
    assert seen == ["http://bff:3300/api/v1/shop"]

    def failing(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"success": False, "message": "lỗi", "data": None})

    with httpx.Client(transport=httpx.MockTransport(failing)) as client, pytest.raises(ValueError):
        shop_settings.fetch_from_bff("http://bff:3300/api/v1", client=client)


def test_the_default_url_is_the_bff_on_the_shared_docker_network():
    from chatbot.core.config import Settings
    assert Settings(_env_file=None).shop_api_url == "http://bff:3300/api/v1"


def test_without_settings_the_shop_is_called_generically_and_the_card_does_not_invent_a_duration(monkeypatch):
    from chatbot.agent.middleware.confirmation import describe_action

    call = {"name": "book_consultation", "args": {"service_code": "soi_da", "start": "2026-12-02T11:00+07:00"}}
    assert "11:00–11:30" in describe_action(call) and "Soi da & tư vấn chăm sóc da 1:1" in describe_action(call)
    monkeypatch.setattr(shop_settings, "current", lambda: None)
    card = describe_action(call)
    assert "11:00" in card and "11:30" not in card and shop_settings.NO_INFO in card
    assert shop_settings.shop_name() == "cửa hàng"


def test_the_source_can_hold_other_bff_data_with_its_own_parser():
    source = shop_settings.ShopSettingsSource(lambda: SAMPLE_VOUCHERS, parse=shop_content.parse_vouchers)
    assert [v.code for v in source.get()] == ["LUX10", "FREESHIP30"]
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        return httpx.Response(200, json={"success": True, "data": SAMPLE_POLICY})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert shop_settings.fetch_from_bff("http://bff:3300/api/v1", path="content/posts/chinh-sach-doi-tra", client=client)
    assert seen == ["/api/v1/content/posts/chinh-sach-doi-tra"]


def test_without_settings_the_prompt_and_canned_replies_say_there_is_no_information(monkeypatch):
    from chatbot.agent.middleware.policy_guard import _address_reply
    from chatbot.agent.prompts import base_system_prompt, booking_rules

    monkeypatch.setattr(shop_settings, "current", lambda: None)
    rules = booking_rules()
    assert "chưa đọc được" in rules.lower() and "09:00" not in rules and "30 phút" not in rules
    assert "19006750" not in _address_reply() and "Phạm Văn Chiêu" not in _address_reply()
    assert "LuxBerry Beauty" not in base_system_prompt()


def test_with_settings_the_prompt_uses_the_configured_values():
    from chatbot.agent.middleware.policy_guard import _address_reply
    from chatbot.agent.prompts import base_system_prompt, booking_rules

    rules = booking_rules()
    assert "09:00–20:00" in rules and "225 Đường Phạm Văn Chiêu" in rules and "trước ít nhất 2 giờ" in rules
    assert "soi_da = Soi da & tư vấn chăm sóc da 1:1 (30 phút)" in rules and "tu_van_routine" in rules and "Chuẩn bị:" in rules
    assert "225 Đường Phạm Văn Chiêu" in _address_reply() and "LuxBerry Beauty" in base_system_prompt()


@pytest.mark.parametrize("available", [True, False])
def test_every_canned_policy_reply_has_the_shop_name_filled_in(monkeypatch, available):
    from chatbot.agent.middleware import policy_guard

    if not available:
        monkeypatch.setattr(shop_settings, "current", lambda: None)
    texts = [policy_guard.order_note(), policy_guard.ops_reply()]
    for _group, _pattern, reply, note, _said in policy_guard.TOPICS:
        texts += [reply(), note()]
    name = "LuxBerry Beauty" if available else "cửa hàng"
    assert all("{shop}" not in t for t in texts)
    assert name in policy_guard.ops_reply() and name in policy_guard.order_note()


def test_address_reply_ends_with_a_button_line_instead_of_a_raw_map_url():
    from chatbot.agent.middleware.policy_guard import _address_reply
    from chatbot.core import shop_content

    text, links = shop_content.split_actions(_address_reply())
    assert "225 Đường Phạm Văn Chiêu" in text and "http" not in text and "đăng nhập rồi nhắn" not in text
    labels = [label for label, _ in links]
    assert labels == ["Chỉ đường", "Gọi 19006750", "Đặt lịch soi da"]
    assert links[1][1] == "tel:19006750" and links[2][1] == "/appointments/new?service=soi_da"


def test_contact_reply_carries_call_email_and_directions_buttons_after_the_follow_up_question():
    from chatbot.agent.middleware.policy_guard import _TAIL, CONTACT, TOPICS

    reply = next(t for t in TOPICS if t[0] == CONTACT)[2]()
    text, _, buttons = reply.rpartition("\n\n")
    assert text.endswith(_TAIL) and buttons.startswith("[Gọi 19006750](tel:19006750) [Gửi email](mailto:")
    assert "[Chỉ đường](" in buttons


def test_asking_address_and_contact_together_says_the_address_once_and_merges_the_buttons():
    from chatbot.agent.middleware.policy_guard import _TAIL, combine_replies, policy_topics
    from chatbot.core import shop_content

    answer = combine_replies(policy_topics("dia chi cua hang va hotline", logged_in=False))
    text, links = shop_content.split_actions(answer)
    assert text.count("225 Đường Phạm Văn Chiêu") == 1 and text.count(_TAIL.strip()) == 1
    hrefs = [href for _, href in links]
    assert len(hrefs) == len(set(hrefs)) and "/appointments/new?service=soi_da" in hrefs and "tel:19006750" in hrefs


def test_no_booking_button_when_no_service_is_open(monkeypatch):
    import dataclasses

    from chatbot.core import shop_content

    s = shop_settings.current()
    closed = dataclasses.replace(s, booking=dataclasses.replace(s.booking, services=()))
    assert shop_content.booking_link(closed) == []
