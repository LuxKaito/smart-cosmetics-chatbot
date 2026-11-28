"""Bốn bản MẪU vẽ luồng "một tin nhắn đi qua chatbot LuxBerry" theo bốn phong cách, để chủ dự án chọn trước khi vẽ bản chính
và dựng video. Nội dung luồng lấy từ docs/3-cong-nghe-va-luong-chay.md mục 4–5 (không thêm bớt thành phần).

Chạy:  python docs/superpowers/mockups/luong/make_flow_samples.py   -> ghi a.html … d.html cạnh tệp này
       (ảnh PNG do trình duyệt không giao diện chụp lại từ các tệp HTML này)
"""
from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).parent
W, H = 1600, 900
FONTS = ("<link rel='preconnect' href='https://fonts.googleapis.com'>"
         "<link href='https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700;800&family=Patrick+Hand&"
         "family=Mali:wght@500;700&family=Bricolage+Grotesque:wght@500;700;800&display=swap' rel='stylesheet'>")


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;")


def text(x, y, s, size=16, weight=500, fill="#111", anchor="middle", font=None, extra=""):
    lines = s.split("\n")
    fam = f" font-family=\"{font}\"" if font else ""
    out = f"<text x='{x}' y='{y}' font-size='{size}' font-weight='{weight}' fill='{fill}' text-anchor='{anchor}'{fam} {extra}>"
    for i, line in enumerate(lines):
        out += f"<tspan x='{x}' dy='{0 if i == 0 else size * 1.28}'>{esc(line)}</tspan>"
    return out + "</text>"


def rect(x, y, w, h, rx=14, fill="#fff", stroke="#111", sw=2, extra=""):
    return f"<rect x='{x}' y='{y}' width='{w}' height='{h}' rx='{rx}' fill='{fill}' stroke='{stroke}' stroke-width='{sw}' {extra}/>"


def path(points, color="#111", sw=2.5, marker="arr", dash="", extra=""):
    d = "M" + " L".join(f"{x},{y}" for x, y in points)
    da = f" stroke-dasharray='{dash}'" if dash else ""
    return (f"<path d='{d}' fill='none' stroke='{color}' stroke-width='{sw}' stroke-linejoin='round' stroke-linecap='round'"
            f"{da} marker-end='url(#{marker})' {extra}/>")


def marker(mid, color):
    return (f"<marker id='{mid}' viewBox='0 0 10 10' refX='8.5' refY='5' markerWidth='7' markerHeight='7' orient='auto-start-reverse'>"
            f"<path d='M0,0 L10,5 L0,10 z' fill='{color}'/></marker>")


def page(name: str, body: str, bg: str, font: str) -> None:
    html = (f"<!doctype html><html lang='vi'><head><meta charset='utf-8'>{FONTS}<style>html,body{{margin:0;background:{bg}}}"
            f"svg{{display:block;font-family:{font}}}</style></head><body>"
            f"<svg xmlns='http://www.w3.org/2000/svg' width='{W}' height='{H}' viewBox='0 0 {W} {H}'>{body}</svg></body></html>")
    (HERE / f"{name}.html").write_text(html, encoding="utf-8")


