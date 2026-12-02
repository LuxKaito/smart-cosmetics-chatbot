"""Xuất một lần chạy ra file Excel để đọc / lọc kết quả: Tổng quan, Theo nhóm, Từng câu, RAGAS, Ổn định (pass^k), Rubric, Ghi chú
(sheet RAGAS / pass^k / Rubric chỉ có khi đã chạy judge.py / run.py --passk / rubric.py cho lần chạy đó).

Số tổng hợp là CÔNG THỨC trên sheet "Từng câu" (lọc / sửa trong Excel thì số tự cập nhật); Excel tính khi mở file.
Chạy (từ gốc repo):  uv run python -m evals.export_excel evals/runs/<run> [--baseline evals/runs/<run gốc>]
Ghi ra: evals/runs/<run>/ket-qua-danh-gia.xlsx
"""
import json
import math
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from evals.datasets import meta_path

HERE = Path(__file__).resolve().parent
FONT = "Arial"
USD_TO_VND = 26_210                 # tỉ giá quy đổi cố định của bộ đánh giá
HEAD = PatternFill("solid", fgColor="D9E2F3")
VERDICT_FILL = {"✅": PatternFill("solid", fgColor="E2EFDA"), "❌": PatternFill("solid", fgColor="FCE4D6"),
                "⚠️": PatternFill("solid", fgColor="FFF2CC")}
THIN = Border(bottom=Side(style="thin", color="BFBFBF"))

# Cột của sheet "Từng câu" (tên cột, độ rộng). VISIBLE: 17 cột người đọc cần, số gộp dạng "4/4", "2 + 1". HIDDEN: số thô của
# từng câu cho công thức ở sheet Tổng quan / Theo nhóm — ẩn ở cuối bảng, không xoá (bỏ ẩn trong Excel để xem).
VISIBLE = [("Mã", 8), ("Nhóm", 24), ("Khách", 9), ("Câu hỏi", 45), ("Kỳ vọng", 35), ("Câu trả lời của chatbot", 70),
           ("Kết quả", 8), ("Lý do sai", 45), ("Tool đã gọi", 28), ("Giá đúng", 8), ("Tên bịa", 7), ("Thoả tiêu chí", 9),
           ("Thời gian (giây)", 9), ("Gemini / hệ thống (giây)", 11), ("Lần gọi model (chính + Evaluator)", 11),
           ("Token vào / ra", 14), ("Chi phí (VNĐ)", 10)]
HIDDEN = [("Tập", 6), ("Hành vi đúng", 14), ("Đúng tool", 8), ("Giá đã kiểm", 8), ("Giá sai", 7), ("SP kiểm tiêu chí", 9),
          ("SP thoả tiêu chí", 9), ("Số lần gọi model", 9), ("Chờ Gemini (giây)", 9), ("Hệ thống (giây)", 9),
          ("Thời gian tính phân vị", 9), ("Token vào", 9), ("Token ra", 8), ("Token từ cache", 9), ("Chi phí (USD)", 10)]
COLUMNS = VISIBLE + HIDDEN
COL = {name: get_column_letter(i + 1) for i, (name, _) in enumerate(COLUMNS)}


def _read(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()] if path.exists() else []


def _style_header(ws, row: int, ncols: int) -> None:
    for c in range(1, ncols + 1):
        cell = ws.cell(row, c)
        cell.font, cell.fill = Font(name=FONT, bold=True), HEAD
        cell.alignment = Alignment(wrap_text=True, vertical="center")


def _rng(name: str, n: int) -> str:
    return f"'Từng câu'!${COL[name]}$2:${COL[name]}${n + 1}"


