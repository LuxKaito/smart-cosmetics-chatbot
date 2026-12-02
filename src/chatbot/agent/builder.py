"""Ghép Advisor: `create_agent` + danh sách middleware theo cờ tính năng. Thứ tự middleware chỉ đọc ở file này.

`agent.invoke(..., context=CustomerContext(customer_id=...))` — backend gán context sau khi xác thực; `thread_id` giữ hội
thoại nhiều lượt.
"""
import time
from collections.abc import Callable
from functools import lru_cache

from langchain.agents import create_agent
from langchain.agents.middleware import ToolCallLimitMiddleware
from langgraph.checkpoint.memory import InMemorySaver

from chatbot.agent import features as feature_flags
from chatbot.agent.context import CustomerContext
from chatbot.agent.middleware.booking_login_guard import booking_login_guard
from chatbot.agent.middleware.call_limit import CallLimit
from chatbot.agent.middleware.confirmation import make_confirmation_middleware
from chatbot.agent.middleware.context_trim import make_context_trim
from chatbot.agent.middleware.evaluator import make_critique_answer, make_grade_retrieval
from chatbot.agent.middleware.gemini_failover import make_gemini_failover
from chatbot.agent.middleware.grounding_guard import grounding_guard
from chatbot.agent.middleware.personalize_prompt import personalize_prompt
from chatbot.agent.middleware.policy_guard import policy_guard
from chatbot.agent.middleware.product_blocks import make_product_blocks
from chatbot.agent.middleware.scope_tools import make_scope_tools
from chatbot.agent.middleware.security_guard import security_guard
from chatbot.agent.middleware.smalltalk_guard import make_smalltalk_guard, smalltalk_guard
from chatbot.agent.tools import BOOKING_TOOLS, CUSTOMER_TOOLS, ORDER_TOOLS
from chatbot.core.config import get_settings
from chatbot.db.checkpointer import make_checkpointer
from chatbot.evaluator.service import Evaluator, EvaluatorPaused, report_stats_at_exit
from chatbot.llm.factory import advisor_models, get_llm, make_model, rotation_enabled, structured
from chatbot.llm.key_pool import BEEKNOEE, KeysExhausted, is_key_error, is_overload_error, pool_for


def evaluator_models() -> list[str]:
    """EVALUATOR_MODEL: model chấm, kèm model dự phòng cách nhau dấu phẩy, thử theo thứ tự (ví dụ cổng Beeknoee trả phí
    trước, key Google miễn phí sau); bỏ trùng."""
    return list(dict.fromkeys(m.strip() for m in get_settings().evaluator_model.split(",") if m.strip()))


def base_model(name: str) -> str:
    """Tên gốc của model, bỏ tuyến gọi: `beeknoee:google/gemini-3.1-flash-lite` -> `gemini-3.1-flash-lite`."""
    return (name or "").removeprefix(BEEKNOEE).rsplit("/", 1)[-1].lower()


def first_that_answers(invokers: list[Callable], timeouts: list[float] | None = None, budget: float | None = None,
                       clock: Callable[[], float] = time.monotonic, names: list[str] | None = None,
                       pause: float = 0.0) -> Callable:
    """Gọi lần lượt từng `invoke(schema, messages)` cho tới khi một cái trả lời. Chỉ chuyển sang cái kế tiếp khi lỗi gắn với
    key (hết tiền 402, bị từ chối 403, hết hạn mức 429, hết key) hoặc model quá tải / quá hạn; lỗi do chính request thì báo ngay.
    - `budget`: chỉ thử model kế tiếp khi thời gian chờ của nó (`timeouts`) còn vừa trong phần ngân sách còn lại.
    - `pause`: model vừa quá tải / quá hạn bị bỏ qua trong chừng ấy giây (các model khác vẫn chấm).
    - `avoid` (khi gọi): bỏ model cùng tên gốc với model đã viết câu trả lời — không để model tự chấm mình."""
    paused: dict[int, float] = {}

    def invoke(schema, messages, avoid: str | None = None):
        last: BaseException | None = None
        start = clock()
        for i, call in enumerate(invokers):
            if avoid and names and base_model(names[i]) == base_model(avoid):
                continue
            if paused.get(i, 0.0) > clock():
                continue
            if last is not None and budget is not None and timeouts and clock() - start + timeouts[i] > budget:
                break
            try:
                return call(schema, messages)
            except Exception as exc:
                if not (isinstance(exc, KeysExhausted) or is_key_error(exc) or is_overload_error(exc)):
                    raise
                if pause and is_overload_error(exc):
                    paused[i] = clock() + pause
                last = exc
        if last:
            raise last
        raise EvaluatorPaused("Không còn model chấm nào dùng được lúc này") if invokers else RuntimeError("Chưa khai báo EVALUATOR_MODEL")
    return invoke