# ── Hình học dùng chung cho mẫu A và B: (x, y, rộng, cao, biểu tượng, tên, mô tả) ──
N = {
    "khach": (40, 170, 170, 110, "🙋‍♀️", "Khách", "gõ câu hỏi"),
    "web": (250, 170, 180, 110, "💬", "Trang chat", "Next.js · gắn\nphiên đăng nhập"),
    "api": (470, 170, 200, 110, "🖥️", "Máy chủ API", "FastAPI · xác thực\nkhoá hội thoại"),
    "chan": (710, 170, 220, 110, "🛡️", "Lớp chặn bằng luật", "bảo mật · chào hỏi\nkhông gọi AI"),
    "advisor": (975, 155, 240, 140, "🧠", "Advisor", "Gemini 3.5 Flash-Lite\nchọn công cụ\nviết câu trả lời"),
    "evaluator": (1320, 155, 250, 140, "🔎", "Evaluator", "Gemini 3.1 Flash-Lite\nchấm kết quả tìm\nchấm câu trả lời"),
    "t_sp": (560, 400, 300, 104, "🧴", "Sản phẩm và gợi ý", "routine · hồ sơ da · trí nhớ\n12 công cụ"),
    "t_don": (900, 400, 215, 104, "📦", "Đơn hàng", "2 công cụ\nchỉ đọc"),
    "t_lich": (1150, 400, 215, 104, "📅", "Đặt lịch", "5 công cụ, chờ\nkhách bấm Xác nhận"),
    "luat": (1395, 400, 180, 104, "✅", "Kiểm bằng luật", "giá, tên\nsản phẩm"),
    "neo4j": (560, 610, 300, 104, "🕸️", "Neo4j", "đồ thị tri thức\n+ trí nhớ dài hạn"),
    "pg": (900, 610, 215, 104, "🐘", "PostgreSQL", "qua MCP\nToolbox"),
    "mcp": (1150, 610, 215, 104, "✉️", "MCP đặt lịch", "PostgreSQL · Gmail\nGoogle Calendar"),
    "memory": (110, 600, 360, 116, "📝", "Memory-writer (chạy nền)", "sau khi trả lời, ghi điều đáng nhớ:\ndị ứng, tình trạng da, sở thích"),
}
TOPS = {v[1] for v in N.values()}


def mid(k, side):
    x, y, w, h = N[k][:4]
    return {"l": (x, y + h / 2), "r": (x + w, y + h / 2), "t": (x + w / 2, y), "b": (x + w / 2, y + h)}[side]


def sub_lines(x_center, y, h, sub, size, lh=1.28, shift=8):
    """Toạ độ dòng đầu để khối chữ nhiều dòng nằm giữa ô theo chiều dọc."""
    n = sub.count("\n") + 1
    return y + h / 2 + shift - (n - 1) * size * lh / 2 + size * 0.35


# (số bước, điểm đi qua, nhãn, vị trí nhãn, loại) — loại: main | tool | back | bg
EDGES = [
    (1, [mid("khach", "r"), mid("web", "l")], "", None, "main"),
    (2, [mid("web", "r"), mid("api", "l")], "", None, "main"),
    (3, [mid("api", "r"), mid("chan", "l")], "", None, "main"),
    (4, [mid("chan", "r"), (975, 225)], "", None, "main"),
    (5, [(1095, 295), (1095, 350), (710, 350), (710, 400)], "gọi công cụ", (900, 340), "tool"),
    (5, [(1095, 350), (1007, 350), (1007, 400)], "", None, "tool"),
    (5, [(1095, 350), (1257, 350), (1257, 400)], "", None, "tool"),
    (6, [(710, 504), (710, 610)], "đọc dữ liệu thật", (795, 562), "tool"),
    (6, [(1007, 504), (1007, 610)], "", None, "tool"),
    (6, [(1257, 504), (1257, 610)], "", None, "tool"),
    (7, [(1215, 200), (1320, 200)], "chấm", (1267, 188), "main"),
    (7, [(1320, 250), (1215, 250)], "viết lại", (1267, 274), "back"),
    (8, [(1485, 295), (1485, 400)], "", None, "main"),
    (9, [(1485, 504), (1485, 820), (70, 820), (70, 280)], "Câu trả lời hiện từng chữ, kèm thẻ sản phẩm", (860, 808), "back"),
    (0, [(820, 280), (820, 328), (170, 328), (170, 280)], "câu quen thuộc hoặc bị chặn: trả lời soạn sẵn", (495, 318), "back"),
    (10, [(240, 820), (240, 716)], "", None, "bg"),
    (10, [(470, 658), (560, 658)], "ghi nhớ", (515, 646), "bg"),
]


