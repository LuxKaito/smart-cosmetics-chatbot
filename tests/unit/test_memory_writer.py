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


class _NoExactGraph:
    def query(self, *_args, **_kwargs):
        return []


@pytest.mark.parametrize(("name", "fuzzy_hit"), [
    ("serum", "Sebum-Clear Powder"),
    ("thiếu ẩm vùng má", "Vải thiều"),
    ("thiếu ẩm vùng má", "Cây Vông Vang"),
    ("má", "Má hồng"),
])
def test_a_fuzzy_hit_that_does_not_share_the_words_is_not_linked(monkeypatch, name, fuzzy_hit):
    monkeypatch.setattr(writer, "get_graph", lambda: _NoExactGraph())
    monkeypatch.setattr(writer, "resolve_entities", lambda *_a, **_k: [{"value": fuzzy_hit, "score": 3.5}])
    assert writer._ground_abouts([name]) == []


@pytest.mark.parametrize(("name", "fuzzy_hit"), [
    ("niacinamide", "Niacianamide"),
    ("da nhay cam", "Da nhạy cảm"),
    ("nhạy cảm", "Da nhạy cảm"),
    ("La Roche Posay", "La Roche-Posay"),
])
def test_a_fuzzy_hit_with_the_same_words_is_still_linked(monkeypatch, name, fuzzy_hit):
    monkeypatch.setattr(writer, "get_graph", lambda: _NoExactGraph())
    monkeypatch.setattr(writer, "resolve_entities", lambda *_a, **_k: [{"value": fuzzy_hit, "score": 3.5}])
    assert writer._ground_abouts([name]) == [fuzzy_hit]


@pytest.mark.parametrize(("name", "fuzzy_hit"), [
    ("toner", "Toner / Nước cân bằng"),
    ("da dầu", "Da dầu/Hỗn hợp dầu"),
    ("trị mụn", "Trị mụn / Miếng dán mụn"),
    ("hyaluronic", "Natri Hyaluronate (Hyaluronic)"),
])
def test_one_side_of_a_slash_or_bracket_name_is_enough(monkeypatch, name, fuzzy_hit):
    monkeypatch.setattr(writer, "get_graph", lambda: _NoExactGraph())
    monkeypatch.setattr(writer, "resolve_entities", lambda *_a, **_k: [{"value": fuzzy_hit, "score": 3.5}])
    assert writer._ground_abouts([name]) == [fuzzy_hit]


def test_a_lower_fuzzy_candidate_is_used_when_the_top_one_changes_the_meaning(monkeypatch):
    monkeypatch.setattr(writer, "get_graph", lambda: _NoExactGraph())
    monkeypatch.setattr(writer, "resolve_entities", lambda *_a, **_k: [
        {"value": "Dầu Neem (sầu đâu)", "score": 4.0}, {"value": "Da dầu/Hỗn hợp dầu", "score": 3.0}])
    assert writer._ground_abouts(["da dầu"]) == ["Da dầu/Hỗn hợp dầu"]