def build_evaluator(features: set[str]) -> Evaluator:
    """Evaluator agent: model KHÁC model của Advisor (giảm thiên vị tự chấm), structured output, fail-open. Model chấm chính
    hết tiền / hết hạn mức / quá tải thì dùng model dự phòng kế tiếp trong EVALUATOR_MODEL."""
    settings = get_settings()
    models = evaluator_models()
    rotate = rotation_enabled(features)
    report_stats_at_exit()

    def timeout(model_name: str) -> float:
        return settings.evaluator_gateway_timeout if model_name.startswith(BEEKNOEE) else settings.evaluator_timeout

    def invoker(model_name: str) -> Callable:
        cache = {}
        return lambda schema, messages: (cache.get(schema) or cache.setdefault(
            schema, structured(schema, model_name, timeout(model_name), rotate=rotate)))(messages)

    invoke = first_that_answers([invoker(m) for m in models], [timeout(m) for m in models], settings.evaluator_budget,
                                names=models, pause=settings.evaluator_pause)
    return Evaluator(invoke, models[0] if models else "", pause=0)    # nghỉ theo từng model ở trên, không nghỉ cả bộ


def build_tools(features: set[str]) -> list:
    """12 tool knowledge graph + nhóm "việc của tôi" (chỉ lộ cho model khi hội thoại cần — middleware scope_tools)."""
    return list(CUSTOMER_TOOLS) + (ORDER_TOOLS if "orders" in features else []) + (BOOKING_TOOLS if "booking" in features else [])


def build_middleware(features: set[str] | None = None, *, model=None) -> list:
    """Danh sách middleware theo cờ. `features=None`: theo cấu hình. `model` khác None (model do bên gọi tự đưa vào,
    ví dụ model kịch bản của bộ test): bỏ middleware gemini_failover vốn chỉ dành cho model Gemini mặc định."""
    feats = feature_flags.features() if features is None else set(features)
    action_groups = {g for g in ("orders", "booking") if g in feats}
    evaluator = build_evaluator(feats) if "evaluator" in feats else None

    # Thứ tự khai báo = thứ tự bọc: before_agent chạy từ trên xuống; wrap_model_call / wrap_tool_call khai báo trước thì bọc NGOÀI.
    middleware = [
        security_guard,                                               # tầng 1: từ chối tất định TRƯỚC khi LLM chạy
        # tầng 2: câu xã giao quen thuộc -> soạn sẵn, 0 request LLM; có tool đơn hàng thật thì thôi trả link soạn sẵn
        smalltalk_guard if features is None else make_smalltalk_guard("orders" in feats),
        policy_guard,                                                 # tầng 2: chính sách cửa hàng, địa chỉ, đặt hàng -> mã trả lời
        *([booking_login_guard] if "booking" in feats else []),       # tầng 2: khách vãng lai hỏi đặt lịch -> mời đăng nhập, 0 request
        personalize_prompt,                                           # system prompt theo phiên (tên, có lịch sử?, ràng buộc giá)
        *([make_scope_tools(action_groups)] if action_groups else []),   # lọc tool + ghép quy tắc đơn hàng / đặt lịch khi cần
        CallLimit(run_limit=8, exit_behavior="end"),                 # tối đa 8 lượt gọi model cho một câu hỏi (báo tiếng Việt)
        ToolCallLimitMiddleware(run_limit=8),                         # tối đa 8 tool call cho một câu hỏi
        *([make_grade_retrieval(evaluator)] if evaluator else []),    # Evaluator chấm kết quả truy hồi, viết lại truy vấn <= 1
        *([make_critique_answer(evaluator)] if evaluator else []),    # Evaluator chấm độ trung thực, sinh lại <= 1 (bọc NGOÀI guard)
        grounding_guard,                                              # guard tất định chống bịa quanh mỗi lượt model
        make_product_blocks(),                                        # mã điền khối dữ liệu dưới tên in đậm (guard thấy giá; Evaluator chấm bản nháp)
        make_context_trim(),                                          # bản gửi model: lược kết quả tool của các lượt trước (bọc TRONG guard)
        *([make_confirmation_middleware()] if "booking" in feats else []),      # đặt / đổi / huỷ lịch dừng chờ KHÁCH xác nhận
    ]
    if model is None:                                                 # bọc TRONG CÙNG: lỗi key -> key khác; quá tải -> model dự phòng
        rotate = rotation_enabled(feats)
        gateway_timeout = get_settings().advisor_gateway_timeout
        middleware.append(make_gemini_failover(
            lambda name: pool_for(name, rotate), advisor_models(),
            lambda name, key: make_model(0.2, model=name, api_key=key,
                                         timeout=gateway_timeout if name.startswith(BEEKNOEE) else None)))
    return middleware


def build_agent(*, checkpointer=None, model=None, features: set[str] | None = None):
    """Agent đã biên dịch. `checkpointer=None`: PostgresSaver nếu lớp `checkpoint` bật và nối được, không thì InMemorySaver.
    `model`: thay model mặc định (bộ test đưa model kịch bản). `features`: bộ cờ riêng thay cho CHATBOT_FEATURES."""
    feats = feature_flags.features() if features is None else set(features)
    if checkpointer is None:
        checkpointer = InMemorySaver()
        if "checkpoint" in feats:                          # PostgresSaver: hội thoại + thẻ xác nhận đang chờ sống qua restart
            checkpointer = make_checkpointer() or checkpointer
    return create_agent(
        model=model if model is not None else get_llm(),
        tools=build_tools(feats),
        middleware=build_middleware(features, model=model),
        context_schema=CustomerContext,
        checkpointer=checkpointer,
    )


@lru_cache
def get_agent():
    return build_agent()