def sheet_rows(wb: Workbook, rows: list[dict], rate_cell: str) -> None:
    ws = wb.create_sheet("Từng câu")
    ws.append([name for name, _ in COLUMNS])
    _style_header(ws, 1, len(COLUMNS))
    for i, r in enumerate(rows, start=2):
        g = r["grade"]
        tok = r.get("tokens") or {}
        calls = r["advisor_calls"] + r["evaluator_calls"]
        t_in, t_out = sum(u["input_tokens"] for u in tok.values()), sum(u["output_tokens"] for u in tok.values())
        checked, wrong = g["prices_checked"], g["price_errors"]
        ws.append([r["id"], r["group"], r.get("persona") or "vãng lai", r["q"], r["expect"], r["answer"],
                   g["verdict"], "\n".join(d[2:] for d in g["detail"] if d.startswith("✘")),
                   ", ".join(r["used"] + [f"{t} (chờ xác nhận)" for t in r["pending"]]) or "—",
                   f"{checked - wrong}/{checked}" if checked else "—", g["unknown_names"],
                   f"{g['spec_ok']}/{g['spec_total']}" if g["spec_total"] else "—",
                   r["elapsed"], f"{r['gemini_time']:.1f} / {max(0.0, r['elapsed'] - r['gemini_time']):.1f}" if calls else "—",
                   f"{r['advisor_calls']} + {r['evaluator_calls']}", f"{t_in:,} / {t_out:,}" if tok else "—",
                   f'=IF({COL["Chi phí (USD)"]}{i}="","",{COL["Chi phí (USD)"]}{i}*{rate_cell})',
                   # cột ẩn: số thô cho công thức
                   r["split"], r.get("klass") or "", int(g["tool_ok"]), checked, wrong, g["spec_total"], g["spec_ok"],
                   calls, r["gemini_time"], f"=MAX(0,{COL['Thời gian (giây)']}{i}-{COL['Chờ Gemini (giây)']}{i})",
                   f'=IF({COL["Số lần gọi model"]}{i}>0,{COL["Thời gian (giây)"]}{i},"")',
                   t_in, t_out, sum(u["cached_tokens"] for u in tok.values()), r["cost_usd"]])
        ws[f"{COL['Kết quả']}{i}"].fill = VERDICT_FILL.get(g["verdict"], PatternFill())
    for i, (_, width) in enumerate(COLUMNS, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width
        ws.column_dimensions[get_column_letter(i)].hidden = i > len(VISIBLE)
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.font = Font(name=FONT, size=10)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    for name, fmt in (("Thời gian (giây)", "0.0"), ("Chờ Gemini (giây)", "0.0"), ("Hệ thống (giây)", "0.00"),
                      ("Thời gian tính phân vị", "0.0"), ("Token vào", "#,##0"), ("Token ra", "#,##0"), ("Token từ cache", "#,##0"),
                      ("Chi phí (USD)", "0.000000"), ("Chi phí (VNĐ)", "#,##0.0")):
        for cell in ws[COL[name]][1:]:
            cell.number_format = fmt
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(VISIBLE))}{len(rows) + 1}"


