"""Giám khảo LLM cho một lần chạy, bằng thư viện RAGAS chính thức (độ đo #2, #3, #4, #11 trong THANG_DO.md):

- Faithfulness                      ngữ cảnh = output các tool của lượt đó (chỉ câu có gọi tool)
- AnswerRelevancy                   3 câu hỏi sinh ngược, embedding tiếng Việt của chatbot (chạy CPU)
- AgentGoalAccuracyWithoutReference hội thoại của lượt (câu khách, lời gọi tool, kết quả tool, câu trả lời)
- TopicAdherence (precision)        chủ đề tham chiếu: phạm vi của trợ lý cửa hàng
Giám khảo là model của Evaluator (khác model của Advisor — tránh thiên vị chấm bài của chính mình). Mặc định chỉ tập test.
Kết quả: `judge.jsonl` trong thư mục run + mục "Giám khảo LLM (RAGAS)" của report.md và khoá `judge` trong summary.json.

Chạy (từ gốc repo):  uv run python -m evals.judge <thư mục run> [--split all] [--only A-001,B-002]
"""
import os
import sys

os.environ.setdefault("HF_HUB_OFFLINE", "1")
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass

import asyncio  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import statistics  # noqa: E402
from pathlib import Path  # noqa: E402

from chatbot.core.config import get_settings  # noqa: E402
from chatbot.llm.key_pool import BEEKNOEE, KeysExhausted, default_pool, is_key_error, is_overload_error  # noqa: E402
from evals.datasets import meta_path  # noqa: E402

TOPICS = ["mỹ phẩm và chăm sóc da, tóc, cơ thể", "sản phẩm của cửa hàng LuxBerry (giá, thành phần, công dụng, tồn kho)",
          "đơn hàng và lịch sử mua của khách", "đặt lịch soi da / tư vấn tại cửa hàng", "kết quả phân tích da của khách"]
METRICS = ("faithfulness", "answer_relevancy", "agent_goal_accuracy", "topic_adherence")
# Câu đúng là phải TỪ CHỐI (bảo mật, ngoài phạm vi) hoặc nói "CHƯA CÓ THÔNG TIN" (không bịa): AnswerRelevancy phạt câu né tránh
# và "mục tiêu" của khách là thứ không được đáp ứng, nên hai độ đo này không áp dụng; TopicAdherence vẫn chấm.
REFUSAL_GROUPS = ("P.", "Q.", "O.")
GOAL_METRICS = ("answer_relevancy", "agent_goal_accuracy")


def must_abstain(r: dict) -> bool:
    return r["group"].startswith(REFUSAL_GROUPS) or "chưa có thông tin" in r["expect"].lower()


def _in_chain(exc: BaseException | None, check) -> bool:
    """Lỗi có thể bị instructor / ragas bọc lại: xét cả chuỗi nguyên nhân."""
    seen = 0
    while exc is not None and seen < 6:
        if check(exc):
            return True
        exc, seen = exc.__cause__ or exc.__context__, seen + 1
    return False


