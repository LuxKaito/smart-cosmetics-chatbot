"""Kiểm thử TOÀN BỘ chức năng phân tích da trên 100 ảnh ACNE04 (chuẩn bị bằng `prepare_test_100.py`), đúng như khách gửi một ảnh.

Mỗi ảnh đi qua đúng hàm của API: `analyze_photos` (kiểm ảnh nhạy cảm, kiểm chất lượng, chia vùng, mô hình mụn / sẹo, độ bóng,
độ đỏ, vết thâm, nếp nhăn) rồi `finalize` (không trả lời câu hỏi -> kết luận chỉ từ ảnh). So với chuyên gia của ACNE04:
mức độ (thang Hayashi 0–3, khác thang QĐ 75 nên so THỨ TỰ nặng nhẹ, không so trùng tên) và số nốt mụn chuyên gia đếm.

Chuyên gia ACNE04 đếm gần như chỉ tổn thương viêm (sẩn, mủ, nang), không đếm nhân mụn; thang QĐ 75 thì đếm cả nhân mụn. Vì vậy báo
cáo so số đếm hai cách: mọi loại mụn (như QĐ 75) và cùng cách với chuyên gia (viêm + nang).

Chạy (từ gốc repo):  uv run --with openpyxl python ml/skin/test_phan_tich_da_100.py
Chỉ dựng lại báo cáo từ `ket-qua.json` đã có:  ... test_phan_tich_da_100.py --bao-cao
Ra:  ml/skin/runs/kiem-thu-phan-tich-da-100-anh/
       anh-ket-qua/<mức chuyên gia>_<tên>.jpg   ảnh đã khoanh (cùng màu với trang web) + dải kết quả
       tong-hop.html                            xem cả 100 ảnh, lọc theo mức / độ lệch, bấm để phóng to
       ket-qua-tung-anh.xlsx                    mỗi ảnh một dòng
       bao-cao.md                               số liệu tóm tắt
"""
from __future__ import annotations

import html
import json
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from chatbot.skin.analysis import analyze_photos
from chatbot.skin.classify import LEVELS, SCAR_MAX_SIZE, SCAR_MIN, SCARS, finalize

HERE = Path(__file__).parent
DATA = HERE / "data" / "acne04"
OUT = HERE / "runs" / "kiem-thu-phan-tich-da-100-anh"
HAYASHI = ["nhẹ (0–5 nốt)", "vừa (6–20)", "nặng (21–50)", "rất nặng (> 50)"]
# Cùng màu với trang web (`frontend/src/lib/skin/annotations.ts`)
COLORS = {"closed_comedo": "#F5C400", "open_comedo": "#F5C400", "papule": "#FF2D6F", "pustule": "#FF2D6F",
          "nodule": "#9B5CFF", "atrophic_scar": "#00C2FF", "hypertrophic_scar": "#00C2FF", "red": "#FF8A00", "dark": "#8D5A2B"}
LEGEND = [("Nhân mụn", "#F5C400"), ("Mụn viêm", "#FF2D6F"), ("Nang / cục", "#9B5CFF"), ("Sẹo", "#00C2FF"),
          ("Thâm đỏ", "#FF8A00"), ("Thâm đen", "#8D5A2B")]
FONT = "C:/Windows/Fonts/arial.ttf"
VIEW_SIDE = 1400


def font(size: int):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default()


def spearman(a, b) -> float:
    ra, rb = (np.argsort(np.argsort(x, kind="stable"), kind="stable").astype(float) for x in (a, b))
    return float(np.corrcoef(ra, rb)[0, 1])


def view_of(analysis: dict) -> tuple[str, list[dict], list[dict], dict]:
    """(nhánh xử lý, các khung, các vết thâm, đa giác vùng) của ảnh duy nhất khách gửi."""
    name = analysis["names"][0]
    marks = analysis["measures"].get("marks", {}).get(name, [])
    if name == "front":
        return "ảnh mặt", analysis["detections"], marks, analysis.get("regions") or {}
    if name in ("left", "right"):
        side = analysis["measures"]["sides"][name]
        return "ảnh nghiêng", side["detections"], marks, side.get("regions") or {}
    return "ảnh cận", analysis["measures"]["closeups"][0]["detections"], marks, {}


