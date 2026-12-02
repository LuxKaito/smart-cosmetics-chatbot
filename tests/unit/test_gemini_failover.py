"""Middleware `gemini_failover` của Advisor: lỗi key -> key khác cùng model; Google quá tải -> model dự phòng. 0 request Gemini."""
from types import SimpleNamespace

import pytest

from chatbot.agent.middleware.gemini_failover import make_gemini_failover
from chatbot.llm.key_pool import KeyPool

BUSY = "503 UNAVAILABLE. This model is currently experiencing high demand"


class _Request:
    def override(self, **changes):
        return SimpleNamespace(**changes)


def _run(pool, models, fail):
    """Chạy middleware với handler giả: `fail(model, key)` trả lỗi cần ném hoặc None (= thành công). Trả (kết quả, các lần thử)."""
    tried = []

    def handler(request):
        model, key = request.model
        tried.append((model, key))
        error = fail(model, key)
        if error:
            raise RuntimeError(error)
        return f"{model}/{key}"

    middleware = make_gemini_failover(lambda _model: pool, models, lambda name, key: (name, key))
    return middleware.wrap_model_call(_Request(), handler), tried


def test_key_errors_move_to_the_next_key_of_the_same_model():
    out, tried = _run(KeyPool(["k1", "k2", "k3"]), ["main", "backup"],
                      lambda m, k: {"k1": "429 RESOURCE_EXHAUSTED", "k2": "403 PERMISSION_DENIED"}.get(k))
    assert out == "main/k3" and tried == [("main", "k1"), ("main", "k2"), ("main", "k3")]


def test_google_overload_switches_to_the_backup_model_without_trying_other_keys():
    out, tried = _run(KeyPool(["k1", "k2", "k3"]), ["main", "backup"], lambda m, k: BUSY if m == "main" else None)
    assert out.startswith("backup/") and [t for t in tried if t[0] == "main"] == [("main", "k1")]


def test_a_gateway_call_past_its_deadline_moves_to_the_backup_model():
    models = ["beeknoee:bee-tok/gemini-3.5-flash-lite", "beeknoee:bee-tok/claude-haiku-5-5", "gemini-3.5-flash-lite"]
    out, tried = _run(KeyPool(["k1"]), models, lambda m, k: "Request timed out." if m == models[0] else None)
    assert out == f"{models[1]}/k1" and [t[0] for t in tried] == models[:2]


def test_request_errors_are_raised_at_once():
    with pytest.raises(RuntimeError, match="INVALID_ARGUMENT"):
        _run(KeyPool(["k1", "k2"]), ["main", "backup"], lambda m, k: "400 INVALID_ARGUMENT: bad schema")


def test_when_every_model_is_down_the_last_error_is_raised():
    with pytest.raises(RuntimeError, match="503"):
        _run(KeyPool(["k1"]), ["main", "backup"], lambda m, k: BUSY)


def test_no_key_left_is_reported_as_a_quota_error():
    from chatbot.llm.key_pool import KeysExhausted, is_quota_error

    pool = KeyPool(["k1"])
    pool._denied.add(0)                       # key duy nhất đã bị loại -> không còn key nào để thử
    with pytest.raises(KeysExhausted) as err:
        _run(pool, ["main"], lambda m, k: None)
    assert is_quota_error(err.value)          # bộ đánh giá dừng chờ hạn mức làm mới thay vì ghi câu "LỖI"


def test_an_overloaded_model_is_skipped_for_a_while_then_tried_again(monkeypatch):
    from chatbot.agent.middleware import gemini_failover as module

    now = [100.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: now[0])
    tried, busy = [], {"main": True}

    def handler(request):
        model, key = request.model
        tried.append(model)
        if busy.get(model):
            raise RuntimeError(BUSY)
        return model

    pool = KeyPool(["k1"])
    middleware = make_gemini_failover(lambda _model: pool, ["main", "backup"], lambda name, key: (name, key), overload_pause=60)
    assert middleware.wrap_model_call(_Request(), handler) == "backup" and tried == ["main", "backup"]
    tried.clear()
    assert middleware.wrap_model_call(_Request(), handler) == "backup" and tried == ["backup"]     # không chờ model chính lỗi lại
    now[0] += 61
    busy["main"] = False
    tried.clear()
    assert middleware.wrap_model_call(_Request(), handler) == "main" and tried == ["main"]         # hết nghỉ: quay về model chính


def test_a_daily_quota_error_is_not_mistaken_for_a_rejected_key():
    """Thông báo 429 của Google có chữ "billing"; coi nó là key hỏng thì `check-keys --prune` xoá nhầm key còn dùng được."""
    from chatbot.llm.key_pool import is_denied_error, is_quota_error

    quota = RuntimeError("429 RESOURCE_EXHAUSTED. You exceeded your current quota, please check your plan and billing details. "
                         "Quota exceeded for metric: generate_content_free_tier_requests, limit: 500")
    assert is_quota_error(quota) and not is_denied_error(quota)
    assert is_denied_error(RuntimeError("403 PERMISSION_DENIED. Billing has not been enabled for this project"))
    assert is_denied_error(RuntimeError("400 INVALID_ARGUMENT. API key not valid. Please pass a valid API key."))


DAILY = ("429 RESOURCE_EXHAUSTED. Quota exceeded for metric: generate_content_free_tier_requests, limit: 500. Generate content "
         "requests per day limit exceeded on Free Tier. quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier")
PER_MINUTE = ("429 RESOURCE_EXHAUSTED. Quota exceeded for metric: generate_content_free_tier_requests, limit: 15. "
              "quotaId: GenerateRequestsPerMinutePerProjectPerModel-FreeTier")


@pytest.fixture
def clock(monkeypatch):
    from chatbot.llm import key_pool

    now = [1_000_000.0]
    monkeypatch.setattr(key_pool.time, "time", lambda: now[0])
    return now


def test_a_per_minute_limit_only_rests_the_key_however_often_it_repeats(clock):
    pool = KeyPool(["k1", "k2"])
    for _ in range(5):
        pool.failed("m", 0, RuntimeError(PER_MINUTE))
        assert pool.order("m") == [1, 0]                       # key đang nghỉ xếp cuối, vẫn được thử khi hết key khác
        clock[0] += pool.cooldown + 1
    assert sorted(pool.order("m")) == [0, 1] and not pool.spent("m")


def test_a_daily_limit_drops_the_key_for_that_model_until_the_quota_resets(clock):
    pool = KeyPool(["k1"])
    pool.failed("m", 0, RuntimeError(DAILY))
    assert pool.order("m") == [] and pool.spent("m")
    assert pool.order("other") == [0]                          # hạn mức tính riêng từng model
    clock[0] += 24 * 3600
    assert pool.order("m") == [0] and not pool.spent("m")