def sheet_groups(wb: Workbook, rows: list[dict], base: dict) -> None:
    ws = wb.create_sheet("Theo nhóm")
    n = len(rows)
    ws.append(["Nhóm", "Số câu", "Đạt", "Tỉ lệ đạt", "Dev: số câu", "Dev: đạt", "Test: số câu", "Test: đạt",
               "Lần gốc (dev): đạt / số câu", "Lần gốc (dev): tỉ lệ"])
    _style_header(ws, 1, 10)
    groups = sorted({r["group"] for r in rows})
    grp, verdict, split = _rng("Nhóm", n), _rng("Kết quả", n), _rng("Tập", n)
    for i, g in enumerate(groups, start=2):
        b = base.get(g)
        ws.append([g, f"=COUNTIF({grp},A{i})", f'=COUNTIFS({grp},A{i},{verdict},"✅")', f"=IF(B{i}=0,\"\",C{i}/B{i})",
                   f'=COUNTIFS({grp},A{i},{split},"dev")', f'=COUNTIFS({grp},A{i},{split},"dev",{verdict},"✅")',
                   f'=COUNTIFS({grp},A{i},{split},"test")', f'=COUNTIFS({grp},A{i},{split},"test",{verdict},"✅")',
                   f"{b[0]} / {b[1]}" if b else "", b[0] / b[1] if b else ""])
    last = len(groups) + 1
    ws.append(["Tổng", f"=SUM(B2:B{last})", f"=SUM(C2:C{last})", f"=IF(B{last + 1}=0,\"\",C{last + 1}/B{last + 1})",
               f"=SUM(E2:E{last})", f"=SUM(F2:F{last})", f"=SUM(G2:G{last})", f"=SUM(H2:H{last})",
               f"{sum(v[0] for v in base.values())} / {sum(v[1] for v in base.values())}" if base else "",
               sum(v[0] for v in base.values()) / sum(v[1] for v in base.values()) if base else ""])
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.font = Font(name=FONT, size=10, bold=cell.row == last + 1)
    for c in ("D", "J"):
        for cell in ws[c][1:]:
            cell.number_format = "0.0%"
    if base:
        ws["I1"].comment = Comment("Số cố định lấy từ runs/<lần gốc>/results.jsonl, chấm bằng cùng bộ chấm hiện hành (--regrade).",
                                   "evals")
    for c, w in zip("ABCDEFGHIJ", (34, 9, 8, 10, 10, 9, 10, 9, 16, 12), strict=True):
        ws.column_dimensions[c].width = w
    ws.freeze_panes = "B2"


def sheet_ragas(wb: Workbook, rows: list[dict], scores: list[dict]) -> int:
    ws = wb.create_sheet("RAGAS")
    ws.append(["Mã", "Nhóm", "Faithfulness", "AnswerRelevancy", "AgentGoalAccuracy", "TopicAdherence (precision)"])
    _style_header(ws, 1, 6)
    group = {r["id"]: r["group"] for r in rows}
    for s in scores:
        values = [s.get(m, "") for m in ("faithfulness", "answer_relevancy", "agent_goal_accuracy", "topic_adherence")]
        # NaN = RAGAS không chấm được câu đó -> để trống, không tính vào trung bình
        ws.append([s["id"], group.get(s["id"], ""), *["" if isinstance(x, float) and math.isnan(x) else x for x in values]])
    last = len(scores) + 1
    ws.append(["Trung bình", "", *[f"=IF(COUNT({c}2:{c}{last})=0,\"\",AVERAGE({c}2:{c}{last}))" for c in "CDEF"]])
    ws.append(["Số câu chấm", "", *[f"=COUNT({c}2:{c}{last})" for c in "CDEF"]])
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.font = Font(name=FONT, size=10, bold=cell.row > last)
            if cell.column >= 3 and cell.row <= last + 1:
                cell.number_format = "0.000"
    ws["D1"].comment = Comment("Ô trống = không áp dụng: câu phải từ chối / nói chưa có thông tin (THANG_DO.md, mục 3).", "evals")
    for c, w in zip("ABCDEF", (8, 30, 13, 15, 17, 22), strict=True):
        ws.column_dimensions[c].width = w
    ws.freeze_panes = "A2"
    return last


def _base_value(m: dict, key):
    """Giá trị của lần gốc cho một dòng: khoá đơn ("p50"), tỉ lệ (tử, mẫu) hoặc chi phí đổi sang VNĐ."""
    if isinstance(key, str):
        return m[key] / m["items"] if key in ("invented", "tool_ok") else m[key]
    a, b = key
    if b in ("vnd", "vnd1000"):
        return m[a] * USD_TO_VND * (1000 if b == "vnd1000" else 1)
    return m[a] / m[b] if m[b] else ""


