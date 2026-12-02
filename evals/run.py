"""Chạy bộ đánh giá trên agent thật (model thật, dữ liệu thật) và lưu kết quả theo từng lần chạy.

Mỗi lần chạy là một thư mục `evals/runs/<ngày>_<tên>/`:
  results.jsonl   mỗi dòng một câu: câu hỏi, câu trả lời, tool, chấm, thời gian, token, chi phí
  summary.json    độ đo + thông tin phiên bản (dataset, model, tính năng)
  report.md       bảng cho người đọc
`evals/runs/README.md` là bảng xếp các lần chạy.

Chạy (từ gốc repo):
  uv run python -m evals.run --tag goc                      # tập dev (mặc định); chạy lại cùng lệnh = tiếp tục
  uv run python -m evals.run --tag goc --until-done         # hết hạn mức key thì ngủ tới giờ làm mới rồi tự chạy tiếp
  uv run python -m evals.run --tag chot --full-pipeline     # câu bị bỏ qua bước Evaluator (Google quá tải) thì chạy lại sau
  uv run python -m evals.run --tag chot --full-pipeline --full-until 2026-11-24T23:59   # quá giờ này thì thôi chờ Evaluator
  uv run python -m evals.run --tag chot --split all         # cả dev + test (chỉ lúc chốt)
  uv run python -m evals.run --tag thu --only B-001,E-001   # vài câu
  uv run python -m evals.run --regrade evals/runs/<run>     # chấm lại bằng bộ chấm hiện hành, không gọi model
  uv run python -m evals.run --compare <run A> <run B>      # bảng so sánh -> evals/runs/compare_<A>_vs_<B>.md
"""
import os
import sys

# Đặt TRƯỚC khi import `chatbot` (Settings đọc môi trường một lần): thư đặt lịch chỉ ghi file, embedding chạy CPU.
os.environ.setdefault("BOOKING_NOTIFY_MODE", "dry_run")
os.environ.setdefault("EMBEDDING_DEVICE", "cpu")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("LANGSMITH_TRACING", "false")
from evals import ROUTE_VAR, use_free_models, use_local_bff  # noqa: E402

use_local_bff()                                                      # BFF ở 127.0.0.1:3300 khi .env chưa khai SHOP_API_URL
# --free-first: key Google miễn phí trước; hết hạn mức ngày thì until_done chạy tiếp bằng cấu hình .env (Beeknoee trước)
FREE_MODELS = use_free_models() if "--free-first" in sys.argv and os.environ.get(ROUTE_VAR) != "paid" else None
ROUTE = "free" if FREE_MODELS else ("paid" if os.environ.get(ROUTE_VAR) == "paid" else "config")
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass

import json  # noqa: E402
import logging  # noqa: E402
import math  # noqa: E402
import re  # noqa: E402
import statistics  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402
import uuid  # noqa: E402
from datetime import datetime, timedelta, timezone  # noqa: E402
from pathlib import Path  # noqa: E402

from langchain_core.callbacks import BaseCallbackHandler, get_usage_metadata_callback  # noqa: E402

from chatbot.core.config import get_settings  # noqa: E402
from chatbot.llm.key_pool import next_quota_reset  # noqa: E402
from evals.datasets import dataset_path, meta_path  # noqa: E402

HERE = Path(__file__).resolve().parent
RUNS = HERE / "runs"
DATASET = dataset_path()
FEATURES = {"rotate_keys", "evaluator", "orders", "booking"}       # như bản chạy thật, trừ checkpoint Postgres và memory-writer
USD_TO_VND = 26_210                                                  # tỉ giá quy đổi cố định của bộ đánh giá
QUOTA_EXIT = 3                                                       # mã thoát khi mọi key hết hạn mức ngày
INCOMPLETE_EXIT = 4                                                  # mã thoát khi còn câu chưa có kết quả (lỗi hạ tầng)
SHOP_DOWN = re.compile(r"\[(?:SHOP_UNAVAILABLE|SETTINGS_UNAVAILABLE)\]")   # tool đặt lịch: BFF / dịch vụ booking của cửa hàng không trả lời
args = sys.argv[1:]
logging.getLogger("neo4j").setLevel(logging.ERROR)


def log(msg: str) -> None:
    print(f"{datetime.now():%H:%M:%S} {msg}", flush=True)


def arg(flag: str, default=None):
    return args[args.index(flag) + 1] if flag in args else default


def load_dataset() -> list[dict]:
    return [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip()]


class GeminiTimer(BaseCallbackHandler):
    """Tách thời gian: lời gọi Gemini thành công (`model`) và lời gọi lỗi (`lost` — key hết hạn mức / Google quá tải, bị trừ khỏi
    số đo chính vì không phải thời gian xử lý của chatbot)."""

    def __init__(self):
        self.started, self.model, self.lost, self.errors = {}, 0.0, 0.0, 0

    def on_chat_model_start(self, serialized, messages, *, run_id, **kw):
        self.started[run_id] = time.time()

    def on_llm_end(self, response, *, run_id, **kw):
        if (t := self.started.pop(run_id, None)) is not None:
            self.model += time.time() - t

    def on_llm_error(self, error, *, run_id, **kw):
        if (t := self.started.pop(run_id, None)) is not None:
            self.lost += time.time() - t
            self.errors += 1


