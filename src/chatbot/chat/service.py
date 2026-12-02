"""Một lượt chat từ đầu tới cuối: gọi agent, biết tạm dừng chờ khách xác nhận và chạy tiếp, ghi nhớ dài hạn ở nền.

Checkpointer là điều kiện bắt buộc của human-in-the-loop: trạng thái đang dừng được lưu theo `thread_id`, nên lượt
"xác nhận" của khách (một request HTTP khác, thậm chí sau khi service khởi động lại) vẫn chạy tiếp đúng chỗ.
"""
from __future__ import annotations

import atexit
import logging
import queue
import re
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import lru_cache

from langchain_core.callbacks import get_usage_metadata_callback
from langchain_core.tracers.context import collect_runs
from langgraph.types import Command

from chatbot.agent.context import CustomerContext
from chatbot.agent.middleware.confirmation import decision_from_reply
from chatbot.agent.tools.booking import WRITE_TOOLS
from chatbot.chat.cards import mentioned_products
from chatbot.chat.locks import ThreadLocks
from chatbot.chat.usage import cost_usd, usage_by_model
from chatbot.core.config import get_settings
from chatbot.core.errors import AppError

log = logging.getLogger(__name__)


@dataclass
class TurnResult:
    thread_id: str
    answer: str                 # câu trả lời, hoặc nội dung thẻ xác nhận nếu agent vừa dừng chờ khách
    interrupted: bool           # True = đang chờ khách xác nhận một thao tác ghi
    actions: list[dict]         # các thao tác đang chờ xác nhận: {name, args, description}
    tool_calls: list[dict]      # tool Advisor đã gọi trong lượt này, theo thứ tự: {name, args}
    messages: list              # các message sinh ra SAU tin nhắn cuối của khách, theo thứ tự thời gian


@lru_cache
def _memory_pool() -> ThreadPoolExecutor:
    # Memory-writer chạy NỀN: khách nhận câu trả lời ngay, việc trích fact (1 request LLM + ghi Neo4j) làm sau.
    # Một luồng duy nhất để các lượt của cùng một khách được ghi đúng thứ tự; tiến trình thoát thì chờ làm nốt.
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="memory-writer")
    atexit.register(pool.shutdown, wait=True)
    return pool


def _remember(write_memory, customer_id: str, question: str, answer: str) -> None:
    try:
        n_new = write_memory(customer_id, question, answer)
        if n_new:
            log.info(f"🧠 memory-writer: +{n_new} fact ({customer_id})")
    except Exception as exc:                             # ghi nhớ hỏng không được làm hỏng hội thoại
        log.warning(f"🧠 memory-writer lỗi ({type(exc).__name__}) — bỏ qua lượt này")


def flush_memory() -> None:
    """Chờ memory-writer ghi xong các lượt đang xếp hàng (dùng trong test / trước khi đọc lại trí nhớ)."""
    _memory_pool().submit(lambda: None).result()


def config_tag(features: set[str]) -> str:
    """Nhãn cấu hình ablation gắn vào trace LangSmith: `full` khi bật hết, `base` khi tắt hết, còn lại là tên các lớp đang bật."""
    from chatbot.agent.features import ALL_FEATURES

    return "full" if features == set(ALL_FEATURES) else "+".join(sorted(features)) or "base"


@dataclass(frozen=True)
class ChatEvent:
    """Một sự kiện của luồng chat (tên + dữ liệu JSON). Tầng HTTP chỉ việc đóng gói thành Server-Sent Event."""
    name: str
    data: dict


CARD_PREFIX = "Cần khách xác nhận\n\n"          # description_prefix của HumanInTheLoopMiddleware; thẻ hiện cho khách không cần dòng này
TOOL_FAILURE_MARKS = ("KHÔNG THỰC HIỆN ĐƯỢC", "LỖI HỆ THỐNG")     # tiền tố mà agent/tools/_shared.py gắn cho tool lỗi
ERROR_REPLY = "Xin lỗi, hệ thống đang gặp sự cố nên chưa trả lời được. Bạn vui lòng thử lại sau ít phút nhé."
THREAD_BUSY_REPLY = "Hội thoại này đang xử lý một tin nhắn khác. Bạn chờ câu trả lời rồi gửi lại nhé."
_DONE = object()