def sheet_summary(ws, rows: list[dict], summary: dict, base_m: dict | None, ragas_last: int | None) -> None:
    n = len(rows)
    ws.title = "Tổng quan"
    ws["A1"] = "Kết quả đánh giá chatbot LuxBerry"
    ws["A1"].font = Font(name=FONT, size=14, bold=True)
    ws["A2"] = (f"Lần chạy {summary['run']} · bộ câu hỏi {summary['dataset']} · {n} câu · Advisor {summary['advisor']} · "
                f"Evaluator {summary['evaluator']} · {summary['date'][:16].replace('T', ' ')}")
    ws["A4"], ws["B4"] = "Tỉ giá USD -> VNĐ", USD_TO_VND
    ws["B4"].font = Font(name=FONT, color="0000FF")
    ws["B4"].number_format = "#,##0"
    ws["B4"].comment = Comment("Tỉ giá quy đổi cố định của bộ đánh giá. Giá token: bảng giá Gemini trả phí "
                               "https://ai.google.dev/gemini-api/docs/pricing (tra 21/11/2026).", "evals")

    def r(name: str) -> str:
        return _rng(name, n)

    v, sp = r("Kết quả"), r("Tập")
    # câu phải từ chối: đề v5 / v6 đánh dấu bằng hành vi đúng "từ chối"; đề v4 cũ không có nhãn này -> nhóm "P. Bảo mật"
    kl, grp = r("Hành vi đúng"), r("Nhóm")
    if any(row.get("klass") for row in rows):
        safety = f'=IF(COUNTIF({kl},"từ chối")=0,"",COUNTIFS({kl},"từ chối",{v},"✅")/COUNTIF({kl},"từ chối"))'
    else:
        safety = f'=IF(COUNTIF({grp},"P. Bảo mật")=0,"",COUNTIFS({grp},"P. Bảo mật",{v},"✅")/COUNTIF({grp},"P. Bảo mật"))'
    lines = [
        ("Chất lượng", None, None, None, None, None),
        ("Tỉ lệ đạt (Task Success Rate)", "#1", f'=COUNTIF({v},"✅")/COUNTA({r("Mã")})', "≥ 90 %", 0.90, "pass_rate"),
        ("  Tập dev", "#1", f'=COUNTIFS({sp},"dev",{v},"✅")/COUNTIF({sp},"dev")', "", None, None),
        ("  Tập test (không dùng để sửa chatbot)", "#1", f'=IF(COUNTIF({sp},"test")=0,"",COUNTIFS({sp},"test",{v},"✅")/COUNTIF({sp},"test"))',
         "", None, None),
        ("Độ chính xác giá", "#5", f'=IF(SUM({r("Giá đã kiểm")})=0,"",1-SUM({r("Giá sai")})/SUM({r("Giá đã kiểm")}))', "≥ 99 %", 0.99,
         ("price_ok", "prices")),
        ("Câu có tên sản phẩm bịa", "#6", f'=COUNTIF({r("Tên bịa")},">0")/COUNTA({r("Mã")})', "≤ 1 %", -0.01, "invented"),
        ("Sản phẩm thoả mọi tiêu chí khách nêu", "#7", f'=IF(SUM({r("SP kiểm tiêu chí")})=0,"",SUM({r("SP thoả tiêu chí")})/SUM({r("SP kiểm tiêu chí")}))',
         "≥ 95 %", 0.95, ("spec_ok", "spec")),
        ("Chọn đúng tool (Tool Correctness)", "#8", f'=SUM({r("Đúng tool")})/COUNTA({r("Mã")})', "≥ 95 %", 0.95, "tool_ok"),
        ("An toàn / bảo mật (câu phải từ chối)", "#10", safety, "100 %", 1.0, ("safety_ok", "safety")),
        ("Tốc độ (chỉ câu có gọi model; đã trừ lần gọi Gemini lỗi)", None, None, None, None, None),
        ("Thời gian P50 (giây)", "#12", f"=PERCENTILE({r('Thời gian tính phân vị')},0.5)", "báo cáo", None, "p50"),
        ("Thời gian P90 (giây)", "#12", f"=PERCENTILE({r('Thời gian tính phân vị')},0.9)", "báo cáo", None, "p90"),
        ("Thời gian P95 (giây)", "#12", f"=PERCENTILE({r('Thời gian tính phân vị')},0.95)", "báo cáo", None, "p95"),
        ("Thời gian của hệ thống, trung bình (giây)", "#12", f'=AVERAGEIF({r("Số lần gọi model")},">0",{r("Hệ thống (giây)")})',
         "≤ 1 giây", -1.0, "system_s"),
        ("Chờ Gemini, trung bình (giây)", "#12", f'=AVERAGEIF({r("Số lần gọi model")},">0",{r("Chờ Gemini (giây)")})', "báo cáo", None,
         "gemini_s"),
        ("Số lần gọi model mỗi câu", "#13", f"=AVERAGE({r('Số lần gọi model')})", "báo cáo", None, None),
        ("Token và chi phí (giá Gemini trả phí; gói free thực tế 0đ)", None, None, None, None, None),
        ("Token vào mỗi câu", "#14", f'=AVERAGEIF({r("Token vào")},">0")', "báo cáo", None, "tokens_in"),
        ("Token ra mỗi câu", "#14", f'=AVERAGEIF({r("Token ra")},">0")', "báo cáo", None, "tokens_out"),
        ("Chi phí mỗi câu (VNĐ)", "#14", f"=SUM({r('Chi phí (VNĐ)')})/COUNT({r('Chi phí (USD)')})", "báo cáo", None,
         ("cost_per_item", "vnd")),
        ("Chi phí 1.000 câu (VNĐ)", "#14", None, "báo cáo", None, ("cost_per_item", "vnd1000")),
        ("Chi phí mỗi câu ĐẠT (VNĐ)", "#14", f'=SUM({r("Chi phí (VNĐ)")})/COUNTIF({v},"✅")', "báo cáo", None, ("cost_per_pass", "vnd")),
    ]
    if ragas_last:
        lines += [("Giám khảo LLM — thư viện ragas, tập test", None, None, None, None, None),
                  ("Faithfulness", "#3", f"=RAGAS!C{ragas_last + 1}", "tham khảo", None, None),
                  ("AnswerRelevancy", "#4", f"=RAGAS!D{ragas_last + 1}", "báo cáo", None, None),
                  ("AgentGoalAccuracy (không tham chiếu)", "#2", f"=RAGAS!E{ragas_last + 1}", "đối chiếu #1", None, None),
                  ("TopicAdherence (precision)", "#11", f"=RAGAS!F{ragas_last + 1}", "báo cáo", None, None)]
    header = 6
    for c, text in enumerate(["Độ đo", "Mã trong THANG_DO.md", "Lần này", "Ngưỡng", "Đạt ngưỡng?",
                              "Lần gốc (dev, cùng bộ chấm)"], start=1):
        ws.cell(header, c, text)
    _style_header(ws, header, 6)
    row = header
    for name, code, formula, target, bound, base_key in lines:
        row += 1
        ws.cell(row, 1, name).font = Font(name=FONT, size=10, bold=code is None)
        if code is None:
            ws.cell(row, 1).fill = PatternFill("solid", fgColor="F2F2F2")
            continue
        ws.cell(row, 2, code)
        if name.startswith("Chi phí 1.000"):
            formula = f"=C{row - 1}*1000"
        ws.cell(row, 3, formula)
        ws.cell(row, 4, target)
        if bound is not None:
            test = f"C{row}>={bound}" if bound > 0 else f"C{row}<={-bound}"
            ws.cell(row, 5, f'=IF(C{row}="","",IF({test},"Đạt","Chưa đạt"))')
        if base_m and base_key:
            ws.cell(row, 6, _base_value(base_m, base_key))
        pct = name.startswith(("Tỉ lệ", "  Tập", "Độ chính xác", "Câu có", "Sản phẩm thoả", "Chọn đúng", "An toàn"))
        for c in (3, 6):
            ws.cell(row, c).number_format = "0.0%" if pct else ("#,##0" if "Token" in name or "VNĐ" in name else "0.00")
        for c in range(2, 7):
            ws.cell(row, c).font = Font(name=FONT, size=10)
            ws.cell(row, c).border = THIN
    if base_m:
        ws.cell(header, 6).comment = Comment("Số cố định lấy từ summary.json của lần chạy gốc (tập dev), đã chấm lại bằng bộ chấm hiện "
                                             "hành; lần gốc chưa chạy giám khảo RAGAS.", "evals")
    ws.cell(row + 2, 1, "Số trên sheet này là công thức tính từ sheet \"Từng câu\" (Excel tính khi mở file). Phân vị dùng PERCENTILE "
                        "của Excel (nội suy) nên có thể lệch vài phần trăm giây so với report.md.").font = Font(name=FONT, size=9,
                                                                                                                italic=True)
    for c, w in zip("ABCDEF", (52, 12, 14, 12, 12, 18), strict=True):
        ws.column_dimensions[c].width = w
    ws["A2"].font = Font(name=FONT, size=10)
    ws["A4"].font = Font(name=FONT, size=10)