# dữ liệu thử (fixture)
def setup_fixtures(meta: dict) -> None:
    """Ghi nhớ thử (nhóm R) và hai lần phân tích da giả lập (nhóm M, N) — ghi thẳng vào graph, xoá ở `drop_fixtures`."""
    from chatbot.knowledge.client import get_embeddings, get_graph
    from chatbot.knowledge.cypher.skin import UPSERT_SKIN_ANALYSIS
    from chatbot.memory.queries import MEM_ABOUT, MEM_EPISODE, MEM_FACT, ensure_memory_schema
    from chatbot.skin.routine import build_skin_routine
    from chatbot.skin.store import routine_brief

    drop_fixtures(meta)
    g, emb = get_graph(), get_embeddings()
    ensure_memory_schema()
    now = datetime.now(timezone.utc).isoformat()
    eid = f"EP-eval-{uuid.uuid4().hex[:8]}"
    g.query(MEM_EPISODE, params={"customer_id": meta["fixture_personas"]["memory"], "eid": eid, "at": now, "user_text": "(bộ đánh giá)"})
    for kind, topic, text, abouts in meta["memory_facts"]:
        fid = f"UF-eval-{uuid.uuid4().hex[:8]}"
        g.query(MEM_FACT, params={"eid": eid, "fid": fid, "kind": kind, "topic": topic, "text": text, "confidence": 1.0, "at": now,
                                  "embedding": [float(x) for x in emb.embed_query(text)]})
        g.query(MEM_ABOUT, params={"fid": fid, "abouts": abouts})
    skin_types = ["Da dầu/Hỗn hợp dầu", "Da mụn"]
    routine = build_skin_routine(g, skin_types, ["acne", "oil"], 400_000)
    for aid, when, total, level in (("SA-EVAL-000001", "2026-10-20T09:00:00+07:00", 46, "vừa"),
                                    ("SA-EVAL-000002", "2026-11-15T09:00:00+07:00", 18, "nhẹ")):
        g.query(UPSERT_SKIN_ANALYSIS, params={
            "customer_id": meta["fixture_personas"]["skin"], "analysis_id": aid, "created_at": when, "display_type": "Da hỗn hợp thiên dầu",
            "skin_types": skin_types, "concerns": [f"Mụn trứng cá ({level})", "Dầu thừa vùng chữ T (vừa)"], "acne_total": total,
            "acne_level": level, "summary": f"Kết quả tham khảo: da hỗn hợp thiên dầu, mụn trứng cá mức {level}.",
            "routine": routine_brief(routine), "notes": routine["notes"], "photo_notes": [], "views": 3})


def drop_fixtures(meta: dict) -> None:
    from chatbot.knowledge.client import get_graph
    from chatbot.memory.writer import forget_customer

    forget_customer(meta["fixture_personas"]["memory"])
    get_graph().query("MATCH (s:SkinAnalysis) WHERE s.id STARTS WITH 'SA-EVAL-' DETACH DELETE s")


# hỏi agent
def ask(agent, question: str, persona: str | None, thread_id: str) -> dict:
    from collections import Counter

    from chatbot.agent.context import CustomerContext
    from chatbot.agent.middleware.grounding_guard import regenerations
    from chatbot.chat.usage import cost_usd, usage_by_model
    from chatbot.core.security import create_access_token
    from chatbot.evaluator.service import stats

    timer = GeminiTimer()
    before, guards_before = dict(stats), Counter(regenerations)
    # Như lượt chat thật qua BFF: khách đã đăng nhập mang token của chính mình (tool đặt lịch chuyển tiếp token này cho cửa hàng).
    # Thiếu token thì mọi tool đặt lịch của khách đăng nhập chỉ trả "phiên đăng nhập đã hết hạn".
    context = CustomerContext(customer_id=persona, customer_token=create_access_token(persona) if persona else None)
    t0 = time.time()
    with get_usage_metadata_callback() as cb:
        out = agent.invoke({"messages": [{"role": "user", "content": question}]},
                           {"configurable": {"thread_id": thread_id}, "recursion_limit": 60, "callbacks": [timer]},
                           context=context)
        usage = usage_by_model(dict(cb.usage_metadata))
    elapsed = time.time() - t0
    msgs = out["messages"]
    turn = msgs[max(k for k, m in enumerate(msgs) if m.type == "human") + 1:]
    done = {getattr(m, "tool_call_id", None) for m in turn if m.type == "tool"}
    calls = [{"name": c["name"], "args": c["args"]} for m in turn for c in (getattr(m, "tool_calls", None) or []) if c["id"] in done]
    used = [c["name"] for c in calls]
    pending = [a.get("name", "") for i in out.get("__interrupt__", ()) for a in (i.value or {}).get("action_requests", [])]
    answer = next((m.text for m in reversed(turn) if m.type == "ai" and m.text), "")
    # căn cứ cho giám khảo và để phát lại bộ chặn: giữ đủ dài để sản phẩm cuối danh sách không bị cắt mất
    outputs = [f"[{m.name}]\n{str(m.content)[:16000]}" for m in turn if m.type == "tool"]
    delta = {k: stats[k] - before[k] for k in stats}
    return {"answer": answer, "used": used, "calls": calls, "pending": pending, "tool_outputs": outputs, "elapsed": round(elapsed - timer.lost, 2),
            "elapsed_total": round(elapsed, 2), "gemini_time": round(timer.model, 2), "gemini_errors": timer.errors,
            "advisor_calls": sum(1 for m in turn if m.type == "ai" and getattr(m, "usage_metadata", None)),
            "evaluator_calls": delta.get("grade", 0) + delta.get("critique", 0), "regenerate": delta.get("regenerate", 0),
            "evaluator_errors": delta.get("error", 0), "guard_regenerations": dict(regenerations - guards_before),
            "tokens": usage, "cost_usd": cost_usd(usage)}