# ══ MẪU A — vẽ tay kiểu sổ tay (theo lối Daily Dose of DS) ══
def sample_a() -> None:
    f = "'Patrick Hand', 'Mali', cursive"
    b = ("<defs>" + marker("arr", "#1b1b1b") + marker("arrb", "#2f7de1") + marker("arrg", "#8a5cf6")
         + "<filter id='wob' x='-5%' y='-5%' width='110%' height='110%'><feTurbulence type='fractalNoise' baseFrequency='0.02' numOctaves='2' seed='7'/>"
         "<feDisplacementMap in='SourceGraphic' scale='4.5'/></filter>"
         "<filter id='grain'><feTurbulence type='fractalNoise' baseFrequency='1.1' numOctaves='2' seed='3'/>"
         "<feColorMatrix values='0 0 0 0 0.35  0 0 0 0 0.33  0 0 0 0 0.3  0 0 0 0.13 0'/></filter></defs>")
    b += f"<rect width='{W}' height='{H}' fill='#fbfaf6'/><rect width='{W}' height='{H}' filter='url(#grain)'/>"
    b += "<g filter='url(#wob)'>" + rect(14, 14, W - 28, H - 28, 26, "none", "#1b1b1b", 4) + "</g>"
    # tiêu đề: huy hiệu xanh + chữ viết tay
    b += "<g filter='url(#wob)'>" + rect(46, 40, 250, 74, 16, "#12b76a", "#0b7a47", 4) + "</g>"
    b += text(171, 93, "Chatbot", 54, 700, "#fff", font="'Mali', cursive")
    b += text(318, 94, "một tin nhắn đi qua những đâu?", 50, 700, "#1b1b1b", "start", "'Mali', cursive")
    b += text(1555, 88, "LuxBerry Beauty", 26, 400, "#555", "end")
    shapes, labels = "", ""
    for x, y, w, h, icon, name, sub in N.values():
        shapes += rect(x, y, w, h, 18, "#ffffff", "#1b1b1b", 3.2)
        pw = min(len(name) * 11.4 + 30, w - 12)
        size = 23 if len(name) * 11.4 + 30 <= w - 12 else 20
        labels += f"<g filter='url(#wob)'>{rect(x + 8, y - 20, pw, 36, 12, '#8a5cf6', '#5b34c9', 2.4)}</g>"
        labels += text(x + 8 + pw / 2, y + 5, name, size, 400, "#fff")
        labels += text(x + 34, y + h / 2 + 22, icon, 34, 400, font="'Segoe UI Emoji'")
        labels += text(x + 60 + (w - 68) / 2, sub_lines(0, y, h, sub, 18), sub, 18, 400, "#2a2a2a")
    lines = ""
    for _, pts, label, pos, kind in EDGES:
        color, mk, dash = {"main": ("#1b1b1b", "arr", ""), "tool": ("#1b1b1b", "arr", ""), "back": ("#2f7de1", "arrb", ""),
                           "bg": ("#8a5cf6", "arrg", "9 8")}[kind]
        pts = list(pts)
        if pts[-1][1] in TOPS and pts[-2][1] < pts[-1][1]:            # đi xuống vào đỉnh ô: dừng ở mép trên của nhãn tím
            pts[-1] = (pts[-1][0], pts[-1][1] - 22)
        lines += path(pts, color, 3.2, mk, dash)
        if label:
            labels += text(pos[0], pos[1], label, 21, 400, color)
    b += f"<g filter='url(#wob)'>{lines}{shapes}</g>{labels}"
    # chú giải
    b += path([(600, 856), (650, 856)], "#1b1b1b", 3.2) + text(662, 862, "câu hỏi đi vào", 20, 400, "#1b1b1b", "start")
    b += path([(830, 856), (880, 856)], "#2f7de1", 3.2, "arrb") + text(892, 862, "câu trả lời đi ra", 20, 400, "#2f7de1", "start")
    b += path([(1080, 856), (1130, 856)], "#8a5cf6", 3.2, "arrg", "9 8") + text(1142, 862, "chạy nền, khách không phải chờ", 20, 400, "#8a5cf6", "start")
    page("a", b, "#fbfaf6", f)