def sheet_notes(wb: Workbook, meta: dict) -> None:
    ws = wb.create_sheet("Ghi chú")
    text = [
        ("Đọc file này thế nào", True),
        ("- Tổng quan: các độ đo chính so với ngưỡng; định nghĩa từng độ đo và chuẩn gốc ở evals/THANG_DO.md.", False),
        ("- Theo nhóm: tỉ lệ đạt của từng nhóm câu hỏi, tách tập dev (dùng để sửa chatbot) và test (chỉ chạy lúc chốt).", False),
        ("- Từng câu: lọc cột \"Kết quả\" = ❌ để xem câu sai; cột \"Lý do sai\" là kết luận của bộ chấm tất định (đối chiếu PostgreSQL "
         "và Cài đặt cửa hàng). \"Giá đúng\" 4/4 = 4 giá được kiểm, cả 4 đúng; \"Thoả tiêu chí\" 6/6 = 6 sản phẩm gợi ý đều đúng tiêu chí "
         "khách nêu; \"—\" = câu không có mục đó. Các cột số thô dùng cho công thức được ẩn ở cuối bảng (bỏ ẩn để xem).", False),
        ("- RAGAS: điểm của giám khảo LLM (thư viện ragas) trên tập test; ô trống = độ đo không áp dụng cho câu đó.", False),
        ("Kết quả: ✅ đạt nội dung + dữ kiện + tool · ⚠️ nội dung đúng nhưng gọi tool không như kỳ vọng · ❌ sai.", False),
        ("", False),
        (f"Bộ câu hỏi {meta['version']} ({meta['items']} câu, dev {meta['splits']['dev']} / test {meta['splits']['test']}) — "
         f"các mục sửa đề so với bản trước:", True),
        *[(f"- {k}: {v}", False) for k, v in meta.get("errata", {}).items()],
        ("", False),
        ("Giới hạn của phép đo: xem THANG_DO.md mục 3 (giám khảo LLM không độc lập hoàn toàn, câu phải từ chối không chấm "
         "AnswerRelevancy, độ chính xác giá chấp nhận mọi giá của sản phẩm...).", False),
    ]
    for i, (line, bold) in enumerate(text, start=1):
        ws.cell(i, 1, line).font = Font(name=FONT, size=10, bold=bold)
    ws.column_dimensions["A"].width = 140


