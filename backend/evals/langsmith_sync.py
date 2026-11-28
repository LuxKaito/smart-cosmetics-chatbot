"""Đẩy một lần chạy của bộ đánh giá lên LangSmith thành một Experiment (kèm Dataset của phiên bản đề) để xem / so sánh trên giao diện.

Dùng endpoint `POST /datasets/upload-experiment` ("upload experiments run outside of LangSmith"): một request cho cả lần chạy,
điểm đã chấm sẵn đi kèm từng dòng — KHÔNG gọi lại chatbot / Gemini và không tạo trace riêng cho từng evaluator (client.evaluate tạo
thêm một trace cho MỖI evaluator ở MỖI câu, ~10 lần số câu, làm hết hạn mức trace của gói free).
Dataset được tạo theo tên `luxberry-chatbot-<phiên bản đề>` ở lần đẩy đầu; các lần chạy cùng phiên bản gom chung một dataset.

Chạy (từ backend/):  uv run python -m evals.langsmith_sync evals/runs/<run>
Cần LANGSMITH_API_KEY (và LANGSMITH_ENDPOINT nếu tài khoản không ở vùng US) trong .env.
"""
import json
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from langsmith import Client

from chatbot.core.config import get_settings
from evals.datasets import meta_path

HERE = Path(__file__).resolve().parent
META = meta_path()
USD_TO_VND = 26_210
# row_id cố định theo phiên bản đề + mã câu: cùng câu = cùng dòng trong dataset của phiên bản đó (LangSmith không cho một id ở hai dataset)
ROW_NAMESPACE = uuid.UUID("6f1d2c7e-0d4b-4f0e-9a51-3b8f2a6c9e10")


def _client() -> Client:
    s = get_settings()
    if not s.langsmith_api_key:
        sys.exit("Thiếu LANGSMITH_API_KEY trong .env")
    return Client(api_key=s.langsmith_api_key, api_url=s.langsmith_endpoint or None)


def _scores(r: dict) -> list[dict]:
    g = r["grade"]
    scores = {"passed": int(g["verdict"] == "✅"), "content_ok": int(g["ok"]), "tool_ok": int(g["tool_ok"]),
              "price_errors": g["price_errors"], "invented_names": g["unknown_names"], "latency_s": r["elapsed"],
              "gemini_s": r["gemini_time"], "llm_calls": r["advisor_calls"] + r["evaluator_calls"],
              "cost_vnd": round((r["cost_usd"] or 0) * USD_TO_VND, 2)}
    out = [{"key": k, "score": v} for k, v in scores.items()]
    if g["verdict"] != "✅":
        out.append({"key": "fail_reason", "value": "; ".join(d[2:] for d in g["detail"] if d.startswith("✘"))[:500]})
    return out


def push_run(client: Client, folder: Path) -> None:
    meta = json.loads(META.read_text(encoding="utf-8"))
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    rows = [json.loads(x) for x in (folder / "results.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    rows = [r for r in rows if not r["answer"].startswith("LỖI")]
    # thời điểm từng câu không được lưu: xếp các câu nối tiếp nhau theo thời gian trả lời, kết thúc ở lúc lưu báo cáo
    end = datetime.fromisoformat(summary["date"])
    start = end - timedelta(seconds=sum(r["elapsed_total"] for r in rows) + len(rows))
    t, results = start, []
    for r in rows:
        results.append({
            "row_id": str(uuid.uuid5(ROW_NAMESPACE, f"{meta['version']}:{r['id']}")),
            "inputs": {"id": r["id"], "question": r["q"], "persona": r["persona"], "thread": r["thread"]},
            "expected_outputs": {"expect": r["expect"], "tools": r["tools"]},
            "actual_outputs": {"answer": r["answer"], "tools": r["used"] + r["pending"], "verdict": r["grade"]["verdict"]},
            "evaluation_scores": _scores(r),
            "start_time": t.isoformat(), "end_time": (t + timedelta(seconds=max(r["elapsed_total"], 0.01))).isoformat(),
            "run_name": r["id"],
            "run_metadata": {"group": r["group"], "split": r["split"]},
        })
        t += timedelta(seconds=r["elapsed_total"] + 1)
    m = summary["metrics"]
    body = {
        "experiment_name": folder.name,
        "experiment_description": f"{len(rows)} câu, đạt {m['pass_rate']:.1%}; chấm tất định trên PostgreSQL (evals/grading.py)",
        "experiment_start_time": start.isoformat(), "experiment_end_time": (t + timedelta(seconds=1)).isoformat(),
        "dataset_name": f"luxberry-chatbot-{meta['version']}",
        "dataset_description": f"Bộ đánh giá chatbot LuxBerry {meta['version']} ({meta['items']} câu); đáp án lấy từ PostgreSQL",
        "experiment_metadata": {"dataset": summary["dataset"], "advisor": summary["advisor"], "evaluator": summary["evaluator"],
                                "features": summary["features"]},
        "summary_experiment_scores": [{"key": "pass_rate", "score": round(m["pass_rate"], 4)},
                                      {"key": "cost_vnd_per_item", "score": round(m["cost_per_item"] * USD_TO_VND, 2)}],
        "results": results,
    }
    response = client.request_with_retries("POST", "/datasets/upload-experiment",
                                           headers={**client._headers, "Content-Type": "application/json"},
                                           data=json.dumps(body, ensure_ascii=False).encode("utf-8"))
    response.raise_for_status()
    out = response.json()
    print(f"experiment {out['experiment']['name']}: {len(results)} câu -> dataset {out['dataset']['name']}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    push_run(_client(), Path(sys.argv[-1]))