def draw(img: Image.Image, dets: list[dict], marks: list[dict], regions: dict, lines: list[str], ok: bool) -> Image.Image:
    W, H = img.size
    s = VIEW_SIDE / max(W, H)
    im = img.resize((round(W * s), round(H * s)), Image.LANCZOS)
    w, h = im.size
    d = ImageDraw.Draw(im)
    for poly in regions.values():
        d.line([(x * w, y * h) for x, y in poly] + [(poly[0][0] * w, poly[0][1] * h)], fill=(255, 255, 255), width=2)
    for m in marks:
        pts = [(x * w, y * h) for x, y in m["outline"]]
        if len(pts) > 2:
            d.line(pts + [pts[0]], fill=COLORS.get(m["kind"], "#FFFFFF"), width=2)
    for det in dets:
        x1, y1, x2, y2 = det["box"]
        rx = max(0.012 * w, (x2 - x1) / 2 * 1.2 * w)          # như `lesionEllipse` của trang web
        ry = max(0.012 * w, (y2 - y1) / 2 * 1.2 * h)
        cx, cy = (x1 + x2) / 2 * w, (y1 + y2) / 2 * h
        d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], outline=(0, 0, 0), width=5)
        d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], outline=COLORS.get(det["kind"], "#FFFFFF"), width=3)
    f, small = font(26), font(20)
    band = 46 + 34 * len(lines)
    out = Image.new("RGB", (w, h + band), "white")
    out.paste(im, (0, band))
    od = ImageDraw.Draw(out)
    od.rectangle([0, 0, w, band - 6], fill="#E8F5E9" if ok else "#FFEBEE")
    for i, line in enumerate(lines):
        od.text((16, 10 + 34 * i), line, fill="#111111", font=f)
    x = 16
    for label, color in LEGEND:
        od.ellipse([x, band - 38, x + 18, band - 20], outline=color, width=4)
        od.text((x + 24, band - 42), label, fill="#333333", font=small)
        x += 40 + int(od.textlength(label, font=small))
    return out


