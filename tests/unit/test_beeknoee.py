"""Model gọi qua cổng Beeknoee: tên có tiền tố `beeknoee:` dựng client kiểu OpenAI và dùng bể key riêng. 0 request model."""
import pytest
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI

from chatbot.chat.usage import cost_usd
from chatbot.core.config import Settings
from chatbot.llm import factory, key_pool
from chatbot.llm.key_pool import is_denied_error, is_key_error, is_overload_error, is_quota_error, pool_for


def _settings(**values) -> Settings:
    return Settings(_env_file=None, google_api_key="", google_api_keys="g1,g2", beeknoee_api_key="khoa-bee", **values)


def _patch(monkeypatch, **values):
    for module in (factory, key_pool):
        monkeypatch.setattr(module, "get_settings", lambda: _settings(**values))


def test_a_prefixed_model_goes_to_the_gateway_and_others_go_to_google(monkeypatch):
    _patch(monkeypatch, beeknoee_max_tokens=3000)
    model = factory.make_model(0.2, model="beeknoee:deepseek/deepseek-v4.1-flash-1017", timeout=12)
    assert isinstance(model, ChatOpenAI) and model.model_name == "deepseek/deepseek-v4.1-flash-1017"
    assert model.openai_api_base == "https://platform.beeknoee.com/v1" and model.request_timeout == 12
    assert model.temperature is None and model.max_retries == 2
    payload = model._get_request_payload([("user", "x")])
    assert payload["extra_body"] == {"max_tokens": 3000} and "max_completion_tokens" not in payload
    assert isinstance(factory.make_model(0.2, model="gemini-3.5-flash-lite", api_key="g1"), ChatGoogleGenerativeAI)


def test_the_default_advisor_model_follows_the_settings(monkeypatch):
    _patch(monkeypatch, gemini_chat_model="beeknoee:bee-tok/claude-haiku-5-5")
    assert factory.make_model(0.2).model_name == "bee-tok/claude-haiku-5-5"


def test_gateway_models_use_their_own_key_pool(monkeypatch):
    _patch(monkeypatch)
    bee, google = pool_for("beeknoee:google/gemini-3.5-flash-lite"), pool_for("gemini-3.5-flash-lite")
    assert bee.keys == ["khoa-bee"] and google.keys == ["g1", "g2"]
    assert pool_for("gemini-3.5-flash-lite", rotate=False).keys == ["g1"]
    bee.failed("beeknoee:google/gemini-3.5-flash-lite", 0, RuntimeError("Error code: 402 - insufficient_balance"))
    assert bee.spent("beeknoee:google/gemini-3.5-flash-lite") and not google.spent("gemini-3.5-flash-lite")


def test_a_gateway_timeout_counts_as_overload():
    assert is_overload_error(RuntimeError("Error code: 524 - upstream timed out after 120 seconds"))
    assert is_overload_error(RuntimeError("Error code: 503 - Model is temporarily overloaded"))


def test_cost_is_known_for_models_served_through_the_gateway():
    usage = {"claude-haiku-5-5": {"input_tokens": 1_000_000, "output_tokens": 100_000, "cached_tokens": 500_000},
             "deepseek-v4.1-flash-1017": {"input_tokens": 1_000_000, "output_tokens": 0, "cached_tokens": 0}}
    assert cost_usd(usage) == round(0.5 * 0.10 + 0.5 * 0.01 + 0.1 * 0.50 + 0.30, 6)


class _GatewayError(Exception):
    """Lỗi kiểu thư viện openai: mã HTTP nằm ở `status_code`, thông báo có mã yêu cầu ngẫu nhiên."""

    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


def test_gateway_errors_are_classified_by_status_code_not_by_digits_in_the_message():
    busy = _GatewayError(503, "Model is temporarily overloaded. request_id req_4290402403aa")
    assert is_overload_error(busy) and not is_key_error(busy)
    assert is_quota_error(_GatewayError(429, "Too many requests")) and not is_denied_error(_GatewayError(429, "billing limit"))
    assert is_denied_error(_GatewayError(402, "insufficient_balance")) and is_denied_error(_GatewayError(401, "invalid key"))
    bad_request = _GatewayError(400, "invalid tool schema, request_id req_503429")
    assert not is_overload_error(bad_request) and not is_key_error(bad_request)
    assert is_overload_error(RuntimeError("APIConnectionError: Connection error."))


def test_fallback_models_are_tried_in_the_order_listed(monkeypatch):
    _patch(monkeypatch, gemini_chat_model="beeknoee:google/gemini-3.5-flash-lite",
           gemini_fallback_model="beeknoee:deepseek/deepseek-v4.1-flash-1017, gemini-3.5-flash-lite,")
    assert factory.advisor_models() == ["beeknoee:google/gemini-3.5-flash-lite", "beeknoee:deepseek/deepseek-v4.1-flash-1017",
                                        "gemini-3.5-flash-lite"]


def test_a_gateway_model_built_for_failover_does_not_retry_in_place(monkeypatch):
    _patch(monkeypatch)
    assert factory.make_model(0.2, model="beeknoee:google/gemini-3.5-flash-lite", api_key="khoa-bee").max_retries == 0
    assert factory.make_model(0.0, model="beeknoee:google/gemini-3.1-flash-lite", max_retries=0).max_retries == 0


def test_memory_writer_moves_to_the_next_model_when_the_first_ones_key_is_refused(monkeypatch):
    from chatbot.memory import writer

    def refused(_messages):
        raise _GatewayError(402, "insufficient_balance")

    monkeypatch.setattr(writer, "_extractors", lambda: [refused, lambda _messages: "ghi nhớ"])
    assert writer._extract([]) == "ghi nhớ"
    monkeypatch.setattr(writer, "_extractors", lambda: [lambda _messages: (_ for _ in ()).throw(_GatewayError(400, "bad request"))])
    with pytest.raises(_GatewayError):
        writer._extract([])