# ══ MẪU B — đánh số từng bước, khối màu theo nhóm (theo lối ByteByteGo) ══
def sample_b() -> None:
    f = "'Be Vietnam Pro', 'Segoe UI', sans-serif"
    tone = {"khach": "#fff3d6|#e0a100", "web": "#e7f0ff|#2f6fed", "api": "#e7f0ff|#2f6fed", "chan": "#ffe8e6|#e5484d",
            "advisor": "#ece7ff|#6e56cf", "evaluator": "#ece7ff|#6e56cf", "t_sp": "#e6f6ec|#2b9a66", "t_don": "#e6f6ec|#2b9a66",
            "t_lich": "#e6f6ec|#2b9a66", "luat": "#ffe8e6|#e5484d", "neo4j": "#e9f7fb|#0e7c9b", "pg": "#e9f7fb|#0e7c9b",
            "mcp": "#e9f7fb|#0e7c9b", "memory": "#f3f0ea|#6f6a60"}
    b = "<defs>" + marker("arr", "#1f2328") + marker("arrb", "#0969da") + marker("arrg", "#8b949e") + "</defs>"
    b += f"<rect width='{W}' height='{H}' fill='#ffffff'/>"
    b += text(44, 78, "Một tin nhắn đi qua chatbot LuxBerry như thế nào", 40, 800, "#1f2328", "start")
    b += rect(44, 96, 300, 10, 5, "#ffd33d", "none", 0)
    b += text(1556, 74, "10 bước · 3 mô hình AI · 18 công cụ", 19, 500, "#57606a", "end")
    # khung nhóm
    b += rect(540, 372, 845, 360, 20, "#fbfcfd", "#c9d1d9", 2, "stroke-dasharray='8 7'")
    b += rect(1120, 716, 250, 30, 15, "#1f2328", "none", 0) + text(1245, 737, "Công cụ và dữ liệu thật", 15, 600, "#fff")
    for k, (x, y, w, h, icon, name, sub) in N.items():
        fill, stroke = tone[k].split("|")
        b += rect(x, y, w, h, 14, fill, stroke, 2.2)
        size = min(19, (w - 66) / (len(name) * 0.6))
        b += text(x + 30, y + 40, icon, 26, 400, font="'Segoe UI Emoji'")
        b += text(x + 54, y + 36, name, round(size, 1), 700, "#1f2328", "start")
        n = sub.count("\n") + 1
        b += text(x + 16, y + (h - 46) / 2 + 52 - (n - 1) * 9.5, sub, 14.5, 500, "#424a53", "start")
    seen = set()
    for num, pts, label, pos, kind in EDGES:
        color, mk, dash = {"main": ("#1f2328", "arr", ""), "tool": ("#1f2328", "arr", ""), "back": ("#0969da", "arrb", ""),
                           "bg": ("#8b949e", "arrg", "7 6")}[kind]
        b += path(pts, color, 2.4, mk, dash)
        if label and kind != 'bg' or label == 'ghi nhớ':
            b += f"<rect x='{pos[0] - len(label) * 4.1 - 8}' y='{pos[1] - 17}' width='{len(label) * 8.2 + 16}' height='24' rx='6' fill='#fff'/>"
            b += text(pos[0], pos[1], label, 15, 600, color)
        if num and num not in seen:
            seen.add(num)
            (x1, y1), (x2, y2) = pts[0], pts[1]
            cx, cy = ((x1 + x2) / 2, (y1 + y2) / 2 - (0 if x1 == x2 else 0))
            if num in (5, 9):
                cx, cy = (1095, 322) if num == 5 else (1485, 600)
            if num == 6:
                cx, cy = (710, 540)
            if num == 10:
                cx, cy = (240, 770)
            if num == 7:
                cx, cy = (1267, 225)
            b += f"<circle cx='{cx}' cy='{cy}' r='14' fill='{'#0969da' if kind == 'back' else '#1f2328'}'/>" + text(cx, cy + 5.5, str(num), 15, 700, "#fff")
    steps = ["1  Khách gửi câu hỏi", "2  Trang chat gắn phiên đăng nhập", "3  Máy chủ xác thực, khoá hội thoại",
             "4  Lớp luật chặn câu xấu, trả lời câu quen", "5  Advisor chọn và gọi công cụ"]
    more = ["6  Công cụ đọc dữ liệu thật", "7  Evaluator chấm, sai thì viết lại", "8  Luật kiểm giá và tên sản phẩm",
            "9  Trả lời hiện từng chữ", "10  Ghi nhớ điều về khách (chạy nền)"]
    b += rect(110, 380, 390, 176, 14, "#f6f8fa", "#d0d7de", 1.5)
    for i, line in enumerate(steps):
        b += text(130, 412 + i * 29, line, 15, 500, "#1f2328", "start")
    b += text(110, 862, "  ·  ".join(more), 14.5, 500, "#424a53", "start")
    page("b", b, "#ffffff", f)