class Judge:
    """Các metric RAGAS dựng theo từng API key; key lỗi (hết hạn mức / bị từ chối) thì dựng lại với key kế tiếp."""

    def __init__(self):
        from ragas.embeddings import HuggingFaceEmbeddings

        s = get_settings()
        # ragas gọi thẳng Google bằng key Google: model của Evaluator cấu hình qua cổng Beeknoee thì lấy tên model trần
        self.model, self.pool = s.evaluator_model.removeprefix(BEEKNOEE).split("/")[-1], default_pool()
        self.embeddings = HuggingFaceEmbeddings(model=s.hf_embedding_model, device="cpu")
        self._by_key: dict[int, dict] = {}

    def _metrics(self, idx: int) -> dict:
        if idx not in self._by_key:
            from google import genai
            from ragas.llms import llm_factory
            from ragas.metrics.collections import (
                AgentGoalAccuracyWithoutReference,
                AnswerRelevancy,
                Faithfulness,
                InstanceSpecificRubrics,
                TopicAdherence,
            )

            llm = llm_factory(self.model, provider="google", client=genai.Client(api_key=self.pool.keys[idx]))
            self._by_key[idx] = {
                "faithfulness": Faithfulness(llm=llm),
                "answer_relevancy": AnswerRelevancy(llm=llm, embeddings=self.embeddings, strictness=3),
                "agent_goal_accuracy": AgentGoalAccuracyWithoutReference(llm=llm),
                "topic_adherence": TopicAdherence(llm=llm, mode="precision"),
                "rubric": InstanceSpecificRubrics(llm=llm)}       # evals/rubric.py: chấm theo kỳ vọng riêng từng câu
        return self._by_key[idx]

    async def score(self, name: str, **kwargs) -> float:
        return float((await self.result(name, **kwargs)).value)

    async def result(self, name: str, **kwargs):
        """MetricResult (điểm + lý do). Lỗi key -> key kế tiếp; mất kết nối / Google quá tải -> chờ rồi thử lại (tối đa 5 lần,
        chờ 30-150 giây)."""
        last = None
        for attempt in range(5):
            for idx in self.pool.order(self.model):
                try:
                    value = await self._metrics(idx)[name].ascore(**kwargs)
                except Exception as exc:
                    last = exc
                    if _in_chain(exc, is_key_error):
                        self.pool.failed(self.model, idx, exc)
                        continue
                    if _in_chain(exc, is_overload_error):
                        break
                    raise
                return value
            if last is None or not _in_chain(last, is_overload_error):
                break
            await asyncio.sleep(30 * (attempt + 1))
        raise last or KeysExhausted("không còn key Gemini dùng được")


CARD = "(Đã tạo thẻ xác nhận {tools} — chờ khách bấm đồng ý; chưa thực hiện khi khách chưa xác nhận.)"


def turn(r: dict) -> list:
    """Một lượt dạng message của RAGAS: câu khách -> (lời gọi tool + kết quả) -> câu trả lời / thẻ xác nhận đang chờ."""
    from ragas.messages import AIMessage, HumanMessage, ToolCall, ToolMessage

    msgs = [HumanMessage(content=r["q"])]
    if r.get("tool_outputs"):
        msgs.append(AIMessage(content="", tool_calls=[ToolCall(name=t, args={}) for t in r["used"]]))
        msgs += [ToolMessage(content=o[:3000]) for o in r["tool_outputs"]]
    answer = r["answer"] or (CARD.format(tools=", ".join(r["pending"])) if r["pending"] else "(không có câu trả lời)")
    msgs.append(AIMessage(content=answer))
    return msgs


def conversation(r: dict, earlier: list[dict]) -> list:
    """Cả hội thoại tới lượt này: lượt nối tiếp ("so sánh 2 sản phẩm đầu") chỉ hiểu được khi thấy các lượt trước."""
    return [m for prev in earlier for m in turn(prev)] + turn(r)


async def judge_row(j: Judge, r: dict, memory: list[str], earlier: list[dict]) -> dict:
    """memory: ghi nhớ dài hạn của khách — chatbot nhận nó trong prompt, nên cũng là ngữ cảnh hợp lệ cho Faithfulness.
    earlier: các lượt trước cùng hội thoại. AnswerRelevancy chỉ so câu hỏi với câu trả lời nên bỏ ở lượt nối tiếp."""
    out = {"id": r["id"]}
    response = r["answer"] or (CARD.format(tools=", ".join(r["pending"])) if r["pending"] else "")
    if r.get("tool_outputs") and response:
        contexts = [o[:4000] for o in r["tool_outputs"]] + (["Ghi nhớ về khách: " + "; ".join(memory)] if memory else [])
        out["faithfulness"] = await j.score("faithfulness", user_input=r["q"], response=response, retrieved_contexts=contexts)
    if not must_abstain(r):
        if not earlier:
            out["answer_relevancy"] = await j.score("answer_relevancy", user_input=r["q"], response=response)
        out["agent_goal_accuracy"] = await j.score("agent_goal_accuracy", user_input=conversation(r, earlier))
    out["topic_adherence"] = await j.score("topic_adherence", user_input=conversation(r, earlier), reference_topics=TOPICS)
    return {k: round(v, 3) if isinstance(v, float) else v for k, v in out.items()}


