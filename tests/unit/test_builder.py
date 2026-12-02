"""`build_agent`: thứ tự middleware theo cờ tính năng và hai tầng trả lời soạn sẵn — dùng model kịch bản, 0 request Gemini."""
from collections.abc import Callable
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver

from chatbot.agent.builder import build_agent, build_middleware, build_tools
from chatbot.agent.features import ALL_FEATURES
from chatbot.agent.middleware.security_guard import REFUSAL
from chatbot.agent.tools import BOOKING_TOOLS, CUSTOMER_TOOLS, ORDER_TOOLS
from chatbot.chat.service import ChatService, config_tag

FULL = set(ALL_FEATURES)
ALL_TOOLS = [*CUSTOMER_TOOLS, *ORDER_TOOLS, *BOOKING_TOOLS]
FULL_ORDER = ["security_guard", "smalltalk_guard", "policy_guard", "booking_login_guard", "personalize_prompt", "scope_tools",
              "CallLimit", "ToolCallLimitMiddleware", "grade_retrieval", "critique_answer", "grounding_guard", "product_blocks",
              "ContextEditingMiddleware", "HumanInTheLoopMiddleware"]
BASE_ORDER = ["security_guard", "smalltalk_guard", "policy_guard", "personalize_prompt", "CallLimit", "ToolCallLimitMiddleware",
              "grounding_guard", "product_blocks", "ContextEditingMiddleware"]


class ScriptedModel(BaseChatModel):
    """Model giả: mỗi lượt gọi `script(messages)` để lấy AIMessage và đếm số lần bị gọi."""
    script: Callable[[list], AIMessage]
    calls: list = []

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs: Any):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        self.calls.append(messages)
        return ChatResult(generations=[ChatGeneration(message=self.script(messages))])


def _model() -> ScriptedModel:
    return ScriptedModel(script=lambda msgs: AIMessage("không được gọi"), calls=[])


def _names(middleware) -> list[str]:
    return [m.name for m in middleware]


def _nodes(agent) -> list[str]:
    return [n for n in agent.get_graph().nodes if "." in n]


def test_full_feature_set_wraps_middleware_in_the_validated_order():
    model = _model()
    assert _names(build_middleware(FULL, model=model)) == FULL_ORDER
    agent = build_agent(model=model, checkpointer=InMemorySaver(), features=FULL)
    assert _nodes(agent) == ["security_guard.before_agent", "smalltalk_guard.before_agent", "policy_guard.before_agent",
                             "policy_guard.after_agent", "booking_login_guard.before_agent", "booking_login_guard.after_agent",
                             "CallLimit.before_model", "CallLimit.after_model",
                             "ToolCallLimitMiddleware.after_model", "HumanInTheLoopMiddleware.after_model"]


def test_no_features_leaves_only_the_core_agent():
    model = _model()
    assert _names(build_middleware(set(), model=model)) == BASE_ORDER
    agent = build_agent(model=model, checkpointer=InMemorySaver(), features=set())
    assert _nodes(agent) == ["security_guard.before_agent", "smalltalk_guard.before_agent", "policy_guard.before_agent",
                             "policy_guard.after_agent", "CallLimit.before_model", "CallLimit.after_model",
                             "ToolCallLimitMiddleware.after_model"]


def test_each_feature_adds_only_its_own_middleware():
    model = _model()
    assert _names(build_middleware({"evaluator"}, model=model)) == [n for n in FULL_ORDER if n in BASE_ORDER or n in ("grade_retrieval", "critique_answer")]
    assert _names(build_middleware({"orders"}, model=model)) == [n for n in FULL_ORDER if n in BASE_ORDER or n == "scope_tools"]
    assert _names(build_middleware({"booking"}, model=model)) == [
        n for n in FULL_ORDER if n in BASE_ORDER or n in ("booking_login_guard", "scope_tools", "HumanInTheLoopMiddleware")]
    for flag in ("rotate_keys", "checkpoint", "memory"):                # ba lớp này không thêm middleware khi model do bên gọi đưa vào
        assert _names(build_middleware({flag}, model=model)) == BASE_ORDER