# ══ MẪU C — làn bơi theo thời gian, màu thương hiệu ══
def sample_c() -> None:
    f = "'Be Vietnam Pro', 'Segoe UI', sans-serif"
    rose, ink, mut = "#c2255c", "#2b2126", "#7a6a70"
    lanes = [("Khách", "#fff7f9"), ("Web, máy chủ", "#fdf1f5"), ("Ba mô hình AI", "#fbe9f0"), ("Công cụ, dữ liệu", "#f8e1ea")]
    b = "<defs>" + marker("arr", ink) + marker("arrb", rose) + marker("arrg", "#a8959c") + "</defs>" + f"<rect width='{W}' height='{H}' fill='#fffdfd'/>"
    b += text(60, 84, "Hành trình của một tin nhắn", 44, 800, ink, "start", "'Bricolage Grotesque', 'Be Vietnam Pro', sans-serif")
    b += text(60, 118, "Chatbot tư vấn LuxBerry Beauty — đọc từ trái sang phải", 19, 500, mut, "start")
    top, lh = 150, 170
    for i, (name, fill) in enumerate(lanes):
        y = top + i * lh
        b += rect(40, y, W - 80, lh - 10, 18, fill, "none", 0)
        b += f"<text x='72' y='{y + lh / 2 - 5}' font-size='16' font-weight='700' fill='{rose}' text-anchor='middle' transform='rotate(-90 72 {y + lh / 2 - 5})'>{name}</text>"

    def node(x, lane, w, name, sub, strong=False):
        y = top + lane * lh + 28
        nonlocal b
        b += rect(x, y, w, 104, 16, rose if strong else "#ffffff", rose if strong else "#e7c8d3", 2)
        b += text(x + w / 2, y + 40, name, 19, 700, "#fff" if strong else ink)
        b += text(x + w / 2, y + (64 if "\n" in sub else 72), sub, 14.5, 500, "#ffe3ec" if strong else mut)
        return x, y, w

    k = node(120, 0, 180, "Gõ câu hỏi", "“Da mình hay bong tróc,\nnên dùng gì?”")
    w1 = node(120, 1, 180, "Trang chat", "gắn phiên đăng nhập")
    a1 = node(340, 1, 200, "Máy chủ API", "xác thực · khoá hội thoại")
    g1 = node(580, 1, 210, "Lớp chặn bằng luật", "câu xấu, câu quen thuộc:\ntrả lời ngay, không gọi AI")
    ad = node(580, 2, 210, "Advisor", "chọn công cụ,\nviết câu trả lời", True)
    t1 = node(580, 3, 210, "18 công cụ", "sản phẩm · đơn hàng\nđặt lịch · hồ sơ da")
    d1 = node(830, 3, 230, "Dữ liệu thật", "Neo4j · PostgreSQL\nGmail · Google Calendar")
    ev = node(830, 2, 230, "Evaluator", "chấm kết quả tìm và câu\ntrả lời, sai thì viết lại", True)
    lu = node(1100, 1, 200, "Kiểm bằng luật", "giá và tên sản phẩm\nkhớp dữ liệu")
    out = node(1340, 0, 200, "Đọc câu trả lời", "hiện từng chữ,\nkèm thẻ sản phẩm")
    mw = node(1340, 2, 200, "Memory-writer", "chạy nền: ghi điều\nđáng nhớ về khách", True)
    mem = node(1340, 3, 200, "Trí nhớ dài hạn", "dị ứng · tình trạng da\nsở thích")

    def cx(n):
        return n[0] + n[2] / 2

    for pts, kind in [
        ([(cx(k), k[1] + 104), (cx(w1), w1[1])], "m"), ([(w1[0] + w1[2], w1[1] + 52), (a1[0], a1[1] + 52)], "m"),
        ([(a1[0] + a1[2], a1[1] + 52), (g1[0], g1[1] + 52)], "m"), ([(cx(g1), g1[1] + 104), (cx(ad), ad[1])], "m"),
        ([(cx(ad), ad[1] + 104), (cx(t1), t1[1])], "m"), ([(t1[0] + t1[2], t1[1] + 52), (d1[0], d1[1] + 52)], "m"),
        ([(ad[0] + ad[2], ad[1] + 36), (ev[0], ev[1] + 36)], "m"), ([(ev[0], ev[1] + 70), (ad[0] + ad[2], ad[1] + 70)], "b"),
        ([(cx(ev) + 60, ev[1]), (cx(ev) + 60, lu[1] + 52), (lu[0], lu[1] + 52)], "b"),
        ([(cx(lu), lu[1]), (cx(lu), out[1] + 76), (out[0], out[1] + 76)], "b"),
        ([(cx(out), out[1] + 104), (cx(mw), mw[1])], "g"), ([(cx(mw), mw[1] + 104), (cx(mem), mem[1])], "g"),
        ([(cx(g1), g1[1]), (cx(g1), k[1] + 36), (out[0], k[1] + 36)], "b"),
    ]:
        color, mk, dash = {"m": (ink, "arr", ""), "b": (rose, "arrb", ""), "g": ("#a8959c", "arrg", "7 6")}[kind]
        b += path(pts, color, 2.4, mk, dash)
    b += text(720, k[1] + 26, "câu quen thuộc hoặc bị chặn: trả lời soạn sẵn, không gọi AI", 14.5, 600, rose, "start")
    b += text(60, 866, "Mũi tên đen: câu hỏi đi vào · mũi tên hồng: câu trả lời đi ra · nét đứt: việc chạy nền, khách không phải chờ", 15, 500, mut, "start")
    page("c", b, "#fffdfd", f)