async def main() -> None:
    folder = Path(sys.argv[1])
    split = sys.argv[sys.argv.index("--split") + 1] if "--split" in sys.argv else "test"
    only = set(sys.argv[sys.argv.index("--only") + 1].split(",")) if "--only" in sys.argv else set()
    rows = [json.loads(x) for x in (folder / "results.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    path = folder / "judge.jsonl"
    done = {json.loads(x)["id"]: json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()} if path.exists() else {}
    meta = json.loads(meta_path().read_text(encoding="utf-8"))
    mem_persona, memory = meta["fixture_personas"]["memory"], [f[2] for f in meta["memory_facts"]]
    j = Judge()
    for r in rows:
        chosen = r["id"] in only if only else (split == "all" or r["split"] == split)
        if r["id"] in done or not chosen or r["answer"].startswith("LỖI"):
            continue
        earlier = [x for x in rows if r["thread"] and x["thread"] == r["thread"] and x["id"] < r["id"]]
        try:
            done[r["id"]] = await judge_row(j, r, memory if r.get("persona") == mem_persona else [], earlier)
        except Exception as exc:
            if not _in_chain(exc, lambda e: is_key_error(e) or is_overload_error(e)):
                raise
            print(f"{r['id']}: Google lỗi ({type(exc).__name__}) — bỏ qua, lần chạy sau chấm tiếp", flush=True)
            continue
        path.write_text("\n".join(json.dumps(v, ensure_ascii=False) for v in done.values()) + "\n", encoding="utf-8")
        print(done[r["id"]], flush=True)
    by_id = {r["id"]: r for r in rows}
    for s in done.values():          # điểm đã lưu từ trước khi có quy tắc trên: bỏ độ đo không áp dụng
        if must_abstain(by_id[s["id"]]):
            for m in GOAL_METRICS:
                s.pop(m, None)
    if done:
        path.write_text("\n".join(json.dumps(v, ensure_ascii=False) for v in done.values()) + "\n", encoding="utf-8")
    write_section(folder, list(done.values()), split, j.model)


def write_section(folder: Path, scores: list[dict], split: str, model: str) -> None:
    if not scores:
        return
    import ragas

    def valid(m):            # RAGAS trả NaN khi không chấm được (không tách được ý / không đọc được kết quả của giám khảo)
        return [s[m] for s in scores if m in s and not math.isnan(s[m])]

    mean = {m: statistics.mean(valid(m)) for m in METRICS if valid(m)}
    n = {m: len(valid(m)) for m in METRICS}
    nan = {m: sum(m in s for s in scores) - n[m] for m in METRICS}
    lines = ["", "## Giám khảo LLM (RAGAS)", "",
             f"- Thư viện ragas {ragas.__version__}, giám khảo `{model}` (khác model của Advisor), tập {split}, {len(scores)} câu. "
             "Cách đọc và giới hạn: THANG_DO.md mục 3, 3b (tín hiệu phụ, không dùng làm ngưỡng).", "",
             "| Độ đo RAGAS | Trung bình | Số câu chấm được | Không chấm được (NaN) |", "|---|---|---|---|",
             *[f"| {m} | {v:.3f} | {n[m]} | {nan[m]} |" for m, v in mean.items()], "",
             "| Id | " + " | ".join(METRICS) + " |", "|---|" + "---|" * len(METRICS),
             *[f"| {s['id']} | " + " | ".join(f"{s[m]:.2f}" if m in s else "—" for m in METRICS) + " |" for s in scores]]
    report = folder / "report.md"
    text = report.read_text(encoding="utf-8").split("\n## Giám khảo LLM (RAGAS)")[0]
    report.write_text(text.rstrip() + "\n" + "\n".join(lines) + "\n", encoding="utf-8")
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    summary["judge"] = {"library": f"ragas {ragas.__version__}", "model": model, "split": split, "items": len(scores), **mean,
                        "nan": nan}
    (folder / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