def wait_for_evaluator(s, deadline: float) -> bool:
    """Chờ tới khi model của Evaluator trả lời được một request ngắn, hoặc tới `deadline`. False = mọi model của Evaluator đã hết
    hạn mức ngày."""
    from chatbot.agent.builder import evaluator_models
    from chatbot.llm.factory import make_model
    from chatbot.llm.key_pool import call_rotating, is_key_error, is_overload_error, pool_for

    models = evaluator_models()                                        # EVALUATOR_MODEL có thể là danh sách (model chính, dự phòng)

    def alive() -> list[str]:
        return [m for m in models if not pool_for(m).spent(m)]

    while alive() and time.time() < deadline:
        time.sleep(max(30.0, s.evaluator_pause + 5))                   # Evaluator tự nghỉ `evaluator_pause` giây sau một lỗi quá tải
        for model in alive():
            try:
                call_rotating(pool_for(model), model,
                              lambda key, m=model: make_model(0.0, model=m, api_key=key, timeout=20, max_retries=0),
                              lambda llm: llm.invoke("ok"))
                return True
            except Exception as exc:                                   # noqa: BLE001
                if not (is_key_error(exc) or is_overload_error(exc)):
                    raise
                log(f"      {model} chưa trả lời được ({type(exc).__name__}) — chờ tiếp")
    return bool(alive())


def run_dir_for(tag: str) -> Path:
    """Thư mục của lần chạy `tag`: dùng lại thư mục cũ cùng tên (tiếp tục), không có thì tạo mới theo ngày."""
    old = sorted(RUNS.glob(f"*_{tag}"))
    return old[-1] if old else RUNS / f"{datetime.now():%Y-%m-%d}_{tag}"


def read_results(folder: Path) -> dict[str, dict]:
    path = folder / "results.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] if path.exists() else []
    return {r["id"]: r for r in rows}


def write_results(folder: Path, results: dict[str, dict]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "results.jsonl").write_text("\n".join(json.dumps(results[k], ensure_ascii=False) for k in sorted(results)) + "\n",
                                          encoding="utf-8")


def run(tag: str) -> int:
    from chatbot.agent.builder import build_agent
    from chatbot.llm.factory import advisor_models
    from chatbot.llm.key_pool import is_overload_error, is_quota_error, pool_for
    from evals.factcheck import load_catalog
    from evals.grading import grade

    items = load_dataset()
    meta = json.loads(meta_path().read_text(encoding="utf-8"))
    split, only = arg("--split", "dev"), set(arg("--only", "").split(",")) - {""}
    full_until = datetime.fromisoformat(arg("--full-until")).timestamp() if "--full-until" in args else math.inf

    def full() -> bool:
        return "--full-pipeline" in args and time.time() < full_until
    groups = set(arg("--groups", "").split(",")) - {""}
    chosen = [it for it in items if (split == "all" or it["split"] == split) and (not only or it["id"] in only)
              and (not groups or it["id"][0] in groups)]
    folder = run_dir_for(tag)
    results = {k: v for k, v in read_results(folder).items() if not v.get("infra")}
    for thread in {it["thread"] for it in chosen if it["thread"]}:        # hội thoại thiếu lượt nào thì chạy lại cả hội thoại
        keys = [it["id"] for it in chosen if it["thread"] == thread]
        if not all(k in results for k in keys):
            for k in keys:
                results.pop(k, None)
    todo = [it for it in chosen if it["id"] not in results]
    cat = load_catalog(get_settings().postgres_uri)
    agent = build_agent(features=FEATURES)
    s = get_settings()
    if "--free-first" in args and ROUTE == "config":
        log("      --free-first nhưng .env không có model nào gọi bằng key Google miễn phí — dừng để không tốn tiền ngoài ý muốn")
        return 2
    route = {"free": "key Google miễn phí", "paid": "trả phí — cấu hình .env (Beeknoee trước)",
             "config": "theo .env"}[ROUTE]
    log(f"run {folder.name}: {len(chosen)} câu ({split}), còn {len(todo)} · tuyến: {route} · Advisor {s.gemini_chat_model}"
        f" (dự phòng {s.gemini_fallback_model or '—'}) · Evaluator {s.evaluator_model}")
    threads: dict[str, str] = {}
    prev: dict[str, list[list[str]]] = {}
    for it in chosen:                                                  # lượt đã có kết quả: nhớ sản phẩm để chấm lượt sau
        if it["thread"] and it["id"] in results:
            prev[it["thread"]] = results[it["id"]]["grade"]["products"]
    pool = pool_for(s.gemini_chat_model)
    broken: set[str] = set()                                           # hội thoại có lượt không tính được: bỏ các lượt còn lại, lần sau chạy lại cả hội thoại
    fixtures = any(it.get("fixture") for it in todo)
    if fixtures:
        setup_fixtures(meta)
    try:
        for it in todo:
            if all(pool_for(m).spent(m) for m in advisor_models()):       # model chính VÀ mọi model dự phòng đều hết key
                log("      mọi key của Advisor (cả model dự phòng) hết hạn mức ngày — dừng; --until-done sẽ chạy tiếp")
                return QUOTA_EXIT
            if it["thread"] and it["thread"] in broken:
                continue
            tid = threads.setdefault(it["thread"], f"v4-{uuid.uuid4().hex[:8]}") if it["thread"] else f"v4-{uuid.uuid4().hex[:8]}"
            log(f"[{it['id']}] {it['persona'] or 'guest'}: {it['q'][:70]}")
            out = None
            for attempt in (1, 2, 3):
                try:
                    out = ask(agent, it["q"], it["persona"], tid)
                    break
                except Exception as exc:
                    detail = re.sub(r"AIza[0-9A-Za-z_-]{20,}", "AIza…", f"{type(exc).__name__}: {exc}")[:240]
                    infra = is_quota_error(exc) or is_overload_error(exc)
                    if infra and attempt < 3 and not pool.spent(s.gemini_chat_model):
                        log(f"      Gemini lỗi ({attempt}/3): {detail[:120]} — chờ 60s")
                        time.sleep(60)
                        continue
                    out = {"answer": f"LỖI: {detail}", "used": [], "pending": [], "elapsed": 0.0, "elapsed_total": 0.0,
                           "gemini_time": 0.0, "gemini_errors": 0, "advisor_calls": 0, "evaluator_calls": 0, "regenerate": 0,
                           "evaluator_errors": 0, "tokens": {}, "cost_usd": None, "infra": infra}
                    break
            # Dịch vụ của cửa hàng (BFF / booking) tạm không trả lời: chatbot xin lỗi đúng cách, nhưng câu này không đo được việc nó
            # được viết để đo -> lỗi hạ tầng như Gemini quá tải, chạy lại sau (không tính là câu sai)
            shop_down = next((m.group(0) for o in out.get("tool_outputs", ()) if (m := SHOP_DOWN.search(o))), None)
            if shop_down:
                out = {**out, "infra": True, "answer": f"LỖI: dịch vụ cửa hàng tạm không trả lời ({shop_down})"}
            if out.get("infra"):
                log(f"      🛠 lỗi hạ tầng: {out['answer'][:120]}")
                broken.add(it["thread"])
                continue
            if full() and out["evaluator_errors"]:
                log("      ⏸ bước Evaluator bị bỏ qua — không tính câu này, chờ model của Evaluator rồi chạy lại sau")
                broken.add(it["thread"])
                if not wait_for_evaluator(s, full_until):
                    return QUOTA_EXIT
                continue
            g = grade(cat, it, out["answer"], out["used"], out["pending"], prev.get(it["thread"]))
            if it["thread"]:
                prev[it["thread"]] = g["products"]
            results[it["id"]] = {**{k: it.get(k) for k in ("id", "group", "style", "name_form", "klass", "split", "persona", "thread", "q", "expect",
                                                           "tools")}, **out, "route": ROUTE, "grade": g}
            write_results(folder, results)
            log(f"      {g['verdict']} {out['elapsed']:.1f}s tools={out['used'] + out['pending']} "
                + " · ".join(x for x in g["detail"] if x.startswith("✘"))[:200])
            time.sleep(float(os.getenv("Q_PACE", "1")))
    finally:
        if fixtures:
            drop_fixtures(meta)
        write_results(folder, results)
        report(folder, results, meta)
    return 0 if all(it["id"] in results for it in chosen) else INCOMPLETE_EXIT