# ══ MẪU D — nền tối, Advisor ở giữa, các nhánh toả ra (hợp để dựng video) ══
def sample_d() -> None:
    f = "'Be Vietnam Pro', 'Segoe UI', sans-serif"
    bg, line, rose, gold, soft = "#1f1420", "#5b4560", "#ff6f9c", "#f2c56b", "#cdb9d1"
    b = ("<defs>" + marker("arr", soft) + marker("arrb", rose) + marker("arrg", gold)
         + "<radialGradient id='glow' cx='50%' cy='50%' r='50%'><stop offset='0' stop-color='#ff6f9c' stop-opacity='.38'/>"
         "<stop offset='1' stop-color='#ff6f9c' stop-opacity='0'/></radialGradient></defs>")
    b += f"<rect width='{W}' height='{H}' fill='{bg}'/><circle cx='800' cy='470' r='330' fill='url(#glow)'/>"
    b += text(60, 86, "Bên trong một câu trả lời", 44, 800, "#fff", "start", "'Bricolage Grotesque', 'Be Vietnam Pro', sans-serif")
    b += text(60, 122, "Chatbot tư vấn LuxBerry Beauty: ba mô hình AI, mười tám công cụ, dữ liệu thật", 19, 500, soft, "start")

    def chip(x, y, w, name, sub, color=line, h=92):
        nonlocal b
        b += rect(x, y, w, h, 16, "#2a1c2c", color, 2)
        b += text(x + w / 2, y + 36, name, 18.5, 700, "#fff")
        b += text(x + w / 2, y + (58 if "\n" in sub else 64), sub, 14, 500, soft)

    b += "<circle cx='800' cy='470' r='118' fill='#2a1c2c' stroke='#ff6f9c' stroke-width='3'/>"
    b += text(800, 452, "Advisor", 30, 800, "#fff") + text(800, 482, "Gemini 3.5 Flash-Lite", 15, 500, soft)
    b += text(800, 506, "chọn công cụ, viết câu trả lời", 14, 500, soft)
    # vào: trái
    chip(60, 230, 200, "Khách", "gõ câu hỏi")
    chip(60, 372, 200, "Trang chat", "gắn phiên đăng nhập")
    chip(60, 514, 200, "Máy chủ API", "xác thực · khoá hội thoại")
    chip(330, 424, 230, "Lớp chặn bằng luật", "câu xấu, câu quen thuộc:\nkhông gọi AI", rose)
    # ra: phải
    chip(1040, 300, 250, "Evaluator", "Gemini 3.1 Flash-Lite\nchấm, sai thì viết lại", gold)
    chip(1040, 470, 250, "Kiểm bằng luật", "giá và tên sản phẩm", rose)
    chip(1350, 386, 200, "Câu trả lời", "hiện từng chữ,\nkèm thẻ sản phẩm")
    # dưới: công cụ
    chip(390, 690, 260, "Sản phẩm và hồ sơ da", "12 công cụ → Neo4j", line, 84)
    chip(685, 716, 230, "Đơn hàng", "2 công cụ → PostgreSQL", line, 84)
    chip(950, 690, 230, "Đặt lịch", "5 công cụ → Gmail, Calendar", line, 84)
    # trên: trí nhớ
    chip(660, 190, 280, "Memory-writer", "chạy nền: ghi điều đáng nhớ về khách", gold, 80)
    for pts, kind in [
        ([(160, 322), (160, 372)], "m"), ([(160, 464), (160, 514)], "m"), ([(260, 560), (300, 560), (300, 470), (330, 470)], "m"),
        ([(560, 470), (682, 470)], "m"), ([(905, 415), (1040, 360)], "g"), ([(1040, 384), (916, 440)], "g"),
        ([(912, 505), (1040, 516)], "b"), ([(1290, 516), (1320, 516), (1320, 432), (1350, 432)], "b"),
        ([(735, 568), (540, 690)], "m"), ([(800, 588), (800, 716)], "m"), ([(865, 568), (1040, 690)], "m"),
        ([(800, 352), (800, 270)], "g"),
    ]:
        color, mk, dash = {"m": (soft, "arr", ""), "b": (rose, "arrb", ""), "g": (gold, "arrg", "7 6" if pts[0] == (800, 352) else "")}[kind]
        b += path(pts, color, 2.4, mk, dash)
    b += text(60, 866, "Mũi tên sáng: câu hỏi đi vào và gọi công cụ · hồng: câu trả lời đi ra · vàng: phần AI tự chấm và ghi nhớ", 15, 500, soft, "start")
    page("d", b, bg, f)


if __name__ == "__main__":
    for make in (sample_a, sample_b, sample_c, sample_d):
        make()
    print("wrote", [p.name for p in sorted(HERE.glob("*.html"))])