def thread_key(owner: str, thread_id: str) -> str:
    """Id thread thật trong checkpointer. `owner` = `sub` của token; id của client chỉ có nghĩa BÊN TRONG không gian của chủ thể đó
    (id từ client không được chứa dấu ':' — schema API đảm bảo), nên một chủ thể không thể đọc hay chạy tiếp thread của chủ thể khác."""
    return f"{owner}:{thread_id}"


def new_thread_id() -> str:
    return uuid.uuid4().hex[:12]


def chunk_answer(answer: str, size: int = 24) -> list[str]:
    """Cắt câu trả lời đã duyệt thành các đoạn nhỏ (theo từ, ~`size` ký tự) để phát dạng `token`; nối lại đúng bằng `answer`."""
    chunks, current = [], ""
    for piece in re.findall(r"\s*\S+\s*", answer):
        current += piece
        if len(current) >= size:
            chunks.append(current)
            current = ""
    if current:
        chunks.append(current)
    return chunks or ([answer] if answer else [])


def messages_of_turn(messages: list) -> list:
    """Các message sinh ra SAU tin nhắn cuối của khách, theo thứ tự thời gian."""
    turn = []
    for m in reversed(messages):
        if m.type == "human":
            break
        turn.append(m)
    turn.reverse()
    return turn


def clean_actions(interrupts) -> list[dict]:
    actions = []
    for i in interrupts:
        for a in i.value.get("action_requests", []):
            a = dict(a)
            a["description"] = (a.get("description") or "").replace(CARD_PREFIX, "")
            actions.append(a)
    return actions


def resume_command(pending, decision: dict) -> Command:
    """Quyết định của khách cho MỌI thao tác đang chờ (thường chỉ có một). Nhiều interrupt cùng lúc thì gắn theo id."""
    n_actions = sum(len(i.value.get("action_requests", [])) for i in pending)
    resume = ({i.id: {"decisions": [decision] * len(i.value.get("action_requests", []))} for i in pending}
              if len(pending) > 1 else {"decisions": [decision] * n_actions})
    return Command(resume=resume)


def pending_tools(pending) -> tuple[str, ...]:
    """Tên các tool đang chờ khách duyệt trên thẻ xác nhận."""
    return tuple(a.get("name", "") for i in pending for a in i.value.get("action_requests", []))


def reject_decision(message: str | None) -> dict:
    """Khách bấm "không" trên thẻ (kèm lời nhắn tuỳ chọn): thao tác KHÔNG chạy, model nhận ý khách và xử lý tiếp."""
    text = (message or "").strip() or "Không, đừng thực hiện."
    decision = decision_from_reply(text)
    if decision["type"] == "reject":
        return decision
    return {"type": "reject", "message": f"Khách CHƯA xác nhận nên thao tác KHÔNG được thực hiện. Khách bấm từ chối và nói: {text!r}. "
                                         "Làm theo ý khách và xác nhận là chưa có gì thay đổi."}


@dataclass
class _Turn:
    """Trạng thái dựng dần của một lượt đang stream: tool nào đã bắt đầu."""
    started: dict[str, tuple[str, float]] = field(default_factory=dict)      # tool_call_id -> (tên, thời điểm bắt đầu)