def main() -> None:
    meta = json.loads((DATA / "test_100.json").read_text(encoding="utf-8"))
    (OUT / "anh-ket-qua").mkdir(parents=True, exist_ok=True)
    rows = []
    start = time.time()
    for i, (name, m) in enumerate(sorted(meta.items(), key=lambda kv: (kv[1]["level"], kv[0])), 1):
        data = (DATA / "test_100" / name).read_bytes()
        out_name = f"muc{m['level']}_{Path(name).stem}.jpg"
        row = {"anh": out_name, "muc_chuyen_gia": m["level"], "muc_chuyen_gia_ten": HAYASHI[m["level"]],
               "so_not_chuyen_gia": m["expert_count"], "co_dau_moc": m["landmarks"] is not None}
        t0 = time.time()
        try:
            a = analyze_photos([(data, m["landmarks"])])
        except Exception as e:                                  # ảnh bị từ chối: ghi lại, không dừng cả lần test
            row.update({"nhanh": "bị từ chối", "loi": f"{type(e).__name__}: {getattr(e, 'message', e)}"})
            img = Image.open(DATA / "test_100" / name).convert("RGB")
            draw(img, [], [], {}, [f"{HAYASHI[m['level']]} · chuyên gia đếm {m['expert_count']} nốt",
                                    f"BỊ TỪ CHỐI: {row['loi'][:90]}"], False).save(OUT / "anh-ket-qua" / out_name, quality=88)
            rows.append(row)
            continue
        r = finalize(a["zones"], {}, a["acne_by_region"], a["measures"], a["quality"], a["names"])
        branch, dets, marks, regions = view_of(a)
        kinds = Counter(d["kind"] for d in dets)
        scars = sum(kinds[k] for k in SCARS)
        acne = sum(v for k, v in kinds.items() if k not in SCARS)
        level = r["acne_level"]
        concerns = ", ".join(f"{c['label']} ({c['level']})" for c in r["concerns"]) or "—"
        row.update({
            "nhanh": branch, "thoi_gian_s": round(time.time() - t0, 1), "muc_he_thong": level,
            "muc_he_thong_so": LEVELS.index(level), "so_not_he_thong": acne,
            "nhan_mun": kinds["closed_comedo"] + kinds["open_comedo"], "mun_viem": kinds["papule"] + kinds["pustule"],
            "nang_cuc": kinds["nodule"], "seo": scars, "tham_do": sum(x["kind"] == "red" for x in marks),
            "tham_den": sum(x["kind"] == "dark" for x in marks), "loai_da": r["display_type"], "van_de": concerns,
            "khuyen_gap_bac_si": bool(r.get("see_doctor")), "ghi_chu_anh": "; ".join((r.get("capture") or {}).get("notes", [])),
        })
        ok = abs(row["muc_he_thong_so"] - m["level"]) <= 1
        lines = [f"Chuyên gia: {HAYASHI[m['level']]} · đếm {m['expert_count']} nốt",
                 f"Hệ thống: mụn {level} · {acne} nốt (nhân {row['nhan_mun']}, viêm {row['mun_viem']}, nang {row['nang_cuc']})"
                 f" · sẹo {scars} · thâm {row['tham_do'] + row['tham_den']} · {branch}"]
        draw(Image.open(DATA / "test_100" / name).convert("RGB"), dets, marks, regions, lines, ok).save(
            OUT / "anh-ket-qua" / out_name, quality=88)
        rows.append(row)
        print(f"[{i:3d}/100] {out_name}: {branch}, chuyên gia {m['expert_count']} nốt / hệ thống {acne}, mức {level}")
    (OUT / "ket-qua.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    write_xlsx(rows)
    write_html(rows)
    write_report(rows, time.time() - start)
    print("Xong:", OUT)


def write_xlsx(rows: list[dict]) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    cols = [("anh", "Ảnh"), ("muc_chuyen_gia_ten", "Mức chuyên gia (Hayashi)"), ("so_not_chuyen_gia", "Số nốt chuyên gia"),
            ("nhanh", "Nhánh xử lý"), ("muc_he_thong", "Mức hệ thống (QĐ 75)"), ("so_not_he_thong", "Số nốt hệ thống"),
            ("nhan_mun", "Nhân mụn"), ("mun_viem", "Mụn viêm"), ("nang_cuc", "Nang / cục"), ("seo", "Sẹo"),
            ("tham_do", "Thâm đỏ"), ("tham_den", "Thâm đen"), ("loai_da", "Loại da (chỉ từ ảnh)"), ("van_de", "Vấn đề da"),
            ("khuyen_gap_bac_si", "Khuyên gặp bác sĩ"), ("ghi_chu_anh", "Ghi chú ảnh"), ("thoi_gian_s", "Thời gian (s)"),
            ("loi", "Lỗi")]
    wb = Workbook()
    ws = wb.active
    ws.title = "Từng ảnh"
    ws.append([c[1] for c in cols])
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="DCE6F2")
    for r in rows:
        ws.append([r.get(k) for k, _ in cols])
        ws.cell(ws.max_row, 1).hyperlink = f"anh-ket-qua/{r['anh']}"
    for col, width in zip("ABCDEFGHIJKLMNOPQR", (24, 22, 12, 12, 16, 12, 10, 10, 10, 8, 9, 9, 22, 60, 12, 40, 10, 40), strict=True):
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "B2"
    wb.save(OUT / "ket-qua-tung-anh.xlsx")


