"""Vẽ hai luồng của hệ thống — "một tin nhắn đi qua chatbot" và "Phân tích da" — theo kiểu vẽ tay (kiểu A: nhãn tím, mũi tên
đen vào / xanh ra / tím nét đứt cho việc chạy nền). Hai hình đầy đủ, khối màu đánh số (kiểu B) nằm ở `make_full.py`, dùng lại
bảng màu và các hàm vẽ của tệp này.

Nội dung lấy từ mã nguồn và docs/3-cong-nghe-va-luong-chay.md (mục 4–5): 19 công cụ (12 + 2 + 5), 3 trợ lý AI trên 2 mô hình,
thứ tự Advisor -> kiểm bằng luật -> Evaluator. Hình học + chữ nằm ở `FLOWS` và cũng được ghi ra `flow-spec.json` để video
(Remotion) vẽ đúng cùng một hình.

Chạy:  python docs/images/src/make_flows.py     -> docs/images/src/luong-*.html (rồi `uv run docs/build.py images` chụp ra PNG)
Biểu tượng: lucide (giấy phép ISC), lấy sẵn vào `icons.json`.
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent
W, H = 1600, 900
ICONS = json.loads((HERE / "icons.json").read_text(encoding="utf-8"))
ICONS["s_nhan"] = [["path", {"d": "M2 8c2-2 4-2 6 0s4 2 6 0 4-2 6 0"}], ["path", {"d": "M2 13c2-2 4-2 6 0s4 2 6 0 4-2 6 0"}],
                   ["path", {"d": "M2 18c2-2 4-2 6 0s4 2 6 0 4-2 6 0"}]]
ICONS["s_hoi"] = [*ICONS["web"], ["path", {"d": "M9.6 9.2a2.5 2.5 0 0 1 4.8.9c0 1.6-2.4 2.1-2.4 3.4"}], ["path", {"d": "M12 16.6h.01"}]]
FONTS = ("<link rel='preconnect' href='https://fonts.googleapis.com'>"
         "<link href='https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700;800&family=Patrick+Hand&"
         "family=Mali:wght@500;700&display=swap' rel='stylesheet'>")


def box(x, y, w, h, name, sub):
    return {"x": x, "y": y, "w": w, "h": h, "name": name, "sub": sub}


def edge(step, pts, kind="main", label="", at=None):
    return {"step": step, "pts": [list(p) for p in pts], "kind": kind, "label": label, "at": list(at) if at else None}


CHAT = {
    "title": ("Chatbot", "một tin nhắn đi qua những đâu?"),
    "title_b": "Một tin nhắn đi qua chatbot LuxBerry như thế nào",
    "facts": "10 bước · 3 trợ lý AI · 19 công cụ",
    "group": {"rect": [520, 372, 805, 360], "label": "Công cụ và dữ liệu thật", "label_at": [1070, 716, 240]},
    "nodes": {
        "khach": box(40, 170, 170, 110, "Khách", "gõ câu hỏi"),
        "web": box(250, 170, 180, 110, "Trang chat", "Next.js · gắn\nphiên đăng nhập"),
        "api": box(470, 170, 200, 110, "Máy chủ API", "FastAPI · xác thực\nkhoá hội thoại"),
        "chan": box(710, 170, 220, 110, "Lớp chặn bằng luật", "bảo mật · chào hỏi\nkhông gọi AI"),
        "advisor": box(975, 155, 240, 140, "Advisor", "Gemini 3.5 Flash-Lite\nchọn công cụ\nviết câu trả lời"),
        "luat": box(1330, 155, 240, 140, "Kiểm bằng luật", "giá và tên sản phẩm\nphải khớp dữ liệu\nkhông gọi AI"),
        "t_sp": box(540, 400, 290, 104, "Sản phẩm và gợi ý", "routine · hồ sơ da · trí nhớ\n12 công cụ"),
        "t_don": box(860, 400, 180, 104, "Đơn hàng", "2 công cụ\nchỉ đọc"),
        "t_lich": box(1065, 400, 250, 116, "Đặt lịch", "5 công cụ · chờ khách\nbấm Xác nhận · thêm vào\nlịch Apple hoặc Google"),
        "evaluator": box(1345, 400, 230, 116, "Evaluator", "Gemini 3.1 Flash-Lite\nchấm kết quả tìm\nvà câu trả lời"),
        "neo4j": box(540, 610, 290, 104, "Neo4j", "đồ thị tri thức\n+ trí nhớ dài hạn"),
        "pg": box(860, 610, 180, 104, "PostgreSQL", "qua MCP\nToolbox"),
        "mcp": box(1065, 610, 250, 104, "MCP đặt lịch", "PostgreSQL · Gmail\nlịch Google cửa hàng"),
        "memory": box(110, 600, 360, 116, "Memory-writer (chạy nền)", "sau khi trả lời, ghi điều đáng nhớ:\ndị ứng, tình trạng da, sở thích"),
    },
    "edges": [
        edge(1, [(210, 225), (250, 225)]), edge(2, [(430, 225), (470, 225)]), edge(3, [(670, 225), (710, 225)]),
        edge(4, [(930, 225), (975, 225)]),
        edge(5, [(1095, 295), (1095, 350), (685, 350), (685, 400)], "tool", "gọi công cụ", (880, 340)),
        edge(5, [(1095, 350), (950, 350), (950, 400)], "tool"), edge(5, [(1095, 350), (1190, 350), (1190, 400)], "tool"),
        edge(6, [(685, 504), (685, 610)], "tool", "đọc dữ liệu thật", (772, 562)),
        edge(6, [(950, 504), (950, 610)], "tool"), edge(6, [(1190, 516), (1190, 610)], "tool"),
        edge(7, [(1215, 200), (1330, 200)], "main", "bản nháp", (1272, 188)),
        edge(0, [(1330, 250), (1215, 250)], "back", "viết lại", (1272, 274)),
        edge(8, [(1460, 295), (1460, 400)]),
        edge(9, [(1460, 516), (1460, 820), (70, 820), (70, 280)], "back", "Câu trả lời hiện từng chữ, kèm thẻ sản phẩm", (860, 808)),
        edge(0, [(820, 280), (820, 328), (170, 328), (170, 280)], "back", "câu quen thuộc hoặc bị chặn: trả lời soạn sẵn", (495, 318)),
        edge(10, [(240, 820), (240, 716)], "bg"), edge(10, [(470, 658), (540, 658)], "bg", "ghi nhớ", (505, 646)),
    ],
    "num_at": {5: (1095, 322), 6: (685, 540), 9: (1460, 600), 10: (240, 770), 7: (1272, 225), 8: (1460, 348)},
    "steps": ["Khách gửi câu hỏi", "Trang chat gắn phiên đăng nhập", "Máy chủ xác thực, khoá hội thoại", "Lớp luật chặn câu xấu, trả lời câu quen",
              "Advisor chọn và gọi công cụ", "Công cụ đọc dữ liệu thật", "Luật kiểm giá và tên sản phẩm", "Evaluator chấm, sai thì viết lại",
              "Trả lời hiện từng chữ", "Ghi nhớ điều về khách (chạy nền)"],
    "steps_box": [110, 380, 390, 176],
    "legend": [("main", "câu hỏi đi vào"), ("back", "câu trả lời đi ra"), ("bg", "chạy nền, khách không phải chờ")],
}

SKIN = {
    "title": ("Phân tích da", "từ khuôn mặt tới routine"),
    "title_b": "Phân tích da: từ khuôn mặt tới routine",
    "facts": "10 bước · 2 mô hình tự huấn luyện · Gemini không nhìn ảnh",
    "group": {"rect": [1170, 132, 410, 392], "label": "Ba phép đo trên ảnh", "label_at": [1265, 508, 220]},
    "nodes": {
        "s_dt": box(40, 170, 240, 110, "Điện thoại", "quét ba góc: thẳng,\ntrái, phải"),
        "s_mt": box(40, 330, 240, 110, "Máy tính", "quét bằng webcam; ảnh\ncó sẵn: gửi trong chat"),
        "s_moc": box(330, 250, 230, 110, "Trình duyệt", "tìm 478 điểm mốc\ntrên khuôn mặt"),
        "s_kt": box(610, 250, 230, 110, "Kiểm ảnh", "không thấy da: dừng\nmờ, tối: có ghi chú"),
        "s_vung": box(890, 250, 230, 110, "Chia năm vùng da", "trán · mũi · cằm\nhai má"),
        "s_mun": box(1190, 160, 370, 100, "Mụn", "mô hình tự huấn luyện\nđếm nốt theo loại và theo vùng"),
        "s_nhan": box(1190, 282, 370, 100, "Nếp nhăn", "mô hình tự huấn luyện\ntrán · quanh mắt · quanh miệng"),
        "s_do": box(1190, 404, 370, 100, "Đỏ và bóng dầu", "đo bằng màu sắc\nkhông dùng AI"),
        "s_hoi": box(1250, 640, 310, 116, "Ba câu hỏi", "dầu · khô · nhạy cảm\n(ảnh không nói được)"),
        "s_luat": box(955, 640, 250, 116, "Luật xếp loại", "loại da và mức độ\ntừng vấn đề"),
        "s_gemini": box(650, 640, 260, 116, "Gemini giải thích", "chỉ nhận con số\nkhông nhìn ảnh"),
        "s_kq": box(345, 640, 260, 116, "Kết quả", "lưu số liệu · ảnh chỉ lưu\nkhi khách đồng ý"),
        "s_routine": box(40, 640, 260, 116, "Routine", "khi khách bấm\ntừ đồ thị Neo4j"),
    },
    "edges": [
        edge(1, [(280, 225), (305, 225), (305, 290), (330, 290)]), edge(1, [(280, 385), (305, 385), (305, 320), (330, 320)]),
        edge(2, [(560, 305), (610, 305)]), edge(3, [(840, 305), (890, 305)]),
        edge(4, [(1120, 305), (1150, 305), (1150, 210), (1190, 210)], "tool"), edge(4, [(1120, 305), (1150, 305), (1150, 332), (1190, 332)], "tool"),
        edge(4, [(1150, 332), (1150, 454), (1190, 454)], "tool"),
        edge(5, [(1405, 524), (1405, 640)], "main", "số đo theo vùng", (1318, 592)),
        edge(6, [(1250, 698), (1205, 698)], "back"), edge(7, [(955, 698), (910, 698)], "back"), edge(8, [(650, 698), (605, 698)], "back"),
        edge(9, [(345, 698), (300, 698)], "back"),
    ],
    "num_at": {1: (305, 305), 4: (1150, 270), 5: (1405, 560)},
    "steps": ["Lấy hình: quét ba góc / ảnh trong chat", "Tìm điểm mốc khuôn mặt (tại máy khách)", "Kiểm ảnh: an toàn, có thấy da", "Chia năm vùng da, chạy ba phép đo",
              "Gộp số đo theo vùng", "Hỏi ba câu ảnh không trả lời được", "Luật xếp loại da và mức độ", "Gemini viết lời giải thích",
              "Lưu lại; chatbot đọc đúng kết quả này", "Khách bấm: dựng routine"],
    "steps_box": [330, 400, 520, 176],
    "legend": [("main", "ảnh và số đo đi vào"), ("back", "kết quả hình thành")],
}
FLOWS = {"chat": CHAT, "skin": SKIN}


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;")


def text(x, y, s, size=16, weight=500, fill="#111", anchor="middle", font=None):
    fam = f" font-family=\"{font}\"" if font else ""
    out = f"<text x='{x}' y='{round(y, 1)}' font-size='{size}' font-weight='{weight}' fill='{fill}' text-anchor='{anchor}'{fam}>"
    for i, line in enumerate(s.split("\n")):
        out += f"<tspan x='{x}' dy='{0 if i == 0 else round(size * 1.28, 1)}'>{esc(line)}</tspan>"
    return out + "</text>"


def rect(x, y, w, h, rx=14, fill="#fff", stroke="#111", sw=2.0, extra=""):
    return f"<rect x='{x}' y='{y}' width='{w}' height='{h}' rx='{rx}' fill='{fill}' stroke='{stroke}' stroke-width='{sw}' {extra}/>"


def path(pts, color, sw, marker, dash=""):
    d = "M" + " L".join(f"{x},{y}" for x, y in pts)
    da = f" stroke-dasharray='{dash}'" if dash else ""
    return (f"<path d='{d}' fill='none' stroke='{color}' stroke-width='{sw}' stroke-linejoin='round' stroke-linecap='round'{da} "
            f"marker-end='url(#{marker})'/>")


def marker(mid, color):
    return (f"<marker id='{mid}' viewBox='0 0 10 10' refX='8.5' refY='5' markerWidth='7' markerHeight='7' orient='auto-start-reverse'>"
            f"<path d='M0,0 L10,5 L0,10 z' fill='{color}'/></marker>")


def icon(key, x, y, size, color, sw=2.0):
    """Biểu tượng nét (khung 24x24) đặt tại góc trên-trái (x, y), phóng theo `size`."""
    parts = ""
    for tag, attrs in ICONS.get(key, []):
        parts += f"<{tag} " + " ".join(f"{k}='{v}'" for k, v in attrs.items()) + "/>"
    k = size / 24
    return (f"<g transform='translate({x} {y}) scale({round(k, 3)})' fill='none' stroke='{color}' stroke-width='{round(sw / k, 2)}' "
            f"stroke-linecap='round' stroke-linejoin='round'>{parts}</g>")


def block_y(y, h, sub, size, shift=8.0):
    n = sub.count("\n") + 1
    return y + h / 2 + shift - (n - 1) * size * 1.28 / 2 + size * 0.35


def draw_a(flow: dict) -> str:
    ink, blue, violet = "#1b1b1b", "#2f7de1", "#8a5cf6"
    tops = {n["y"] for n in flow["nodes"].values()}
    b = ("<defs>" + marker("arr", ink) + marker("arrb", blue) + marker("arrg", violet)
         + "<filter id='wob' x='-5%' y='-5%' width='110%' height='110%'><feTurbulence type='fractalNoise' baseFrequency='0.02' numOctaves='2' seed='7'/>"
         "<feDisplacementMap in='SourceGraphic' scale='4.5'/></filter>"
         "<filter id='grain'><feTurbulence type='fractalNoise' baseFrequency='1.1' numOctaves='2' seed='3'/>"
         "<feColorMatrix values='0 0 0 0 0.35  0 0 0 0 0.33  0 0 0 0 0.3  0 0 0 0.13 0'/></filter></defs>")
    b += f"<rect width='{W}' height='{H}' fill='#fbfaf6'/><rect width='{W}' height='{H}' filter='url(#grain)'/>"
    b += "<g filter='url(#wob)'>" + rect(14, 14, W - 28, H - 28, 26, "none", ink, 4) + "</g>"
    badge, rest = flow["title"]
    bw = len(badge) * 30 + 44
    b += "<g filter='url(#wob)'>" + rect(46, 40, bw, 74, 16, "#12b76a", "#0b7a47", 4) + "</g>"
    b += text(46 + bw / 2, 93, badge, 52, 700, "#fff", font="'Mali', cursive")
    b += text(46 + bw + 24, 94, rest, 48, 700, ink, "start", "'Mali', cursive") + text(1555, 88, "LuxBerry Beauty", 26, 400, "#555", "end")
    shapes, labels, lines = "", "", ""
    for key, n in flow["nodes"].items():
        x, y, w, h, name, sub = n["x"], n["y"], n["w"], n["h"], n["name"], n["sub"]
        shapes += rect(x, y, w, h, 18, "#ffffff", ink, 3.2)
        need = len(name) * 11.4 + 30
        pw, size = min(need, w - 12), (23 if need <= w - 12 else 20)
        labels += f"<g filter='url(#wob)'>{rect(x + 8, y - 20, pw, 36, 12, violet, '#5b34c9', 2.4)}</g>" + text(x + 8 + pw / 2, y + 5, name, size, 400, "#fff")
        labels += f"<circle cx='{x + 36}' cy='{y + h / 2 + 8}' r='23' fill='#f1ecff'/>" + icon(n.get("icon", key), x + 21, y + h / 2 - 7, 30, "#5b34c9", 2.2)
        labels += text(x + 66 + (w - 74) / 2, block_y(y, h, sub, 18), sub, 18, 400, "#2a2a2a")
    style = {"main": (ink, "arr", ""), "tool": (ink, "arr", ""), "back": (blue, "arrb", ""), "bg": (violet, "arrg", "9 8")}
    for e in flow["edges"]:
        color, mk, dash = style[e["kind"]]
        pts = [tuple(p) for p in e["pts"]]
        if pts[-1][1] in tops and pts[-2][1] < pts[-1][1]:            # đi xuống vào đỉnh ô: dừng ở mép trên của nhãn tím
            pts[-1] = (pts[-1][0], pts[-1][1] - 22)
        lines += path(pts, color, 3.2, mk, dash)
        if e["label"]:
            labels += text(e["at"][0], e["at"][1], e["label"], 21, 400, color)
    b += f"<g filter='url(#wob)'>{lines}{shapes}</g>{labels}"
    x = 560
    for kind, label in flow["legend"]:
        color, mk, dash = style[kind]
        b += path([(x, 856), (x + 50, 856)], color, 3.2, mk, dash) + text(x + 62, 862, label, 20, 400, color, "start")
        x += 90 + len(label) * 9.6
    return b


PALETTE = [("#fff3d6", "#e0a100"), ("#e7f0ff", "#2f6fed"), ("#ffe8e6", "#e5484d"), ("#ece7ff", "#6e56cf"), ("#e6f6ec", "#2b9a66"),
           ("#e9f7fb", "#0e7c9b"), ("#f3f0ea", "#6f6a60")]


def page(name: str, body: str, bg: str, font: str) -> None:
    html = (f"<!doctype html><html lang='vi'><head><meta charset='utf-8'>{FONTS}<style>html,body{{margin:0;background:{bg}}}"
            f".page{{width:{W}px;height:{H}px}}svg{{display:block;font-family:{font}}}</style></head><body><div class='page'>"
            f"<svg xmlns='http://www.w3.org/2000/svg' width='{W}' height='{H}' viewBox='0 0 {W} {H}'>{body}</svg></div></body></html>")
    (HERE / f"{name}.html").write_text(html, encoding="utf-8")


if __name__ == "__main__":
    # hai hình đánh số (kiểu B) là bản đầy đủ, do make_full.py vẽ; tệp này chỉ còn vẽ hai hình vẽ tay và xuất flow-spec.json
    hand = "'Patrick Hand', 'Mali', cursive"
    page("luong-chatbot", draw_a(CHAT), "#fbfaf6", hand)
    page("luong-phan-tich-da", draw_a(SKIN), "#fbfaf6", hand)
    (HERE / "flow-spec.json").write_text(json.dumps({"size": [W, H], "flows": FLOWS, "icons": ICONS}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", sorted(p.name for p in HERE.glob("luong-*.html")), "+ flow-spec.json")