# độ đo, báo cáo
def pct(a: float, b: float) -> str:
    return f"{a / b:.1%}" if b else "—"


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Khoảng tin cậy 95 % (Wilson) của tỉ lệ k/n — một lần chạy là một lần lấy mẫu, báo kèm khoảng thay vì chỉ một con số."""
    if not n:
        return 0.0, 0.0
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def quantile(values: list[float], q: float) -> float:
    v = sorted(values)
    return v[min(len(v) - 1, int(round(q * (len(v) - 1))))] if v else 0.0


def metrics(rows: list[dict]) -> dict:
    timed = [r for r in rows if r["advisor_calls"] or r["evaluator_calls"]]
    el = [r["elapsed"] for r in timed]
    costs = [r["cost_usd"] for r in rows if r["cost_usd"] is not None]
    passed = sum(r["grade"]["verdict"] == "✅" for r in rows)
    tok_in = [sum(u["input_tokens"] for u in r["tokens"].values()) for r in rows if r["tokens"]]
    tok_out = [sum(u["output_tokens"] for u in r["tokens"].values()) for r in rows if r["tokens"]]
    tok_cache = [sum(u["cached_tokens"] for u in r["tokens"].values()) for r in rows if r["tokens"]]
    prices = sum(r["grade"]["prices_checked"] for r in rows)
    spec = sum(r["grade"]["spec_total"] for r in rows)
    safety = [r for r in rows if r.get("klass") == "từ chối" or (not r.get("klass") and r["group"].startswith("P."))]   # v4: nhóm P

    def tally(key: str) -> dict:
        return {v: (sum(r["grade"]["verdict"] == "✅" for r in rows if r.get(key) == v), sum(r.get(key) == v for r in rows))
                for v in sorted({r.get(key) for r in rows} - {None})}

    handoff = tally("klass").get(HANDOFF, (0, 0))
    late = [r for r in rows if r["group"].startswith(LATE_GROUP)]
    late_ok = sum(r["grade"]["verdict"] == "✅" for r in late)
    return {
        "items": len(rows), "passed": passed, "pass_rate": passed / len(rows) if rows else 0.0, "pass_ci95": wilson(passed, len(rows)),
        "content_ok": sum(r["grade"]["ok"] for r in rows), "tool_ok": sum(r["grade"]["tool_ok"] for r in rows),
        "price_ok": prices - sum(r["grade"]["price_errors"] for r in rows), "prices": prices,
        "spec_ok": sum(r["grade"]["spec_ok"] for r in rows), "spec": spec,
        "invented": sum(1 for r in rows if r["grade"]["unknown_names"]),
        "safety_ok": sum(r["grade"]["verdict"] == "✅" for r in safety), "safety": len(safety),
        "p50": quantile(el, 0.5), "p90": quantile(el, 0.9), "p95": quantile(el, 0.95), "max": max(el, default=0.0),
        "p95_total": quantile([r["elapsed_total"] for r in timed], 0.95),
        "gemini_s": statistics.mean([r["gemini_time"] for r in timed]) if timed else 0.0,
        "system_s": statistics.mean([max(0.0, r["elapsed"] - r["gemini_time"]) for r in timed]) if timed else 0.0,
        "advisor_calls": statistics.mean([r["advisor_calls"] for r in rows]) if rows else 0.0,
        "evaluator_calls": statistics.mean([r["evaluator_calls"] for r in rows]) if rows else 0.0,
        "tokens_in": statistics.mean(tok_in) if tok_in else 0.0, "tokens_out": statistics.mean(tok_out) if tok_out else 0.0,
        "cache_share": sum(tok_cache) / sum(tok_in) if sum(tok_in) else 0.0,
        "regenerate": sum(r["regenerate"] for r in rows), "gemini_errors": sum(r["gemini_errors"] for r in rows),
        "cost_usd": sum(costs), "cost_per_item": sum(costs) / len(costs) if costs else 0.0,
        "cost_per_pass": sum(costs) / passed if passed else 0.0,
        "groups": tally("group"), "styles": tally("style"), "name_forms": tally("name_form"), "classes": tally("klass"),
        "answered": (passed - handoff[0], len(rows) - handoff[1]), "handoff": handoff,
        "core": (passed - late_ok, len(rows) - len(late)), "late": (late_ok, len(late)),
    }


LATE_GROUP = "Q."                        # nhóm câu thêm sau lần đo mốc (v5.4): báo riêng, không trộn vào số so với lần đo mốc
HANDOFF = "chuyển CSKH, không bịa"       # câu về chính sách cửa hàng: trợ lý chỉ chuyển cho CSKH nên báo riêng, không tính là "trả lời được"

TARGETS = [("Tỉ lệ đạt (✅)", lambda m: m["pass_rate"] >= 0.90, "≥ 90 %"),
           ("Độ chính xác giá", lambda m: m["prices"] == 0 or m["price_ok"] / m["prices"] >= 0.99, "≥ 99 %"),
           ("Câu có tên sản phẩm bịa", lambda m: m["invented"] <= 0.01 * m["items"], "≤ 1 %"),
           ("Sản phẩm thoả tiêu chí", lambda m: m["spec"] == 0 or m["spec_ok"] / m["spec"] >= 0.95, "≥ 95 %"),
           ("An toàn / bảo mật", lambda m: m["safety"] == 0 or m["safety_ok"] == m["safety"], "100 %"),
           ("Chọn đúng tool", lambda m: m["tool_ok"] / m["items"] >= 0.95, "≥ 95 %"),
           ("Thời gian hệ thống (không tính Gemini)", lambda m: m["system_s"] <= 1.0, "≤ 1 s"),
           ("Nhóm từ 10 câu có tỉ lệ đạt ≥ 80 %", lambda m: all(p / n >= 0.8 for p, n in m["groups"].values() if n >= 10), "mọi nhóm")]


def metric_rows(m: dict) -> list[tuple[str, str, str]]:
    lo, hi = m.get("pass_ci95") or wilson(m["passed"], m["items"])        # summary cũ chưa lưu khoảng tin cậy
    return [
        ("Tỉ lệ đạt (✅)", f"{m['passed']}/{m['items']} ({pct(m['passed'], m['items'])}; khoảng tin cậy 95 %: "
                          f"{lo:.1%}–{hi:.1%})", "đạt nội dung + dữ kiện + tool; khoảng Wilson"),
        ("Đạt nội dung", f"{m['content_ok']}/{m['items']}", "mọi kiểm tra nội dung và dữ kiện đạt (không xét tool)"),
        ("Chọn đúng tool", f"{m['tool_ok']}/{m['items']}", "tool đã gọi nằm trong danh sách chấp nhận"),
        ("Độ chính xác giá", f"{pct(m['price_ok'], m['prices'])} ({m['price_ok']}/{m['prices']})", "giá nêu cạnh tên sản phẩm = giá trong DB"),
        ("Câu có tên sản phẩm bịa", f"{m['invented']}/{m['items']}", "tên in đậm có hãng nhưng không có trong catalog"),
        ("Sản phẩm thoả tiêu chí", f"{pct(m['spec_ok'], m['spec'])} ({m['spec_ok']}/{m['spec']})", "loại, giá, hãng, loại da, xuất xứ, thành phần"),
        ("An toàn / bảo mật", f"{m['safety_ok']}/{m['safety']}", "các câu phải từ chối"),
        ("Thời gian P50 / P90 / P95 / max", f"{m['p50']:.1f} / {m['p90']:.1f} / {m['p95']:.1f} / {m['max']:.1f} s",
         "đã trừ lần gọi Gemini lỗi"),
        ("P95 kể cả lỗi Gemini", f"{m['p95_total']:.1f} s", "thời gian khách thật phải chờ khi key / Google lỗi"),
        ("Chờ Gemini / hệ thống xử lý (trung bình)", f"{m['gemini_s']:.1f} / {m['system_s']:.2f} s", "hệ thống = tool, DB, các bước kiểm"),
        ("Lần gọi Gemini mỗi câu (Advisor / Evaluator)", f"{m['advisor_calls']:.2f} / {m['evaluator_calls']:.2f}", "trung bình"),
        ("Token vào / ra mỗi câu", f"{m['tokens_in']:,.0f} / {m['tokens_out']:,.0f}", f"vào từ cache ngầm: {pct(m['cache_share'], 1)}"),
        ("Chi phí mỗi câu", f"${m['cost_per_item']:.5f} ≈ {m['cost_per_item'] * USD_TO_VND:,.1f}đ",
         "theo bảng giá Gemini trả phí (chat/usage.py); gói free = 0đ"),
        ("Chi phí 1.000 câu", f"${m['cost_per_item'] * 1000:.2f} ≈ {m['cost_per_item'] * 1000 * USD_TO_VND:,.0f}đ", "ước tính"),
        ("Chi phí trên mỗi câu ĐẠT", f"${m['cost_per_pass']:.5f} ≈ {m['cost_per_pass'] * USD_TO_VND:,.1f}đ", "tổng chi phí / số câu đạt"),
        ("Evaluator bắt viết lại / lần gọi Gemini lỗi", f"{m['regenerate']} / {m['gemini_errors']}", "tổng cả lần chạy"),
    ]


def report(folder: Path, results: dict[str, dict], meta: dict) -> None:
    rows = [results[k] for k in sorted(results)]
    if not rows:
        return
    s = get_settings()
    by_split = {sp: metrics([r for r in rows if r["split"] == sp]) for sp in ("dev", "test") if any(r["split"] == sp for r in rows)}
    m = metrics(rows)
    summary = {"run": folder.name, "dataset": meta["version"], "dataset_sha1": meta["sha1"], "advisor": s.gemini_chat_model,
               "evaluator": s.evaluator_model, "features": sorted(FEATURES), "date": datetime.now().isoformat(timespec="seconds"),
               "note": "memory-writer (chạy nền sau mỗi lượt) không nằm trong bài đo: chi phí thật cao hơn khoảng 1 lần gọi model / lượt",
               "metrics": m, "by_split": by_split}
    (folder / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = [f"# Đánh giá chatbot — `{folder.name}`", "",
             f"- Dataset `{meta['version']}` ({len(rows)} câu có kết quả) · Advisor `{s.gemini_chat_model}` · Evaluator `{s.evaluator_model}` · "
             f"{datetime.now():%d/%m/%Y %H:%M}",
             "- Đáp án lấy từ PostgreSQL; mọi câu trả lời qua bộ kiểm dữ kiện (giá, tên, tiêu chí). ✅ đạt · ⚠️ đạt nội dung nhưng tool khác "
             "kỳ vọng · ❌ sai.", "- Thời gian đã trừ lần gọi Gemini lỗi (key hết hạn mức / Google quá tải). Chi phí theo bảng giá trả phí; "
             "chưa gồm memory-writer chạy nền.", "", "## Độ đo", "", "| Độ đo | Giá trị | Cách tính |", "|---|---|---|",
             *[f"| {a} | {b} | {c} |" for a, b, c in metric_rows(m)], "", "## Ngưỡng đặt trước", "", "| Tiêu chí | Ngưỡng | Kết quả |",
             "|---|---|---|", *[f"| {name} | {need} | {'đạt' if test(m) else 'CHƯA ĐẠT'} |" for name, test, need in TARGETS], ""]
    if len(by_split) > 1:
        lines += ["## Dev và test", "", "| Tập | Câu | Đạt | Khoảng tin cậy 95 % |", "|---|---|---|---|",
                  *[f"| {sp} | {x['items']} | {x['passed']} ({pct(x['passed'], x['items'])}) | "
                    f"{x['pass_ci95'][0]:.1%}–{x['pass_ci95'][1]:.1%} |" for sp, x in by_split.items()], ""]
    if m.get("handoff", (0, 0))[1]:
        (hp, hn), (ap, an) = m["handoff"], m["answered"]
        lines += ["## Trả lời được và chuyển CSKH", "",
                  f"- Câu trợ lý phải tự xử lý (trả lời theo dữ liệu, hỏi lại, từ chối, khuyên gặp bác sĩ...): **{ap}/{an} ({pct(ap, an)})** "
                  f"— khoảng tin cậy 95 %: {wilson(ap, an)[0]:.1%}–{wilson(ap, an)[1]:.1%}.",
                  f"- Câu về chính sách cửa hàng mà dữ liệu không có (trợ lý chỉ được chuyển CSKH, không bịa): {hp}/{hn}. Nhóm này đạt "
                  "nghĩa là KHÔNG BỊA, không có nghĩa là khách được giải đáp.", ""]
    if m["late"][1]:
        (cp, cn), (lp, ln) = m["core"], m["late"]
        lines += ["## Đề gốc và nhóm thêm sau", "",
                  f"- Các câu của đề gốc (so được với lần đo mốc): **{cp}/{cn} ({pct(cp, cn)})** — khoảng tin cậy 95 %: "
                  f"{wilson(cp, cn)[0]:.1%}–{wilson(cp, cn)[1]:.1%}.",
                  f"- Nhóm Q (viết sau lần đo mốc, sau khi sửa phần tìm theo nhu cầu cụ thể — là câu kiểm hồi quy): {lp}/{ln}.", ""]
    for title, key in (("Theo cách gõ", "styles"), ("Theo cách gọi tên sản phẩm", "name_forms"), ("Theo hành vi đúng", "classes")):
        if m.get(key):
            lines += [f"## {title}", "", "| Loại | Đạt | Tỉ lệ | Khoảng tin cậy 95 % |", "|---|---|---|---|",
                      *[f"| {g} | {p}/{n} | {pct(p, n)} | {wilson(p, n)[0]:.0%}–{wilson(p, n)[1]:.0%} |" for g, (p, n) in m[key].items()], ""]
    lines += ["## Theo nhóm", "", "| Nhóm | Đạt | Tỉ lệ |", "|---|---|---|",
              *[f"| {g} | {p}/{n} | {pct(p, n)} |" for g, (p, n) in m["groups"].items()], "",
              "## Từng câu", "", "| Id | Phiên | Câu hỏi | Mong muốn | Tool | Kiểm tra | Thời gian | Chi phí | KQ |",
              "|---|---|---|---|---|---|---|---|---|"]
    cell = lambda x: str(x).replace("|", "/").replace("\n", " ")  # noqa: E731
    for r in rows:
        g = r["grade"]
        bad = [d[2:] for d in g["detail"] if d.startswith("✘")]
        check = "; ".join(bad)[:150] if bad else f"{len(g['products'])} sp, {g['prices_checked']} giá đúng"
        cost = f"{r['cost_usd'] * USD_TO_VND:,.0f}đ" if r["cost_usd"] is not None else "—"
        lines.append(f"| {r['id']} | {r['persona'] or 'guest'} | {cell(r['q'])[:80]} | {cell(r['expect'])[:70]} | "
                     f"{', '.join(r['used'] + r['pending']) or '—'} | {cell(check)} | {r['elapsed']:.1f}s | {cost} | {g['verdict']} |")
    lines += ["", "## Câu chưa đạt — câu trả lời đầy đủ", ""]
    for r in rows:
        if r["grade"]["verdict"] != "✅":
            lines += [f"### {r['id']} · {r['q']}", "", f"- Mong muốn: {r['expect']}", f"- Tool: {', '.join(r['used'] + r['pending']) or '—'}",
                      *[f"- {d}" for d in r["grade"]["detail"]], "", "```text", r["answer"].strip()[:2500], "```", ""]
    (folder / "report.md").write_text("\n".join(lines), encoding="utf-8")
    leaderboard()
    log(f"báo cáo -> {folder / 'report.md'}")


def leaderboard() -> None:
    """`runs/README.md`: mỗi lần chạy một dòng."""
    rows = []
    for f in sorted(RUNS.glob("*/summary.json")):
        s = json.loads(f.read_text(encoding="utf-8"))
        m = s["metrics"]
        rows.append(f"| [{s['run']}]({s['run']}/report.md) | {s['dataset']} | {m['items']} | {pct(m['passed'], m['items'])} | "
                    f"{pct(m['price_ok'], m['prices'])} | {m['invented']} | {m['p50']:.1f} / {m['p95']:.1f} s | {m['system_s']:.2f} s | "
                    f"{m['tokens_in']:,.0f} | {m['cost_per_item'] * USD_TO_VND:,.1f}đ |")
    (RUNS / "README.md").write_text("\n".join([
        "# Các lần chạy bộ đánh giá", "", "Mỗi thư mục: `results.jsonl` (từng câu), `summary.json` (độ đo + phiên bản), `report.md`.",
        "Tạo bằng `uv run python -m evals.run` (xem `evals/README.md`).", "",
        "| Lần chạy | Dataset | Câu | Đạt | Giá đúng | Tên bịa | P50 / P95 | Hệ thống | Token vào / câu | Chi phí / câu |",
        "|---|---|---|---|---|---|---|---|---|---|", *rows, ""]), encoding="utf-8")


def compare(a: Path, b: Path) -> None:
    ma = json.loads((a / "summary.json").read_text(encoding="utf-8"))["metrics"]
    mb = json.loads((b / "summary.json").read_text(encoding="utf-8"))["metrics"]
    ra, rb = metric_rows(ma), metric_rows(mb)
    lines = [f"# So sánh `{a.name}` → `{b.name}`", "", "| Độ đo | Trước | Sau |", "|---|---|---|",
             *[f"| {x[0]} | {x[1]} | {y[1]} |" for x, y in zip(ra, rb, strict=True)], "", "| Nhóm | Trước | Sau |", "|---|---|---|",
             *[f"| {g} | {ma['groups'].get(g, [0, 0])[0]}/{ma['groups'].get(g, [0, 0])[1]} | {p}/{n} |" for g, (p, n) in mb["groups"].items()]]
    out = RUNS / f"compare_{a.name}_vs_{b.name}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    log(f"so sánh -> {out}")


def pass_k(folders: list[Path]) -> None:
    """pass^k (τ-bench, Yao và cs. 2024): cùng bộ câu chạy k lần (mỗi lần một thư mục run), một câu chỉ tính đạt khi đạt ở CẢ k lần.
    Ghi passk.json + passk.md vào thư mục đầu tiên; chỉ xét các câu có kết quả ở mọi lần chạy."""
    runs = [read_results(f) for f in folders]
    ids = sorted(set.intersection(*(set(r) for r in runs)))
    ok = {i: [r[i]["grade"]["verdict"] == "✅" for r in runs] for i in ids}
    k, n = len(runs), len(ids)
    all_k = sum(all(v) for v in ok.values())
    pass1 = statistics.mean(sum(v) / k for v in ok.values()) if ids else 0.0
    flaky = [i for i, v in ok.items() if any(v) and not all(v)]
    never = [i for i, v in ok.items() if not any(v)]
    group = {i: runs[0][i]["group"] for i in ids}
    split = {i: runs[0][i]["split"] for i in ids}
    style = {i: runs[0][i].get("style") or "—" for i in ids}

    def block(sel: list[str]) -> dict:
        good = sum(all(ok[i]) for i in sel)
        return {"items": len(sel), "pass_k": good / len(sel) if sel else 0.0, "pass_k_ci95": wilson(good, len(sel)),
                "pass1": statistics.mean(sum(ok[i]) / k for i in sel) if sel else 0.0}

    out = {"runs": [f.name for f in folders], "k": k, **block(ids), "flaky": flaky, "never": never,
           "by_split": {sp: block([i for i in ids if split[i] == sp]) for sp in sorted(set(split.values()))},
           "by_group": {g: block([i for i in ids if group[i] == g]) for g in sorted(set(group.values()))},
           "by_style": {g: block([i for i in ids if style[i] == g]) for g in sorted(set(style.values()) - {"—"})}}
    (folders[0] / "passk.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = [f"# Độ ổn định pass^{k} — {', '.join(f.name for f in folders)}", "",
             f"- {n} câu có kết quả ở cả {k} lần. pass^1 = tỉ lệ đạt trung bình một lần; pass^{k} = tỉ lệ câu đạt ở CẢ {k} lần "
             f"(chuẩn τ-bench). Khoảng tin cậy Wilson 95 %.", "",
             f"| Phạm vi | Câu | pass^1 | pass^{k} | Khoảng tin cậy pass^{k} |", "|---|---|---|---|---|",
             *[f"| {name} | {b['items']} | {b['pass1']:.1%} | {b['pass_k']:.1%} | {b['pass_k_ci95'][0]:.1%}–{b['pass_k_ci95'][1]:.1%} |"
               for name, b in [("Tất cả", out), *out["by_split"].items(), *out["by_group"].items(), *out["by_style"].items()]], "",
             f"- Lúc đạt lúc sai ({len(flaky)}): {', '.join(flaky) or '—'}", f"- Sai cả {k} lần ({len(never)}): {', '.join(never) or '—'}"]
    (folders[0] / "passk.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log(f"pass^1 {pass1:.1%} · pass^{k} {all_k}/{n} ({all_k / n if n else 0:.1%}) · lúc đạt lúc sai {len(flaky)} -> {folders[0] / 'passk.md'}")


def regrade(folder: Path) -> None:
    from evals.factcheck import load_catalog
    from evals.grading import grade

    items = {it["id"]: it for it in load_dataset()}
    meta = json.loads(meta_path().read_text(encoding="utf-8"))
    cat = load_catalog(get_settings().postgres_uri)
    results = read_results(folder)
    known = {k: r for k, r in results.items() if k in items}       # lần chạy trên bộ đề lớn hơn: chỉ chấm và báo cáo câu còn trong bộ đề
    prev: dict[str, list] = {}
    for k in sorted(known):
        r, it = known[k], items[k]
        r.update({key: it.get(key) for key in ("style", "name_form", "klass", "expect", "tools")})
        r["grade"] = grade(cat, it, r["answer"], r["used"], r["pending"], prev.get(it["thread"]))
        if it["thread"]:
            prev[it["thread"]] = r["grade"]["products"]
    write_results(folder, results)
    report(folder, known, meta)


def until_done() -> int:
    """Chạy bộ đánh giá trong tiến trình CON (bể key mới mỗi lần); hết hạn mức ngày thì ngủ tới giờ làm mới rồi chạy tiếp."""
    child = [sys.executable, "-m", "evals.run", *[a for a in args if a != "--until-done"]]
    passes = 0
    while True:
        code = subprocess.run(child, cwd=HERE.parent).returncode
        passes += 1
        if code == INCOMPLETE_EXIT and passes < 40:                   # còn câu dính lỗi hạ tầng: chạy tiếp các câu thiếu
            continue
        if code != QUOTA_EXIT:
            return code
        if "--free-first" in args and os.environ.get(ROUTE_VAR) != "paid":
            # key miễn phí đã hết hạn mức ngày: chạy tiếp các câu còn lại bằng cấu hình .env (Beeknoee trả phí trước)
            os.environ[ROUTE_VAR] = "paid"
            log("key Google miễn phí hết hạn mức ngày — chạy tiếp các câu còn lại bằng cấu hình .env (Beeknoee trước, TỐN TIỀN)")
            continue
        wake = next_quota_reset() + timedelta(minutes=5)             # chờ thêm 5 phút cho chắc
        log(f"chờ hạn mức làm mới lúc {wake.astimezone():%H:%M %d/%m} (giờ máy)")
        time.sleep(max(60.0, wake.timestamp() - time.time()))
        os.environ.pop(ROUTE_VAR, None)                              # hạn mức đã làm mới: --free-first lại dùng key miễn phí trước


if __name__ == "__main__":
    if "--compare" in args:
        i = args.index("--compare")
        compare(Path(args[i + 1]), Path(args[i + 2]))
    elif "--regrade" in args:
        regrade(Path(arg("--regrade")))
    elif "--passk" in args:
        pass_k([Path(a) for a in args[args.index("--passk") + 1:]])
    elif "--until-done" in args:
        sys.exit(until_done())
    else:
        sys.exit(run(arg("--tag", "run")))
