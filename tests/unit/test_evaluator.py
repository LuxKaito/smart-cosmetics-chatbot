"""Evaluator agent và xoay key — kiểm luồng điều khiển bằng evaluator / model giả (0 request Gemini).
Chạy:  uv run pytest tests/unit/test_evaluator.py -q
"""
from collections.abc import Callable
from typing import Any

from langchain.agents import create_agent
from langchain.tools import tool
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from chatbot.agent.middleware.evaluator import make_critique_answer, make_grade_retrieval, split_results
from chatbot.evaluator.schemas import AnswerCritique, RetrievalGrade
from chatbot.evaluator.service import Evaluator
from chatbot.llm.key_pool import KeyPool, call_rotating

SEARCHES: list[str] = []
BLOCKS = {"da bong tróc": ["Sản phẩm: Dầu Gội A | Giá bán: 90000", "Sản phẩm: Kem Dưỡng B | Giá bán: 250000", "Sản phẩm: Sữa Tắm C | Giá bán: 80000"],
          "kem dưỡng ẩm cho da bong tróc": ["Sản phẩm: Kem Dưỡng D | Giá bán: 300000", "Sản phẩm: Kem Dưỡng E | Giá bán: 320000"]}


@tool
def search_products_semantic(query: str) -> str:
    """Tìm sản phẩm theo mô tả."""
    SEARCHES.append(query)
    return f"(truy vấn: {query})\n\n" + "\n\n---\n\n".join(f"[score=0.{9 - i}]\n{b}" for i, b in enumerate(BLOCKS[query]))


class Scripted(BaseChatModel):
    script: Callable[[list], AIMessage]

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs: Any):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self.script(messages))])


def _search_then_answer(answers: list[str]):
    """Lượt 1 gọi search; các lượt sau lần lượt trả các câu trong `answers`."""
    it = iter(answers)

    def script(msgs):
        if msgs[-1].type == "human":
            return AIMessage(content="", tool_calls=[{"name": "search_products_semantic", "args": {"query": "da bong tróc"}, "id": "c1", "type": "tool_call"}])
        return AIMessage(next(it))
    return script


def _run(evaluator_fn, answers, middleware_factories):
    SEARCHES.clear()
    ev = Evaluator(evaluator_fn, "fake-judge")
    agent = create_agent(model=Scripted(script=_search_then_answer(answers)), tools=[search_products_semantic],
                         middleware=[f(ev) for f in middleware_factories])
    state = agent.invoke({"messages": [{"role": "user", "content": "da mình dạo này hay bong tróc"}]})
    return state["messages"]


def test_split_results_reads_the_semantic_search_format():
    head, items = split_results("(truy vấn: x)\n\n[score=0.9]\nA\n\n---\n\n[score=0.8]\nB")
    assert head == "(truy vấn: x)" and items == ["[score=0.9]\nA", "[score=0.8]\nB"]
    assert split_results("Không tìm thấy.") == ("", [])


def test_relevant_verdict_keeps_only_the_items_the_judge_marked():
    msgs = _run(lambda schema, m: RetrievalGrade(reasoning="chỉ [2] là kem dưỡng", verdict="relevant", keep=[2]),
                ["xong"], [make_grade_retrieval])
    tool_msg = next(m for m in msgs if m.type == "tool")
    assert "Kem Dưỡng B" in tool_msg.content and "Dầu Gội A" not in tool_msg.content and tool_msg.content.startswith("(truy vấn:")
    assert SEARCHES == ["da bong tróc"]


def test_irrelevant_verdict_reruns_the_search_once_with_the_rewritten_query():
    msgs = _run(lambda schema, m: RetrievalGrade(reasoning="toàn dầu gội", verdict="irrelevant", rewrite_query="kem dưỡng ẩm cho da bong tróc"),
                ["xong"], [make_grade_retrieval])
    tool_msg = next(m for m in msgs if m.type == "tool")
    assert SEARCHES == ["da bong tróc", "kem dưỡng ẩm cho da bong tróc"]            # đúng MỘT lần viết lại
    assert "Kem Dưỡng D" in tool_msg.content and "truy vấn đã được viết lại" in tool_msg.content


