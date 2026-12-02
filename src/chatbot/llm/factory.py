"""Tạo chat model (Gemini gọi thẳng Google, hoặc model bất kỳ qua cổng Beeknoee) và runnable structured-output có xoay key."""
from functools import lru_cache

from langchain_core.language_models import BaseChatModel

from chatbot.core.config import get_settings
from chatbot.llm.key_pool import BEEKNOEE, call_rotating, default_pool, pool_for


def make_gemini(temperature: float, model: str | None = None, api_key: str | None = None, timeout: float | None = None,
                max_retries: int | None = None) -> BaseChatModel:
    # model / api_key để trống = GEMINI_CHAT_MODEL và GOOGLE_API_KEY. Truyền api_key để xoay vòng key (llm/key_pool.py)
    # và truyền model khác cho Evaluator. timeout để trống = GEMINI_TIMEOUT: không request nào được treo vô hạn.
    from langchain_google_genai import ChatGoogleGenerativeAI
    settings = get_settings()
    model = model or settings.gemini_chat_model
    kwargs = {}
    level = settings.gemini_thinking_level
    if level == "minimal" and model.startswith(("gemini-3.7", "gemini-3.8")):
        level = "low"                                # 3.7 / 3.8 Flash không nhận 'minimal' (API trả lỗi) -> mức thấp nhất là 'low'
    if level:
        kwargs["thinking_config"] = {"thinking_level": level}   # flash-lite: minimal -> không tốn thinking token
    if "lite" not in model and not model.startswith(("gemini-3.7", "gemini-3.8")):
        kwargs["temperature"] = temperature          # flash-lite dùng sampling cố định; 3.7/3.8: Google đã deprecated temperature/top_p/top_k
    if api_key:
        kwargs["google_api_key"] = api_key
    return ChatGoogleGenerativeAI(
        model=model,
        # Advisor quá hạn -> lượt chat kết thúc bằng sự kiện lỗi; Evaluator (hạn riêng, ngắn hơn) quá hạn -> bỏ qua lượt chấm
        timeout=timeout or settings.gemini_timeout,
        # có xoay key: lỗi nổi lên NGAY để đổi key / đổi model thay vì chờ thử lại tại chỗ.
        # Evaluator / memory-writer (fail-open) truyền 0: Google quá tải thì bỏ qua ngay, không bắt khách chờ thêm 2 lần thử lại
        max_retries=max_retries if max_retries is not None else (2 if not api_key else 0),
        **kwargs,
    )


def make_beeknoee(model: str, api_key: str | None = None, timeout: float | None = None, max_retries: int | None = None) -> BaseChatModel:
    """Model gọi qua cổng Beeknoee bằng API kiểu OpenAI (`/v1/chat/completions`); `model` là mã model của Beeknoee.
    Không gửi temperature: tài liệu Beeknoee yêu cầu bỏ tham số này với Claude và Gemini Flash-Lite."""
    from langchain_openai import ChatOpenAI
    settings = get_settings()
    return ChatOpenAI(
        model=model, base_url=settings.beeknoee_base_url, api_key=api_key or settings.beeknoee_api_key,
        timeout=timeout or settings.gemini_timeout,
        # có key truyền vào = đang chạy trong vòng đổi key / đổi model: lỗi nổi lên ngay, không chờ thử lại tại chỗ
        max_retries=max_retries if max_retries is not None else (2 if not api_key else 0),
        stream_usage=True,
        # Beeknoee nhận giới hạn token ra qua `max_tokens`; ChatOpenAI gửi tham số cùng tên thành `max_completion_tokens`
        extra_body={"max_tokens": settings.beeknoee_max_tokens},
    )


def make_model(temperature: float, model: str | None = None, api_key: str | None = None, timeout: float | None = None,
               max_retries: int | None = None) -> BaseChatModel:
    """Chat model theo tên: `beeknoee:<mã model>` -> cổng Beeknoee; còn lại -> Gemini gọi thẳng Google."""
    model = model or get_settings().gemini_chat_model
    if model.startswith(BEEKNOEE):
        return make_beeknoee(model.removeprefix(BEEKNOEE), api_key=api_key, timeout=timeout, max_retries=max_retries)
    return make_gemini(temperature, model=model, api_key=api_key, timeout=timeout, max_retries=max_retries)


@lru_cache
def get_llm() -> BaseChatModel:
    """Model mặc định của Advisor (GEMINI_CHAT_MODEL). Middleware gemini_failover thay nó bằng bản gắn từng key ở mỗi lần gọi."""
    settings = get_settings()
    if not pool_for(settings.gemini_chat_model).keys:
        raise RuntimeError("Chưa có key cho model của Advisor trong .env (GOOGLE_API_KEYS / GOOGLE_API_KEY, hoặc BEEKNOEE_API_KEY)")
    return make_model(0.2)


def advisor_models() -> list[str]:
    """Model chính của Advisor rồi tới các model dự phòng (GEMINI_FALLBACK_MODEL, cách nhau dấu phẩy, thử theo thứ tự) khi model
    đứng trước quá tải hoặc key của nó không dùng được; bỏ trùng."""
    settings = get_settings()
    fallbacks = [m.strip() for m in settings.gemini_fallback_model.split(",")]
    return list(dict.fromkeys(m for m in (settings.gemini_chat_model, *fallbacks) if m))


def rotation_enabled(features: set[str]) -> bool:
    """Xoay key khi lớp `rotate_keys` bật và có từ hai key trở lên."""
    return "rotate_keys" in features and len(default_pool().keys) > 1


def structured(schema, model_name: str, timeout: float | None = None, *, rotate: bool):
    """`.invoke(messages)` trả về object theo `schema`, xoay key khi lỗi gắn với key. Dùng cho Evaluator và memory-writer.
    Qua cổng Beeknoee dùng tool call: cổng không chuyển `response_format` sang mọi model (Claude trả văn xuôi)."""
    options = {"method": "function_calling"} if model_name.startswith(BEEKNOEE) else {}
    if not rotate:
        return make_model(0.0, model=model_name, timeout=timeout, max_retries=0).with_structured_output(schema, **options).invoke
    built = {}                                        # một model cho mỗi key, dựng một lần
    pool = pool_for(model_name)
    return lambda messages: call_rotating(
        pool, model_name,
        lambda key: built.get(key) or built.setdefault(
            key, make_model(0.0, model=model_name, api_key=key, timeout=timeout).with_structured_output(schema, **options)),
        lambda m: m.invoke(messages))
