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


def test_model_ke_tiep_chi_duoc_thu_khi_con_vua_ngan_sach_thoi_gian():
    now, calls = [0.0], []

    def slow(name, seconds):
        def call(schema, messages):
            calls.append(name)
            now[0] += seconds
            raise _HttpError(504, "timeout")
        return call

    invoke = builder.first_that_answers([slow("flash", 6), slow("haiku", 6), slow("google", 12)], [6, 6, 12], 13, lambda: now[0])
    with pytest.raises(_HttpError):
        invoke(object, [])
    assert calls == ["flash", "haiku"]                       # 12 s đã dùng + 12 s của Google vượt 13 s: thôi, fail-open

    now[0], calls[:] = 0.0, []
    fast = [slow("flash", 0.1), slow("haiku", 0.1), lambda schema, messages: calls.append("google") or "ok"]
    assert builder.first_that_answers(fast, [6, 6, 12], 13, lambda: now[0])(object, []) == "ok"
    assert calls == ["flash", "haiku", "google"]             # cổng trả lỗi ngay (hết tiền): vẫn còn đủ thời gian cho Google


MODELS = ["beeknoee:google/gemini-3.1-flash-lite", "beeknoee:bee-tok/claude-haiku-5-5", "gemini-3.1-flash-lite"]


def _recorder(calls, now, fail=None):
    def make(name, seconds=0.0):
        def call(schema, messages):
            calls.append(name)
            now[0] += seconds
            if fail and name in fail:
                raise _HttpError(504, "Request timed out.")
            return name
        return call
    return make


def test_mot_model_qua_han_vuot_moc_van_con_cho_haiku_va_chi_model_do_bi_nghi():
    now, calls = [0.0], []
    make = _recorder(calls, now, fail={"flash"})
    invoke = builder.first_that_answers([make("flash", 8.0), make("haiku", 3.0), make("google")], [5, 5, 12], 15,
                                        lambda: now[0], names=MODELS, pause=300)
    assert invoke(object, []) == "haiku" and calls == ["flash", "haiku"]       # quá hạn 5 s nhưng thực tế 8 s: 8 + 5 <= 15
    calls.clear()
    assert invoke(object, []) == "haiku" and calls == ["haiku"]                # flash đang nghỉ, Haiku chấm ngay
    now[0] += 301
    calls.clear()
    invoke(object, [])
    assert calls[0] == "flash"                                                  # hết giờ nghỉ: thử lại model chính


def test_khong_dung_model_vua_viet_cau_tra_loi_de_cham():
    now, calls = [0.0], []
    make = _recorder(calls, now)
    invoke = builder.first_that_answers([make("flash"), make("haiku"), make("google")], [5, 5, 12], 15, lambda: now[0],
                                        names=MODELS)
    assert invoke(object, [], avoid="claude-haiku-5-5") == "flash"
    assert invoke(object, [], avoid="gemini-3.1-flash-lite") == "haiku"         # cùng tên gốc với cả tuyến cổng lẫn Google
    assert builder.base_model("beeknoee:google/gemini-3.1-flash-lite") == builder.base_model("gemini-3.1-flash-lite")


def test_moi_model_deu_dang_nghi_hoac_trung_thi_bao_evaluator_nghi():
    from chatbot.evaluator.service import EvaluatorPaused

    invoke = builder.first_that_answers([lambda s, m: "x"], [5], 15, names=["beeknoee:bee-tok/claude-haiku-5-5"])
    with pytest.raises(EvaluatorPaused):
        invoke(object, [], avoid="claude-haiku-5-5")