def test_unclear_verdict_and_judge_failure_leave_results_untouched():
    for judge in (lambda schema, m: RetrievalGrade(reasoning="không rõ", verdict="unclear"),
                  lambda schema, m: (_ for _ in ()).throw(TimeoutError("judge chết"))):       # fail-open
        tool_msg = next(m for m in _run(judge, ["xong"], [make_grade_retrieval]) if m.type == "tool")
        assert all(name in tool_msg.content for name in ("Dầu Gội A", "Kem Dưỡng B", "Sữa Tắm C")) and SEARCHES == ["da bong tróc"]


def test_unfaithful_answer_is_regenerated_once_with_the_judges_feedback():
    seen = []

    def judge(schema, messages):
        answer = messages[1][1].split("<answer>")[1]
        seen.append(answer)
        if "Kem Z" in answer:
            return AnswerCritique(reasoning="Kem Z không có trong dữ liệu", faithful="no", unsupported_claims=["Kem Z 199.000đ"], feedback="Chỉ nêu Kem Dưỡng B.")
        return AnswerCritique(reasoning="khớp", faithful="yes")

    msgs = _run(judge, ["Gợi ý **Kem Z Siêu Dưỡng Ẩm** giá 199.000đ", "Gợi ý **Kem Dưỡng B** giá 250.000đ"], [make_critique_answer])
    assert msgs[-1].content == "Gợi ý **Kem Dưỡng B** giá 250.000đ" and len(seen) == 2


def test_a_no_verdict_that_names_no_unsupported_claim_keeps_the_answer():
    calls = []

    def judge(schema, messages):
        calls.append(1)
        return AnswerCritique(reasoning="có vẻ chưa ổn", faithful="no", unsupported_claims=[])

    msgs = _run(judge, ["Gợi ý **Kem Dưỡng B** giá 250.000đ", "bản viết lại không được dùng"], [make_critique_answer])
    assert msgs[-1].content == "Gợi ý **Kem Dưỡng B** giá 250.000đ" and calls == [1]


def test_the_trace_shows_unclear_not_failed_when_the_judge_names_no_unsupported_claim(monkeypatch):
    from chatbot.agent.middleware import evaluator as mw

    events = []
    monkeypatch.setattr(mw, "emit", events.append)

    def judge(schema, messages):
        return AnswerCritique(reasoning="có vẻ chưa ổn", faithful="no", unsupported_claims=[])

    _run(judge, ["Gợi ý **Kem Dưỡng B** giá 250.000đ"], [make_critique_answer])
    assert [e["verdict"] for e in events if e.get("kind") == "critique"] == ["unclear"]


def test_answers_without_product_claims_are_not_sent_to_the_judge():
    calls = []
    msgs = _run(lambda schema, m: calls.append(1) or AnswerCritique(reasoning="", faithful="yes"),
                ["Bạn cho mình biết loại da của bạn nhé?"], [make_critique_answer])
    assert calls == [] and "loại da" in msgs[-1].content


def test_judge_failure_never_blocks_the_answer():
    msgs = _run(lambda schema, m: (_ for _ in ()).throw(RuntimeError("parse lỗi")), ["Gợi ý **Kem Dưỡng B** giá 250.000đ"], [make_critique_answer])
    assert msgs[-1].content == "Gợi ý **Kem Dưỡng B** giá 250.000đ"


# xoay key
def test_rotation_skips_exhausted_and_denied_keys():
    pool = KeyPool(["k1", "k2", "k3"])
    tried = []

    def call(key):
        tried.append(key)
        if key == "k1":
            raise RuntimeError("429 RESOURCE_EXHAUSTED quota")
        if key == "k2":
            raise RuntimeError("403 PERMISSION_DENIED: Your project has been denied access")
        return f"ok-{key}"

    assert call_rotating(pool, "m", lambda k: k, call) == "ok-k3" and tried == ["k1", "k2", "k3"]
    tried.clear()
    assert call_rotating(pool, "other-model", lambda k: k, call).startswith("ok-")
    assert "k2" not in tried                                   # key bị từ chối quyền: bỏ cho mọi model
    assert pool.order("m")[-1] == 0                            # key vừa 429 xếp cuối cho tới khi hết thời gian nghỉ


def test_non_quota_errors_are_not_retried_on_other_keys():
    pool, tried = KeyPool(["k1", "k2"]), []

    def call(key):
        tried.append(key)
        raise ValueError("schema không hợp lệ")

    try:
        call_rotating(pool, "m", lambda k: k, call)
    except ValueError:
        pass
    assert tried == ["k1"]


