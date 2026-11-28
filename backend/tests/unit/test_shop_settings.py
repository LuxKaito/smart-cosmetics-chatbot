"""Cài đặt cửa hàng đọc từ BFF (`GET /shop`): giữ 5 phút, lỗi thì dùng bản đọc được gần nhất, chưa từng đọc được thì không
ghi nhớ lỗi; và những chỗ dùng cài đặt nói "chưa có thông tin" thay vì tự đặt ra số liệu. Không gọi mạng thật."""
from __future__ import annotations

import copy
from datetime import datetime, time

import httpx
import pytest
from tests.shop_sample import SAMPLE_SHOP

from chatbot.booking.service import BookingError, BookingService
from chatbot.core import shop_settings
from chatbot.core.config import get_settings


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


def test_without_settings_booking_refuses_clearly_and_reads_still_work(monkeypatch):
    monkeypatch.setattr(shop_settings, "current", lambda: None)
    svc = BookingService(get_settings().booking, now_fn=lambda: datetime(2026, 11, 29, 10, 0, tzinfo=get_settings().booking.tz))
    with pytest.raises(BookingError) as caught:
        svc.find_slots("soi_da", "2026-11-30")
    assert caught.value.code == "SETTINGS_UNAVAILABLE" and "chưa" in caught.value.message
    with pytest.raises(BookingError, match="chưa"):
        svc.book("KH0001", "soi_da", "2026-11-30T10:00")
    assert shop_settings.shop_name() == "cửa hàng"


def test_without_settings_the_prompt_and_canned_replies_say_there_is_no_information(monkeypatch):
    from chatbot.agent.middleware.policy_guard import _address_reply
    from chatbot.agent.prompts import base_system_prompt, booking_rules

    monkeypatch.setattr(shop_settings, "current", lambda: None)
    rules = booking_rules()
    assert "chưa đọc được" in rules.lower() and "09:00" not in rules
    assert "19006750" not in _address_reply() and "Phạm Văn Chiêu" not in _address_reply()
    assert "LuxBerry Beauty" not in base_system_prompt()


def test_with_settings_the_prompt_uses_the_configured_values():
    from chatbot.agent.middleware.policy_guard import _address_reply
    from chatbot.agent.prompts import base_system_prompt, booking_rules

    rules = booking_rules()
    assert "09:00–20:00" in rules and "225 Đường Phạm Văn Chiêu" in rules and "trước ít nhất 2 giờ" in rules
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