class ChatService:
    """Thread đang dừng ở thẻ xác nhận -> tin nhắn của khách là câu trả lời cho thẻ: đồng ý ngắn gọn = approve, còn lại = reject
    kèm nguyên văn. Bình thường -> tin nhắn đi qua đủ các tầng guard. Kết quả là câu trả lời, hoặc thẻ xác nhận nếu agent vừa dừng
    chờ khách. Mỗi thread chỉ chạy một lượt tại một thời điểm (chat/locks.py); lượt tới chồng nhận lỗi THREAD_BUSY.
    """

    def __init__(self, agent, *, write_memory: Callable[[str, str, str], int] | None = None, config_tag: str = "full",
                 locks: ThreadLocks | None = None, cards: Callable[[list[str]], dict[str, dict]] | None = None,
                 threads=None):
        self.agent = agent
        self._write_memory = write_memory
        self._cards = cards                               # {tên: thẻ sản phẩm} — None: không phát thẻ (CLI, bộ đo)
        self._threads = threads                           # ThreadIndex — None: không ghi mục lục hội thoại (CLI, bộ đo)
        self._config_tag = config_tag
        self._locks = locks or ThreadLocks()

    def is_busy(self, owner: str, thread_id: str) -> bool:
        return self._locks.is_busy(thread_key(owner, thread_id))

    def flush_memory(self) -> None:
        flush_memory()

    def run_turn(self, message: str, customer_id: str | None = None, thread_id: str | None = None, *,
                 remember: bool = True, customer_token: str | None = None) -> TurnResult:
        """`customer_token`: token khách mà BFF gửi kèm lượt này (tool đặt lịch chuyển tiếp nó cho cửa hàng); None khi chạy ngoài
        HTTP (CLI, bộ đo) — tool đặt lịch khi đó báo phiên đăng nhập không hợp lệ."""
        agent = self.agent
        thread_id = thread_id or f"{customer_id or 'guest'}-{uuid.uuid4().hex[:8]}"
        config = self._config(thread_id, customer_id)
        context = CustomerContext(customer_id=customer_id, customer_token=customer_token if customer_id else None)
        if not self._locks.claim(thread_id):
            raise AppError("THREAD_BUSY", THREAD_BUSY_REPLY, 409)
        try:
            pending = getattr(agent.get_state(config), "interrupts", ()) or ()
            if pending:
                decision = decision_from_reply(message, pending_tools(pending))
                log.info(f"✋ khách trả lời thẻ xác nhận -> {decision['type']}")
                graph_input = resume_command(pending, decision)
            else:
                graph_input = {"messages": [{"role": "user", "content": message}]}
            output = agent.invoke(graph_input, config, context=context, version="v2")
        finally:
            self._locks.release(thread_id)

        state, interrupts = output.value, output.interrupts
        turn = messages_of_turn(state["messages"])
        tool_calls = [{"name": call["name"], "args": call["args"]} for m in turn for call in getattr(m, "tool_calls", None) or []]

        actions = [dict(a) for i in interrupts for a in i.value.get("action_requests", [])]
        if interrupts:                                   # agent dừng chờ khách: trả nội dung thẻ xác nhận
            answer = "\n\n".join(a["description"] for a in clean_actions(interrupts))
        else:
            answer = state["messages"][-1].text
            if remember and customer_id and self._write_memory is not None and not pending:
                # lượt do tầng 1/2 trả lời soạn sẵn (không có lượt model nào) -> không có gì đáng nhớ
                if any(m.type == "ai" and getattr(m, "usage_metadata", None) for m in turn):
                    _memory_pool().submit(_remember, self._write_memory, customer_id, message, answer)
        return TurnResult(thread_id=thread_id, answer=answer, interrupted=bool(interrupts), actions=actions,
                          tool_calls=tool_calls, messages=turn)

    # luồng sự kiện (HTTP / SSE)
    def _config(self, key: str, customer_id: str | None) -> dict:
        """Cấu hình của một lượt chạy. `metadata` và `tags` để lọc trên LangSmith (theo bộ tính năng đang bật, theo khách) và
        gom các lượt cùng hội thoại ở tab Threads."""
        return {"configurable": {"thread_id": key}, "recursion_limit": 60,
                "metadata": {"thread_id": key, "config": self._config_tag, "customer": customer_id or "guest"},
                "tags": [self._config_tag]}

    def _state(self, owner: str, thread_id: str):
        return self.agent.get_state({"configurable": {"thread_id": thread_key(owner, thread_id)}})

    def has_pending(self, owner: str, thread_id: str) -> bool:
        return bool(getattr(self._state(owner, thread_id), "interrupts", ()))

    def thread_view(self, owner: str, thread_id: str) -> dict | None:
        """Hội thoại để dựng lại trang sau khi tải lại: tin nhắn của khách / trợ lý (kèm tool đã gọi trong lượt) và thẻ đang chờ.
        None nếu chủ thể này chưa có thread như vậy."""
        state = self._state(owner, thread_id)
        messages = (state.values or {}).get("messages") or []
        if not messages:
            return None
        out, tools, outputs, wanted = [], [], [], {}
        for m in messages:
            if m.type == "human":
                skin = m.additional_kwargs.get("skin_analysis_id")
                out.append({"role": "user", "text": m.text, **({"skin_analysis_id": skin} if skin else {})})
                tools, outputs = [], []
            elif m.type == "tool":
                outputs.append(str(m.content))
            elif m.type == "ai":
                tools += [{"name": c["name"], "args": c["args"]} for c in getattr(m, "tool_calls", None) or []]
                if m.text:
                    out.append({"role": "assistant", "text": m.text, **({"tool_calls": tools} if tools else {})})
                    if self._cards is not None and outputs:
                        wanted[len(out) - 1] = mentioned_products(outputs, m.text)
                    tools, outputs = [], []
        cards = self._lookup_cards([n for names in wanted.values() for n in names])     # MỘT lần tra cho cả hội thoại
        for index, names in wanted.items():
            items = [cards[n] for n in names if n in cards]
            if items:
                out[index]["products"] = items
        interrupts = getattr(state, "interrupts", ()) or ()
        return {"thread_id": thread_id, "messages": out, "pending": {"actions": clean_actions(interrupts)} if interrupts else None}

    def list_threads(self, owner: str) -> list[dict]:
        """Các hội thoại gần đây của chủ thể này (mới nhất trước) cho thanh "Gần đây"."""
        return self._threads.list(owner) if self._threads is not None else []

    def delete_thread(self, owner: str, thread_id: str) -> bool:
        """Xoá một hội thoại của chủ thể này: dòng mục lục + toàn bộ checkpoint. False nếu không có hội thoại như vậy."""
        key = thread_key(owner, thread_id)
        if self._locks.is_busy(key):
            raise AppError("THREAD_BUSY", THREAD_BUSY_REPLY, 409)
        listed = self._threads.delete(owner, thread_id) if self._threads is not None else False
        had_state = bool((self._state(owner, thread_id).values or {}).get("messages"))
        saver = getattr(self.agent, "checkpointer", None)
        if had_state and hasattr(saver, "delete_thread"):
            saver.delete_thread(key)
        return listed or had_state

    def _touch_thread(self, owner: str, thread_id: str, message: str) -> None:
        """Mục lục hội thoại là phần phụ: ghi hỏng thì chỉ ghi log, lượt chat vẫn chạy."""
        if self._threads is None or not message:
            return
        try:
            self._threads.touch(owner, thread_id, message)
        except Exception as exc:
            log.warning(f"🗂  không ghi được mục lục hội thoại ({type(exc).__name__}: {exc})")

    def stream_turn(self, message: str, *, owner: str, customer_id: str | None, thread_id: str | None = None,
                    remember: bool = True, skin_analysis_id: str | None = None,
                    customer_token: str | None = None) -> Iterator[ChatEvent]:
        """Một tin nhắn của khách -> luồng sự kiện. Thread đang dừng ở thẻ xác nhận thì tin nhắn là câu trả lời cho thẻ.
        `skin_analysis_id`: tin nhắn do thẻ Phân tích da gửi — lưu kèm tin nhắn để `thread_view` dựng lại thẻ.
        `customer_token`: token khách của request (chỉ nằm trong runtime context của lượt, không vào state / prompt / log)."""
        return self._stream(owner, customer_id, thread_id, message=message, decision=None, remember=remember,
                            extra={"skin_analysis_id": skin_analysis_id} if skin_analysis_id else {}, token=customer_token)

    def stream_decision(self, decision: str, message: str | None = None, *, owner: str, customer_id: str | None,
                        thread_id: str, customer_token: str | None = None) -> Iterator[ChatEvent]:
        """Khách bấm nút trên thẻ xác nhận (`approve` | `reject`) -> luồng sự kiện của phần việc còn lại. Tool ghi chạy ở
        lượt này nên cần token khách của CHÍNH request xác nhận."""
        d = {"type": "approve"} if decision == "approve" else reject_decision(message)
        return self._stream(owner, customer_id, thread_id, message=message or "", decision=d, remember=False, token=customer_token)

    def _stream(self, owner, customer_id, thread_id, *, message, decision, remember, extra=None, token=None) -> Iterator[ChatEvent]:
        thread_id = thread_id or new_thread_id()
        key = thread_key(owner, thread_id)
        if not self._locks.claim(key):
            yield ChatEvent("meta", {"thread_id": thread_id})
            yield ChatEvent("error", {"code": "THREAD_BUSY", "message": THREAD_BUSY_REPLY})
            return
        # Lượt chạy trong một luồng riêng và đẩy sự kiện qua queue: khách đóng kết nối giữa chừng thì generator này bị đóng,
        # nhưng lượt vẫn chạy tới cùng (một thao tác ghi đã được duyệt không được bỏ dở nửa chừng).
        q: queue.Queue = queue.Queue()
        try:
            threading.Thread(target=self._drive, name="chat-turn", args=(q, key, customer_id, thread_id, message, decision, remember, extra or {}, token)).start()
        except BaseException:
            self._locks.release(key)
            raise
        if decision is None:
            self._touch_thread(owner, thread_id, message)
        yield ChatEvent("meta", {"thread_id": thread_id})      # sau khi lượt đã chạy: đóng kết nối ngay lúc này cũng không bỏ dở nó
        while (item := q.get()) is not _DONE:
            yield item

    def _drive(self, q: queue.Queue, key, customer_id, thread_id, message, decision, remember, extra, token=None) -> None:
        """Chạy lượt trong luồng riêng. Sự kiện kết thúc (`final` / `error`) chỉ được phát SAU khi đã trả quyền chạy của thread,
        nên khách nhận được nó là gửi tin kế tiếp được ngay."""
        ending = ChatEvent("error", {"code": "AGENT_ERROR", "message": ERROR_REPLY})
        try:
            ending = self._turn(q, key, customer_id, thread_id, message, decision, remember, extra, token)
        except Exception as exc:                          # lỗi giữa chừng (kể cả model quá hạn) -> sự kiện `error`, không làm vỡ kết nối
            log.exception(f"lượt chat lỗi ({type(exc).__name__})")
        finally:
            self._locks.release(key)
            q.put(ending)
            q.put(_DONE)

    def _turn(self, q: queue.Queue, key, customer_id, thread_id, message, decision, remember, extra, token=None) -> ChatEvent:
        """Một lượt: đẩy các sự kiện trung gian vào `q`, trả về sự kiện kết thúc."""
        started = time.perf_counter()
        agent, config = self.agent, self._config(key, customer_id)
        state0 = agent.get_state(config)
        pending = getattr(state0, "interrupts", ()) or ()
        turn = _Turn()
        if decision is not None and not pending:
            return ChatEvent("error", {"code": "NO_PENDING_CONFIRMATION", "message": "Không có thao tác nào đang chờ xác nhận."})
        if pending:
            chosen = decision if decision is not None else decision_from_reply(message, pending_tools(pending))
            log.info(f"✋ khách trả lời thẻ xác nhận -> {chosen['type']}")
            graph_input = resume_command(pending, chosen)
        else:
            # Trường thêm (ví dụ skin_analysis_id) vào additional_kwargs của HumanMessage: không gửi cho model, chỉ để dựng lại trang.
            graph_input = {"messages": [{"role": "user", "content": message, **extra}]}
        context = CustomerContext(customer_id=customer_id, customer_token=token if customer_id else None)

        with get_usage_metadata_callback() as usage_cb, collect_runs() as runs_cb:
            for part in agent.stream(graph_input, config, context=context, stream_mode=["updates", "custom"], version="v2"):
                for event in self._translate(part["type"], part["data"], turn):
                    q.put(event)
            state = agent.get_state(config)

        messages = (state.values or {}).get("messages") or []
        interrupts = getattr(state, "interrupts", ()) or ()
        made = messages_of_turn(messages)
        if interrupts:                                    # dừng chờ khách: câu trả lời = nội dung thẻ, KHÔNG có token
            answer = "\n\n".join(a["description"] for a in clean_actions(interrupts))
        else:
            answer = messages[-1].text if messages else ""
            for piece in chunk_answer(answer):            # chỉ câu trả lời CUỐI đã qua mọi guard mới tới khách
                q.put(ChatEvent("token", {"text": piece}))
            if self._cards is not None:                   # thẻ của các sản phẩm tool đã trả về VÀ câu trả lời có nhắc tới
                names = mentioned_products([str(m.content) for m in made if m.type == "tool"], answer)
                cards = self._lookup_cards(names)
                items = [cards[n] for n in names if n in cards]
                if items:
                    q.put(ChatEvent("products", {"items": items}))
            if (remember and customer_id and self._write_memory is not None and not pending
                    and any(m.type == "ai" and getattr(m, "usage_metadata", None) for m in made)):
                _memory_pool().submit(_remember, self._write_memory, customer_id, message, answer)
        by_model = usage_by_model(usage_cb.usage_metadata)
        root = runs_cb.traced_runs[0].id if get_settings().langsmith_tracing and runs_cb.traced_runs else None
        return ChatEvent("final", {"thread_id": thread_id, "answer": answer, "interrupted": bool(interrupts), "usage": by_model,
                                   "cost_usd": cost_usd(by_model), "ms": int((time.perf_counter() - started) * 1000),
                                   "run_id": str(root) if root else None})

    def _lookup_cards(self, names: list[str]) -> dict[str, dict]:
        """Thẻ sản phẩm là phần phụ: tra hỏng thì ghi log và coi như không có thẻ, không bao giờ làm hỏng câu trả lời."""
        if self._cards is None or not names:
            return {}
        try:
            return self._cards(list(dict.fromkeys(names)))
        except Exception as exc:
            log.warning(f"🖼  không lấy được thẻ sản phẩm ({type(exc).__name__}: {exc})")
            return {}

    def _translate(self, mode: str, chunk, turn: _Turn) -> list[ChatEvent]:
        """Một phần của `agent.stream(stream_mode=["updates", "custom"], version="v2")` -> các sự kiện.
        `custom` là sự kiện do middleware tự phát (tầng guard nào trả lời, Evaluator chấm gì); `updates` là kết quả của từng node."""
        if mode == "custom":
            if isinstance(chunk, dict) and chunk.get("type") == "guard":
                return [ChatEvent("guard", {"tier": chunk["tier"], "group": chunk["group"]})]
            if isinstance(chunk, dict) and chunk.get("type") == "evaluator":
                return [ChatEvent("evaluator", {"kind": chunk["kind"], "verdict": chunk["verdict"]})]
            if isinstance(chunk, dict) and chunk.get("type") == "stage":
                return [ChatEvent("stage", {k: chunk[k] for k in ("name", "status", "ms") if k in chunk})]
            return []
        if mode != "updates":
            return []
        events = []
        for node, update in chunk.items():
            if node == "__interrupt__":
                events.append(ChatEvent("interrupt", {"actions": clean_actions(update)}))
            elif node in ("model", "HumanInTheLoopMiddleware.after_model") and update:
                rejected = {m.tool_call_id for m in update.get("messages", []) if m.type == "tool"}     # khách từ chối: HITL trả ToolMessage thay vì chạy
                for m in update.get("messages", []):
                    for call in getattr(m, "tool_calls", None) or []:
                        if call["id"] in rejected:
                            continue
                        # tool ghi chưa chạy khi model vừa chọn nó (còn chờ khách duyệt): tool_start phát khi khách đã duyệt
                        if call["id"] in turn.started or (node == "model" and call["name"] in WRITE_TOOLS):
                            continue
                        turn.started[call["id"]] = (call["name"], time.perf_counter())
                        events.append(ChatEvent("tool_start", {"id": call["id"], "name": call["name"], "args": call["args"]}))
            elif node == "tools" and update:
                for m in update.get("messages", []):
                    begun = turn.started.get(getattr(m, "tool_call_id", None))
                    if begun is None:
                        continue
                    ok = getattr(m, "status", "success") != "error" and not str(m.content).startswith(TOOL_FAILURE_MARKS)
                    events.append(ChatEvent("tool_end", {"id": m.tool_call_id, "name": begun[0], "ok": ok,
                                                         "ms": int((time.perf_counter() - begun[1]) * 1000)}))
        return events


@lru_cache
def get_chat_service() -> ChatService:
    """ChatService mặc định theo cấu hình: agent mặc định + memory-writer khi lớp `memory` bật."""
    from chatbot.agent.builder import get_agent
    from chatbot.agent.features import features
    from chatbot.memory.writer import write_memory

    feats = features()
    return ChatService(get_agent(), write_memory=write_memory if "memory" in feats else None, config_tag=config_tag(feats))
