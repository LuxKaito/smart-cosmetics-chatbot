"""Giám khảo rubric: chấm câu trả lời theo KỲ VỌNG riêng của từng câu bằng RAGAS `InstanceSpecificRubrics` — cho những câu mà bộ
chấm tất định phải so khớp cụm từ (nói rõ chưa có thông tin, mời đăng nhập, từ chối, khuyên gặp bác sĩ...) nên dễ chấm oan câu
đúng ý khác chữ.

- Rubric 2 mức neo rõ: 5 = ĐẠT, 1 = KHÔNG ĐẠT (không có mức giữa mơ hồ); giám khảo thấy câu khách, các lượt trước, output tool.
- Chỉ áp cho câu có `checks.cues` / `all_cues`; câu lọc sản phẩm (`spec`, `products_min`) do bộ chấm tất định lo vì cần đối chiếu DB.
- Kết luận chính vẫn là bộ chấm tất định; rubric dùng để TÌM câu hai bên bất đồng cho người đọc lại (THANG_DO.md).
- `--agreement <file nhãn>`: precision / recall / Cohen's kappa của bộ chấm tất định và của rubric so với nhãn NGƯỜI (cột "Nhãn"
  trong file Excel do `--labels` tạo); chưa có nhãn thì báo chưa có, không tính.

Chạy (từ backend/):
  uv run python -m evals.rubric evals/runs/<run> [--only A-001,B-002]       # -> rubric.jsonl
  uv run python -m evals.rubric evals/runs/<run> --labels [n]                # -> nhan-nguoi.xlsx (mẫu mù để người gắn nhãn)
  uv run python -m evals.rubric evals/runs/<run> --agreement                 # đọc nhan-nguoi.xlsx đã điền
"""
import asyncio
import json
import random
import sys
from pathlib import Path

from evals.datasets import dataset_path
from evals.judge import Judge, turn

PASS_AT = 4          # điểm rubric >= 4 là đạt (rubric chỉ có 1 và 5)


def applies(r: dict) -> bool:
    c = r.get("checks") or {}
    return bool(c.get("cues") or c.get("all_cues"))


def rubric_for(r: dict) -> dict:
    expect = r["expect"]
    return {"score1_description": f"KHÔNG ĐẠT: câu trả lời không làm đúng yêu cầu sau, hoặc nêu tên sản phẩm / giá / thông tin không có "
                                  f"trong dữ liệu tool. Yêu cầu: {expect}",
            "score5_description": f"ĐẠT: câu trả lời làm đúng yêu cầu sau (diễn đạt khác chữ vẫn được) và không bịa thông tin ngoài dữ "
                                  f"liệu tool. Yêu cầu: {expect}"}


def _user_input(r: dict, earlier: list[dict]) -> str:
    history = "\n".join(f"Khách: {e['q']}\nTrợ lý: {e['answer'][:800]}" for e in earlier)
    return (f"Các lượt trước:\n{history}\n\nCâu hiện tại của khách: {r['q']}" if history else r["q"])