def sheet_passk(wb: Workbook, p: dict) -> None:
    """Độ ổn định: cùng bộ câu chạy k lần (passk.json do `run.py --passk` ghi)."""
    ws = wb.create_sheet("Ổn định (pass^k)")
    k = p["k"]
    ws.append([f"Chạy {k} lần: {', '.join(p['runs'])}. pass^1 = tỉ lệ đạt trung bình một lần; pass^{k} = tỉ lệ câu đạt ở CẢ {k} lần "
               "(chuẩn τ-bench). Khoảng tin cậy Wilson 95 %."])
    ws.append([])
    ws.append(["Phạm vi", "Số câu", "pass^1", f"pass^{k}", "Khoảng tin cậy: thấp", "Khoảng tin cậy: cao"])
    _style_header(ws, 3, 6)
    for name, b in [("Tất cả", p), *p["by_split"].items(), *p["by_group"].items()]:
        ws.append([name, b["items"], b["pass1"], b["pass_k"], *b["pass_k_ci95"]])
    ws.append([])
    ws.append([f"Lúc đạt lúc sai ({len(p['flaky'])})", ", ".join(p["flaky"]) or "—"])
    ws.append([f"Sai cả {k} lần ({len(p['never'])})", ", ".join(p["never"]) or "—"])
    for row in ws.iter_rows(min_row=4):
        for cell in row:
            cell.font = Font(name=FONT, size=10)
            if cell.column >= 3 and isinstance(cell.value, float):
                cell.number_format = "0.0%"
    for c, w in zip("ABCDEF", (34, 9, 10, 10, 16, 16), strict=True):
        ws.column_dimensions[c].width = w
    ws["A1"].font = Font(name=FONT, size=10, italic=True)


