"""Memory-writer: Google quá tải ở model chính thì thử model dự phòng; lỗi khác thì dừng ngay. 0 request Gemini."""
import pytest

from chatbot.memory import writer

BUSY = "503 UNAVAILABLE. This model is currently experiencing high demand"


def test_extraction_falls_back_to_the_backup_model_when_google_is_overloaded(monkeypatch):
    tried = []

    def busy(messages):
        tried.append("main")
        raise RuntimeError(BUSY)

    def backup(messages):
        tried.append("backup")
        return writer.MemExtraction(facts=[])

    monkeypatch.setattr(writer, "_extractors", lambda: [busy, backup])
    assert writer._extract([("human", "x")]).facts == [] and tried == ["main", "backup"]


def test_extraction_raises_when_every_model_is_overloaded_or_the_request_is_wrong(monkeypatch):
    def busy(messages):
        raise RuntimeError(BUSY)

    monkeypatch.setattr(writer, "_extractors", lambda: [busy, busy])
    with pytest.raises(RuntimeError, match="503"):
        writer._extract([("human", "x")])

    calls = []

    def bad(messages):
        calls.append(1)
        raise ValueError("400 INVALID_ARGUMENT")

    monkeypatch.setattr(writer, "_extractors", lambda: [bad, bad])
    with pytest.raises(ValueError):
        writer._extract([("human", "x")])
    assert len(calls) == 1                                   # lỗi do request: không thử model khác