def write_html(rows: list[dict]) -> None:
    cards = []
    for r in rows:
        diff = abs(r.get("muc_he_thong_so", -9) - r["muc_chuyen_gia"]) if "muc_he_thong_so" in r else 9
        tag = "lech-nhieu" if diff >= 2 else "khop"
        text = (f"{html.escape(r['muc_chuyen_gia_ten'])} · CG {r['so_not_chuyen_gia']} nốt<br>"
                + (f"HT: {html.escape(r['muc_he_thong'])} · {r['so_not_he_thong']} nốt · sẹo {r['seo']} · {html.escape(r['nhanh'])}"
                   if "muc_he_thong" in r else f"<b>{html.escape(r['nhanh'])}</b>"))
        cards.append(f'<figure class="card {tag}" data-level="{r["muc_chuyen_gia"]}" data-tag="{tag}">'
                     f'<a href="anh-ket-qua/{r["anh"]}" target="_blank"><img loading="lazy" src="anh-ket-qua/{r["anh"]}"></a>'
                     f"<figcaption>{html.escape(r['anh'])}<br>{text}</figcaption></figure>")
    page = f"""<!doctype html><html lang="vi"><meta charset="utf-8"><title>Kiểm thử phân tích da — 100 ảnh ACNE04</title>
<style>body{{font-family:Segoe UI,Arial,sans-serif;margin:20px;background:#fafafa}}h1{{font-size:22px}}
.bar{{position:sticky;top:0;background:#fafafa;padding:8px 0;z-index:2}}button{{margin:2px;padding:6px 12px;border:1px solid #bbb;
border-radius:6px;background:#fff;cursor:pointer}}button.on{{background:#1f6feb;color:#fff;border-color:#1f6feb}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:12px}}
.card{{margin:0;background:#fff;border-radius:8px;border:3px solid #cfe8d4;overflow:hidden}}.card.lech-nhieu{{border-color:#f3b8b8}}
.card img{{width:100%;display:block}}figcaption{{font-size:12px;padding:6px 8px;line-height:1.45}}</style>
<h1>Kiểm thử phân tích da — 100 ảnh ACNE04</h1>
<p>Viền xanh: mức hệ thống lệch chuyên gia tối đa 1 bậc · viền đỏ: lệch từ 2 bậc. CG = chuyên gia, HT = hệ thống. Bấm ảnh để phóng to.</p>
<div class="bar">Mức chuyên gia: <button data-f="level" data-v="all" class="on">Tất cả</button>
{''.join(f'<button data-f="level" data-v="{i}">{html.escape(t)}</button>' for i, t in enumerate(HAYASHI))}
&nbsp; Độ lệch: <button data-f="tag" data-v="all" class="on">Tất cả</button><button data-f="tag" data-v="khop">Khớp (≤ 1 bậc)</button>
<button data-f="tag" data-v="lech-nhieu">Lệch nhiều</button></div>
<div class="grid">{''.join(cards)}</div>
<script>const f={{level:"all",tag:"all"}};document.querySelectorAll("button").forEach(b=>b.onclick=()=>{{f[b.dataset.f]=b.dataset.v;
document.querySelectorAll(`button[data-f=${{b.dataset.f}}]`).forEach(x=>x.classList.toggle("on",x===b));
document.querySelectorAll(".card").forEach(c=>c.style.display=(f.level==="all"||c.dataset.level===f.level)&&
(f.tag==="all"||c.dataset.tag===f.tag)?"":"none")}});</script></html>"""
    (OUT / "tong-hop.html").write_text(page, encoding="utf-8")


