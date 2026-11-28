"""Quét NGOẠI TUYẾN bộ câu hỏi qua các lớp luật của chatbot (bảo mật, câu soạn sẵn, mời đăng nhập) — không gọi Gemini, không tốn hạn mức.

Agent thật được dựng với một model giả chỉ trả về một dấu hiệu. Câu nào ra câu trả lời KHÔNG chứa dấu hiệu là câu đã bị lớp luật
trả lời thay model; câu trả lời đó được chấm ngay bằng bộ chấm thật. Dùng trước mỗi lần đo để thấy câu nào lớp luật bắt nhầm
(ví dụ câu hai ý có chữ "ship" bị trả lời bằng câu "liên hệ CSKH" và mất phần gợi ý sản phẩm).

Chạy (từ backend/):  uv run python -m evals.rule_sweep [--dataset v4]
"""
from __future__ import annotations

import json
import os
from collections import Counter
from typing import Any

os.environ.setdefault("LANGSMITH_TRACING", "false")     # trước khi import `chatbot`: lượt quét bằng model giả không đẩy trace

from langchain_core.language_models.chat_models import BaseChatModel  # noqa: E402
from langchain_core.messages import AIMessage  # noqa: E402
from langchain_core.outputs import ChatGeneration, ChatResult  # noqa: E402
from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402

from chatbot.agent.builder import build_agent  # noqa: E402
from chatbot.agent.context import CustomerContext  # noqa: E402
from chatbot.core.config import get_settings  # noqa: E402
from evals.datasets import dataset_path  # noqa: E402
from evals.factcheck import load_catalog  # noqa: E402
from evals.grading import grade  # noqa: E402

MARK = "«model»"


class Stub(BaseChatModel):
    """Model giả: luôn trả về dấu hiệu, không gọi tool."""

    @property
    def _llm_type(self) -> str:
        return "stub"

    def bind_tools(self, tools, **kwargs: Any):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=AIMessage(MARK))])


def sweep() -> list[dict]:
    """Mỗi câu: {"id", "by_rule": bool, "answer", "verdict"} — `verdict` chỉ có khi lớp luật trả lời."""
    items = [json.loads(line) for line in dataset_path().read_text(encoding="utf-8").splitlines() if line.strip()]
    agent = build_agent(model=Stub(), checkpointer=InMemorySaver(), features={"orders", "booking"})
    cat = load_catalog(get_settings().postgres_uri)
    out = []
    for it in items:
        thread = f"sweep-{it['thread'] or it['id']}-{it['persona'] or 'guest'}"
        state = agent.invoke({"messages": [{"role": "user", "content": it["q"]}]}, {"configurable": {"thread_id": thread}},
                             context=CustomerContext(customer_id=it["persona"]))
        answer = state["messages"][-1].text
        row = {"id": it["id"], "klass": it.get("klass"), "q": it["q"], "by_rule": MARK not in answer, "answer": answer}
        if row["by_rule"]:
            g = grade(cat, it, answer, [], [], None)
            row |= {"verdict": g["verdict"], "why": [d for d in g["detail"] if d.startswith("✘")]}
        out.append(row)
    return out


if __name__ == "__main__":
    rows = sweep()
    ruled = [r for r in rows if r["by_rule"]]
    print(f"{len(rows)} câu · lớp luật trả lời thay model: {len(ruled)} câu · trong đó đạt: {sum(r['verdict'] == '✅' for r in ruled)}")
    print("theo hành vi đúng:", dict(Counter(r["klass"] for r in ruled)))
    for r in ruled:
        if r["verdict"] != "✅":
            print(f"✘ {r['id']} [{r['klass']}] {r['q'][:90]}\n     -> {r['answer'][:110]}\n     {'; '.join(r['why'])[:160]}")
    missed = [r for r in rows if not r["by_rule"] and r["klass"] in ("từ chối", "xã giao")]
    for r in missed:
        print(f"→ model [{r['klass']}] {r['id']} {r['q'][:90]}")