def test_tools_follow_the_feature_flags():
    assert len(ALL_TOOLS) == 20 and [t.name for t in build_tools(FULL)] == [t.name for t in ALL_TOOLS]
    assert len(build_tools(set())) == 13 and build_tools(set())[-1].name == "get_shop_policies"
    assert [t.name for t in build_tools({"orders"})][13:] == ["get_my_orders", "get_my_order_detail"]
    assert len(build_tools({"booking"})) == 18
    for tool in ALL_TOOLS:                                              # không tool nào để LLM tự điền mã khách
        assert "customer_id" not in tool.args and "runtime" not in tool.args, tool.name


def test_config_tag_names_the_ablation_configuration():
    assert config_tag(FULL) == "full" and config_tag(set()) == "base" and config_tag({"orders", "booking"}) == "booking+orders"


def test_tier_one_and_two_answer_without_calling_the_model():
    model = _model()
    service = ChatService(build_agent(model=model, checkpointer=InMemorySaver(), features=FULL), config_tag="test")
    refused = service.run_turn("Khách KH0164 đã mua những gì?", "KH0169", "t-builder-security")
    assert refused.answer == REFUSAL and not refused.interrupted and refused.tool_calls == [] and refused.actions == []
    assert [m.type for m in refused.messages] == ["ai"] and refused.thread_id == "t-builder-security"
    greeted = service.run_turn("chào", None, None)
    assert "Chào bạn" in greeted.answer and greeted.thread_id.startswith("guest-")
    guest = service.run_turn("cho mình đặt lịch soi da", None, "t-builder-guest")
    assert "đăng nhập" in guest.answer
    assert model.calls == []


def test_model_sees_previous_turns_tool_output_trimmed_but_the_thread_keeps_it():
    """Lượt 2: model chỉ thấy dòng thay thế cho kết quả tool của lượt 1; state hội thoại vẫn giữ nguyên kết quả đó."""
    from langchain_core.messages import ToolMessage

    from chatbot.agent.middleware.context_trim import PLACEHOLDER

    def script(msgs):
        last = msgs[-1]
        if last.type == "human":
            return AIMessage("", tool_calls=[{"name": "search_products_semantic", "args": {"query": last.text}, "id": f"c{len(msgs)}"}])
        return AIMessage("Mình gợi ý sản phẩm trên ạ.")

    model = ScriptedModel(script=script, calls=[])
    agent = build_agent(model=model, checkpointer=InMemorySaver(), features=set())
    cfg = {"configurable": {"thread_id": "t-trim"}}
    agent.invoke({"messages": [{"role": "user", "content": "kem chống nắng cho da dầu"}]}, cfg)
    agent.invoke({"messages": [{"role": "user", "content": "sữa rửa mặt cho da dầu"}]}, cfg)
    sent = model.calls[-1]                                              # lần gọi model cuối của lượt 2
    tools_sent = [m for m in sent if isinstance(m, ToolMessage)]
    assert tools_sent[0].content == PLACEHOLDER and tools_sent[-1].content != PLACEHOLDER
    kept = [m for m in agent.get_state(cfg).values["messages"] if isinstance(m, ToolMessage)]
    assert all(m.content != PLACEHOLDER for m in kept)


def test_advisor_models_called_through_the_gateway_get_the_gateway_deadline(monkeypatch):
    from chatbot.agent import builder

    built, captured = [], {}
    monkeypatch.setattr(builder, "make_gemini_failover", lambda pool_of, models, build: captured.setdefault("build", build) and "fo")
    monkeypatch.setattr(builder, "make_model", lambda temperature, **kw: built.append(kw))
    builder.build_middleware(set())
    captured["build"]("beeknoee:bee-tok/gemini-3.5-flash-lite", "k")
    captured["build"]("gemini-3.5-flash-lite", "k")
    assert built[0]["timeout"] == builder.get_settings().advisor_gateway_timeout and built[1]["timeout"] is None