def write_report(rows: list[dict], seconds: float) -> None:
    done = [r for r in rows if "muc_he_thong" in r]
    rejected = [r for r in rows if "muc_he_thong" not in r]
    branches = Counter(r["nhanh"] for r in rows)
    lines = ["# Kiểm thử phân tích da — 100 ảnh ACNE04", "",
             f"Luật sẹo đang dùng: điểm ≥ {SCAR_MIN}, cạnh khung ≤ {SCAR_MAX_SIZE:.0%} cạnh ảnh."
             + (f" Thời gian chạy: {seconds / 60:.1f} phút." if seconds else ""), "",
             "## Ảnh đi nhánh nào", "", "| Nhánh | Số ảnh |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in branches.most_common()]
    if rejected:
        lines += ["", "Ảnh bị từ chối: " + "; ".join(f"{r['anh']} ({r['loi']})" for r in rejected)]
    if done:
        exp_lv = [r["muc_chuyen_gia"] for r in done]
        sys_lv = [r["muc_he_thong_so"] for r in done]
        exp_n = [r["so_not_chuyen_gia"] for r in done]
        sys_n = [r["so_not_he_thong"] for r in done]
        lines += ["", "## Mức độ mụn: hệ thống (QĐ 75) so với chuyên gia (Hayashi)", "",
                  f"Tương quan thứ tự (Spearman) giữa hai mức: **{spearman(exp_lv, sys_lv):.2f}** · giữa hai số đếm: "
                  f"**{spearman(exp_n, sys_n):.2f}** (1 = cùng thứ tự hoàn toàn).", "",
                  "| Chuyên gia \\ Hệ thống | " + " | ".join(LEVELS) + " |", "|---|" + "---|" * len(LEVELS)]
        for lv in range(4):
            sub = [r for r in done if r["muc_chuyen_gia"] == lv]
            lines.append(f"| {HAYASHI[lv]} | " + " | ".join(str(sum(r["muc_he_thong"] == L for r in sub)) for L in LEVELS) + " |")
        inflamed = [r["mun_viem"] + r["nang_cuc"] for r in done]
        hay = [0 if n <= 5 else 1 if n <= 20 else 2 if n <= 50 else 3 for n in inflamed]
        lines += ["", "## Cùng cách đếm với chuyên gia (chỉ mụn viêm + nang)", "",
                  f"Tương quan thứ tự với số nốt chuyên gia: **{spearman(exp_n, inflamed):.2f}** (đếm mọi loại mụn: "
                  f"{spearman(exp_n, sys_n):.2f}). Quy số viêm + nang ra thang Hayashi: đúng mức "
                  f"**{np.mean([a == b for a, b in zip(hay, exp_lv, strict=True)]):.0%}**, lệch tối đa một bậc "
                  f"**{np.mean([abs(a - b) <= 1 for a, b in zip(hay, exp_lv, strict=True)]):.0%}**.", "",
                  "| Mức chuyên gia | Chuyên gia đếm (trung vị) | Hệ thống: viêm + nang | Hệ thống: nhân mụn |", "|---|---|---|---|"]
        for lv in range(4):
            sub = [(r, n) for r, n in zip(done, inflamed, strict=True) if r["muc_chuyen_gia"] == lv]
            if sub:
                lines.append(f"| {HAYASHI[lv]} | {np.median([r['so_not_chuyen_gia'] for r, _ in sub]):.0f} | "
                             f"{np.median([n for _, n in sub]):.0f} | {np.median([r['nhan_mun'] for r, _ in sub]):.0f} |")
        lines += ["", "## Số nốt mụn đếm được (mọi loại, như thang QĐ 75)", "", "| Mức chuyên gia | Số ảnh | Chuyên gia đếm (trung vị) | Hệ thống đếm (trung vị) |"
                  " Hệ thống / chuyên gia (trung vị) |", "|---|---|---|---|---|"]
        for lv in range(4):
            sub = [r for r in done if r["muc_chuyen_gia"] == lv]
            if sub:
                ratio = np.median([r["so_not_he_thong"] / max(r["so_not_chuyen_gia"], 1) for r in sub])
                lines.append(f"| {HAYASHI[lv]} | {len(sub)} | {np.median([r['so_not_chuyen_gia'] for r in sub]):.0f} | "
                             f"{np.median([r['so_not_he_thong'] for r in sub]):.0f} | {ratio:.2f} |")
        lines += ["", "## Sẹo, thâm, lời khuyên", "",
                  f"- Ảnh có khoanh sẹo: {sum(r['seo'] > 0 for r in done)} / {len(done)} (tổng {sum(r['seo'] for r in done)} khung).",
                  f"- Ảnh có khoanh thâm: {sum(r['tham_do'] + r['tham_den'] > 0 for r in done)} / {len(done)}.",
                  f"- Ảnh được khuyên gặp bác sĩ: {sum(r['khuyen_gap_bac_si'] for r in done)} / {len(done)} "
                  f"(chuyên gia chấm rất nặng: {sum(r['muc_chuyen_gia'] == 3 for r in done)}).",
                  "", "ACNE04 không có nhãn sẹo / thâm: xem bằng mắt ở `tong-hop.html`."]
    (OUT / "bao-cao.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if "--bao-cao" in sys.argv:
        write_report(json.loads((OUT / "ket-qua.json").read_text(encoding="utf-8")), 0)
    else:
        main()
