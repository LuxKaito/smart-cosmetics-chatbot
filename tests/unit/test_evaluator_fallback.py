"""Evaluator dùng model dự phòng khi model chấm chính hết tiền / hết hạn mức / quá tải (EVALUATOR_MODEL=a,b,...)."""
import pytest

from chatbot.agent import builder
from chatbot.llm.key_pool import KeysExhausted


class _HttpError(Exception):
    def __init__(self, status_code: int, message: str = "") -> None:
        super().__init__(message or f"HTTP {status_code}")
        self.status_code = status_code


def test_evaluator_models_tach_danh_sach_bo_trung(monkeypatch):
    monkeypatch.setattr(builder, "get_settings", lambda: type("S", (), {
        "evaluator_model": " beeknoee:google/gemini-3.1-flash-lite , gemini-3.1-flash-lite,gemini-3.1-flash-lite,"})())
    assert builder.evaluator_models() == ["beeknoee:google/gemini-3.1-flash-lite", "gemini-3.1-flash-lite"]


@pytest.mark.parametrize("error", [_HttpError(402, "insufficient balance"), _HttpError(429), _HttpError(503),
                                   KeysExhausted("hết key")])
def test_loi_key_hoac_qua_tai_thi_sang_model_ke_tiep(error):
    calls = []

    def paid(schema, messages):
        calls.append("paid")
        raise error

    def free(schema, messages):
        calls.append("free")
        return "ok"

    assert builder.first_that_answers([paid, free])(object, []) == "ok"
    assert calls == ["paid", "free"]


def test_loi_cua_chinh_request_thi_bao_luon_khong_thu_model_khac():
    def bad(schema, messages):
        raise ValueError("schema sai")

    def free(schema, messages):  # pragma: no cover - không được gọi
        raise AssertionError("không được gọi")

    with pytest.raises(ValueError):
        builder.first_that_answers([bad, free])(object, [])


def test_moi_model_deu_hong_thi_bao_loi_cuoi_cung():
    def a(schema, messages):
        raise _HttpError(402)

    def b(schema, messages):
        raise _HttpError(503, "overloaded")

    with pytest.raises(_HttpError) as caught:
        builder.first_that_answers([a, b])(object, [])
    assert caught.value.status_code == 503