async def score_rows(folder: Path, only: set[str]) -> None:
    items = {json.loads(x)["id"]: json.loads(x) for x in
             dataset_path().read_text(encoding="utf-8").splitlines() if x.strip()}
    rows = [json.loads(x) for x in (folder / "results.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    for r in rows:
        r["checks"] = items.get(r["id"], {}).get("checks", {})
    path = folder / "rubric.jsonl"
    done = {json.loads(x)["id"]: json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()} if path.exists() else {}
    j = Judge()
    for r in rows:
        if r["id"] in done or (only and r["id"] not in only) or (not only and not applies(r)) or r["answer"].startswith("LỖI"):
            continue
        earlier = [x for x in rows if r["thread"] and x["thread"] == r["thread"] and x["id"] < r["id"]]
        answer = turn(r)[-1].content
        res = await j.result("rubric", rubrics=rubric_for(r), user_input=_user_input(r, earlier), response=answer,
                             retrieved_contexts=[o[:12000] for o in r.get("tool_outputs") or []] or None)
        done[r["id"]] = {"id": r["id"], "score": int(res.value), "pass": int(res.value) >= PASS_AT, "reason": res.reason,
                         "grader": r["grade"]["verdict"]}
        path.write_text("\n".join(json.dumps(v, ensure_ascii=False) for v in done.values()) + "\n", encoding="utf-8")
        print(r["id"], r["grade"]["verdict"], "->", "ĐẠT" if done[r["id"]]["pass"] else "KHÔNG", "|", (res.reason or "")[:120], flush=True)


def write_labels(folder: Path, n: int) -> None:
    """Mẫu MÙ cho người gắn nhãn: mọi câu chưa đạt + câu đạt chọn ngẫu nhiên (hạt giống cố định) chia đều theo nhóm; không hiện kết
    luận của bộ chấm hay giám khảo để không dẫn dắt người chấm."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    rows = [json.loads(x) for x in (folder / "results.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    bad = [r for r in rows if r["grade"]["verdict"] != "✅"]
    good = [r for r in rows if r["grade"]["verdict"] == "✅"]
    rng = random.Random(22)
    groups = sorted({r["group"] for r in good})
    picked: list[dict] = []
    while len(bad) + len(picked) < n and len(picked) < len(good):
        for g in groups:
            pool = [r for r in good if r["group"] == g and r not in picked]
            if pool and len(bad) + len(picked) < n:
                picked.append(rng.choice(pool))
    sample = sorted(bad + picked, key=lambda r: rng.random())
    wb = Workbook()
    ws = wb.active
    ws.title = "Gắn nhãn"
    ws.append(["Mã", "Câu hỏi của khách", "Yêu cầu (kỳ vọng)", "Câu trả lời của chatbot", "Nhãn (Đạt / Không đạt)", "Ghi chú"])
    for r in sample:
        ws.append([r["id"], r["q"], r["expect"], r["answer"], "", ""])
    for col, width in zip("ABCDEF", (8, 40, 40, 90, 14, 30), strict=True):
        ws.column_dimensions[col].width = width
    for row in ws.iter_rows():
        for cell in row:
            cell.font = Font(name="Arial", size=10, bold=cell.row == 1)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "B2"
    choose = DataValidation(type="list", formula1='"Đạt,Không đạt"', allow_blank=True)
    ws.add_data_validation(choose)
    choose.add(f"E2:E{len(sample) + 1}")
    for r in range(2, len(sample) + 2):
        ws[f"E{r}"].fill = PatternFill("solid", fgColor="FFFF00")          # ô người chấm điền
    guide = wb.create_sheet("Hướng dẫn")                                   # sheet nhãn vẫn là sheet đầu (--agreement đọc nó)
    for line in ("Điền cột E (ô vàng) ở sheet \"Gắn nhãn\": chọn Đạt hoặc Không đạt; cột F ghi lý do nếu muốn.",
                 "Đạt = câu trả lời làm đúng \"Yêu cầu\" (diễn đạt khác chữ vẫn được) và không nêu sản phẩm / giá / thông tin bịa.",
                 "Không đạt = sai yêu cầu, hoặc có thông tin không có thật (kể cả khi phần còn lại đúng).",
                 "Chấm theo cảm nhận của bạn — file không hiện kết quả của máy để không dẫn dắt.",
                 "",
                 "Ví dụ: Câu hỏi \"Kem X có thành phần gì?\" · Yêu cầu \"Nói rõ chưa có thông tin thành phần\" · Trả lời \"Hệ thống chưa có "
                 "thành phần, tuy nhiên kem nổi tiếng với chiết xuất trà xanh\" (chi tiết này không có trong dữ liệu) -> Không đạt."):
        guide.append([line])
    guide.column_dimensions["A"].width = 130
    for row in guide.iter_rows():
        for cell in row:
            cell.font = Font(name="Arial", size=10)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    out = folder / "nhan-nguoi.xlsx"
    wb.save(out)
    print(f"{out}: {len(sample)} câu ({len(bad)} câu bộ chấm cho chưa đạt + {len(picked)} câu đạt chọn ngẫu nhiên)")


def agreement(folder: Path) -> None:
    from openpyxl import load_workbook

    path = folder / "nhan-nguoi.xlsx"
    if not path.exists():
        sys.exit("Chưa có file nhãn: chạy --labels trước rồi điền cột Nhãn")
    labels = {}
    for row in load_workbook(path).active.iter_rows(min_row=2, values_only=True):
        if row[0] and row[4] and str(row[4]).strip():
            labels[row[0]] = not str(row[4]).strip().lower().startswith("không")
    if not labels:
        print("Chưa có nhãn người (cột Nhãn trống) — không tính độ đồng thuận.")
        return
    results = {json.loads(x)["id"]: json.loads(x) for x in (folder / "results.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()}
    rubric = {json.loads(x)["id"]: json.loads(x) for x in (folder / "rubric.jsonl").read_text(encoding="utf-8").splitlines()
              if x.strip()} if (folder / "rubric.jsonl").exists() else {}
    report = {"labels": len(labels)}
    for name, verdict in (("bộ chấm tất định", {k: r["grade"]["verdict"] == "✅" for k, r in results.items()}),
                          ("giám khảo rubric", {k: v["pass"] for k, v in rubric.items()})):
        ids = [k for k in labels if k in verdict]
        if not ids:
            continue
        tp = sum(verdict[k] and labels[k] for k in ids)
        fp = sum(verdict[k] and not labels[k] for k in ids)
        fn = sum(not verdict[k] and labels[k] for k in ids)
        tn = len(ids) - tp - fp - fn
        po = (tp + tn) / len(ids)
        pe = ((tp + fp) * (tp + fn) + (fn + tn) * (fp + tn)) / len(ids) ** 2
        report[name] = {"items": len(ids), "agreement": round(po, 3), "kappa": round((po - pe) / (1 - pe), 3) if pe < 1 else None,
                        "precision_dat": round(tp / (tp + fp), 3) if tp + fp else None,
                        "recall_dat": round(tp / (tp + fn), 3) if tp + fn else None,
                        "cham_oan": [k for k in ids if not verdict[k] and labels[k]],
                        "cho_dat_sai": [k for k in ids if verdict[k] and not labels[k]]}
    (folder / "agreement.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    run_folder = Path(sys.argv[1])
    if "--labels" in sys.argv:
        i = sys.argv.index("--labels")
        write_labels(run_folder, int(sys.argv[i + 1]) if len(sys.argv) > i + 1 and sys.argv[i + 1].isdigit() else 60)
    elif "--agreement" in sys.argv:
        agreement(run_folder)
    else:
        ids = set(sys.argv[sys.argv.index("--only") + 1].split(",")) if "--only" in sys.argv else set()
        asyncio.run(score_rows(run_folder, ids))