def test_errors_are_split_into_key_errors_and_google_overload():
    from chatbot.llm.key_pool import is_key_error, is_overload_error
    for key_err in ("429 RESOURCE_EXHAUSTED quota", "403 PERMISSION_DENIED", "402 Payment Required: billing account",
                    "400 INVALID_ARGUMENT. API key not valid. Please pass a valid API key."):
        assert is_key_error(RuntimeError(key_err)) and not is_overload_error(RuntimeError(key_err)), key_err
    for busy in ("503 UNAVAILABLE. This model is currently experiencing high demand", "504 DEADLINE_EXCEEDED", "ReadTimeout: timed out",
                 "ReadError: [WinError 10054] An existing connection was forcibly closed by the remote host",
                 "RemoteProtocolError: Server disconnected without sending a response."):
        assert is_overload_error(RuntimeError(busy)) and not is_key_error(RuntimeError(busy)), busy
    bad_request = RuntimeError("400 INVALID_ARGUMENT. Manually set deadline 8s is too short. Minimum allowed deadline is 10s.")
    assert not is_key_error(bad_request) and not is_overload_error(bad_request)


def test_google_overload_is_not_retried_on_other_keys_of_the_same_model():
    pool, tried = KeyPool(["k1", "k2"]), []

    def call(key):
        tried.append(key)
        raise RuntimeError("503 UNAVAILABLE. This model is currently experiencing high demand")

    try:
        call_rotating(pool, "m", lambda k: k, call)
    except RuntimeError:
        pass
    assert tried == ["k1"]


def test_a_key_without_billing_is_dropped_for_every_model():
    pool = KeyPool(["k1", "k2"])
    pool.failed("m", 0, RuntimeError("402 Payment Required"))
    assert pool.order("m") == [1] and pool.order("other") == [1]


def test_evaluator_pauses_after_google_overload_then_recovers(monkeypatch):
    import pytest

    from chatbot.evaluator import service
    from chatbot.evaluator.schemas import AnswerCritique

    calls, now = [], [1000.0]
    monkeypatch.setattr(service.time, "monotonic", lambda: now[0])

    def invoke(schema, messages):
        calls.append(schema)
        if len(calls) == 1:
            raise RuntimeError("503 UNAVAILABLE. The model is overloaded")
        return AnswerCritique(reasoning="ok", faithful="yes")

    ev = service.Evaluator(invoke, "fake-judge", pause=300)
    with pytest.raises(RuntimeError, match="503"):
        ev.critique("q", "data", "answer")
    with pytest.raises(service.EvaluatorPaused):            # đang nghỉ: KHÔNG gọi model, không bắt khách chờ
        ev.critique("q", "data", "answer")
    assert len(calls) == 1
    now[0] += 301
    assert ev.critique("q", "data", "answer").faithful == "yes" and len(calls) == 2


def test_evaluator_does_not_pause_on_non_overload_errors():
    import pytest

    from chatbot.evaluator.service import Evaluator

    def invoke(schema, messages):
        raise ValueError("parse lỗi")

    ev = Evaluator(invoke, "fake-judge", pause=300)
    for _ in range(2):
        with pytest.raises(ValueError):
            ev.critique("q", "data", "answer")


def test_critique_data_keeps_the_newest_tool_output_when_too_long():
    from chatbot.evaluator.service import fit_tool_data

    old, new = "[search_products_semantic]\n" + "a" * 9000, "[get_product_details]\nGiá 144.000đ"
    data = fit_tool_data([old, new], budget=5000)
    assert data.endswith(new) and len(data) <= 5002
    assert fit_tool_data(["x", "y"]) == "x\n\ny"


def test_the_judge_reads_the_models_draft_not_the_code_rendered_blocks():
    from langchain_core.messages import AIMessage

    from chatbot.agent.middleware.evaluator import _author, _draft

    shown = AIMessage("**Kem A**\n- Giá: 100.000đ", response_metadata={"draft": "**Kem A**", "model_name": "claude-haiku-5-5"})
    assert _draft(shown) == "**Kem A**" and _author(shown) == "claude-haiku-5-5"
    assert _draft(AIMessage("Chào bạn")) == "Chào bạn" and _author(AIMessage("x")) is None