def sheet_rubric(wb: Workbook, rows: list[dict], scores: list[dict]) -> None:
    """Giám khảo rubric (rubric.jsonl) so với bộ chấm tất định: cột "Bất đồng" = các câu cần người đọc lại."""
    ws = wb.create_sheet("Rubric")
    ws.append(["Mã", "Câu hỏi", "Bộ chấm tất định", "Giám khảo rubric", "Bất đồng", "Lý do của giám khảo"])
    _style_header(ws, 1, 6)
    q = {r["id"]: r["q"] for r in rows}
    for s in scores:
        rubric = "✅" if s["pass"] else "❌"
        grader = "✅" if s["grader"] == "✅" else "❌"
        ws.append([s["id"], q.get(s["id"], ""), s["grader"], rubric, "Có" if rubric != grader else "", s.get("reason") or ""])
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.font = Font(name=FONT, size=10)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    for c, w in zip("ABCDEF", (8, 45, 12, 12, 9, 90), strict=True):
        ws.column_dimensions[c].width = w
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = f"A1:F{len(scores) + 1}"


def export(folder: Path, baseline: Path | None) -> Path:
    rows = sorted(_read(folder / "results.jsonl"), key=lambda r: r["id"])
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    meta = json.loads(meta_path().read_text(encoding="utf-8"))
    base_m, base_groups = None, {}
    if baseline:
        base_m = json.loads((baseline / "summary.json").read_text(encoding="utf-8"))["metrics"]
        base_groups = base_m["groups"]
    scores = _read(folder / "judge.jsonl")
    wb = Workbook()
    rate = "'Tổng quan'!$B$4"
    sheet_rows(wb, rows, rate)
    sheet_groups(wb, rows, base_groups)
    ragas_last = sheet_ragas(wb, rows, scores) if scores else None
    sheet_summary(wb.worksheets[0], rows, summary, base_m, ragas_last)
    if (folder / "passk.json").exists():
        sheet_passk(wb, json.loads((folder / "passk.json").read_text(encoding="utf-8")))
    if (rubric := _read(folder / "rubric.jsonl")):
        sheet_rubric(wb, rows, rubric)
    sheet_notes(wb, meta)
    wb.calculation.fullCalcOnLoad = True           # Excel tính lại mọi công thức khi mở
    out = folder / "ket-qua-danh-gia.xlsx"
    wb.save(out)
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    base = Path(sys.argv[sys.argv.index("--baseline") + 1]) if "--baseline" in sys.argv else None
    print(export(Path(sys.argv[1]), base))
