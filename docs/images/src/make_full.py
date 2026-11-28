"""Hai hình ĐẦY ĐỦ, kiểu khối màu đánh số (kiểu B): mỗi hình gom mọi thứ của một luồng vào một chỗ.

  luong-chatbot-danh-so        một tin nhắn đi qua chatbot: lớp chặn, ba trợ lý AI, 19 công cụ theo nhóm, đồ thị tri thức,
                               hai MCP (đơn hàng, đặt lịch), kiểm tra câu trả lời, trả lời từng chữ, trí nhớ, khi Google lỗi
  luong-phan-tich-da-danh-so   Phân tích da: lấy hình, kiểm tra, ba phép đo (cách huấn luyện, mô hình, cách đo, mức độ),
                               ba câu hỏi, xếp loại, routine, lời giải thích, kết quả

Số liệu lấy từ mã nguồn và `ml/skin/README.md` (23/11/2026). Hai hình vẽ tay đơn giản hơn (kiểu A) nằm ở `make_flows.py`.
Chạy:  python docs/images/src/make_full.py     (rồi `uv run docs/build.py images` chụp ra PNG)
"""
from __future__ import annotations

from make_flows import FONTS, HERE, PALETTE, icon, marker, path, rect, text

W = 1600
YELLOW, BLUE_T, RED, VIOLET, GREEN, TEAL, GREY = range(7)


def n(x, y, w, h, name, sub, icon_key, tone, badge=""):
    """`badge`: nhãn nhỏ nằm trên mép trên của khối (ví dụ số công cụ trong nhóm)."""
    return {"x": x, "y": y, "w": w, "h": h, "name": name, "sub": sub, "icon": icon_key, "tone": tone, "badge": badge}


def e(step, pts, kind="main", label="", at=None, num=None, over=False):
    """`num`: toạ độ vòng số bước (None = giữa đoạn đầu, chỉ vẽ một lần cho mỗi bước; False = không vẽ số ở mũi tên này).
    `over`: đường này đi vắt qua một đường khác (vẽ viền trắng để thấy rõ hai đường không nối nhau)."""
    return {"step": step, "pts": pts, "kind": kind, "label": label, "at": at, "num": num, "over": over}


def draw_full(flow: dict) -> str:
    ink, blue, grey = "#1f2328", "#0969da", "#8b949e"
    height = flow["height"]
    b = "<defs>" + marker("arr", ink) + marker("arrb", blue) + marker("arrg", grey) + "</defs>" + f"<rect width='{W}' height='{height}' fill='#ffffff'/>"
    b += text(44, 78, flow["title"], 40, 800, ink, "start") + rect(44, 96, 300, 10, 5, "#ffd33d", "none", 0)
    b += text(1556, 74, flow["facts"], 19, 500, "#57606a", "end")
    for gx, gy, gw, gh in flow["groups"]:
        b += rect(gx, gy, gw, gh, 20, "#fbfcfd", "#c9d1d9", 2, "stroke-dasharray='8 7'")
    # "link": đoạn nhập vào một đường xanh khác (không có đầu mũi tên); "mlink": tương tự, màu đen
    style = {"main": (ink, "arr", ""), "back": (blue, "arrb", ""), "bg": (grey, "arrg", "7 6"), "link": (blue, None, ""), "mlink": (ink, None, "")}
    edges = sorted(flow["edges"], key=lambda edge: edge["over"])
    for edge in edges:
        color, mk, dash = style[edge["kind"]]
        d = "M" + " L".join(f"{x},{y}" for x, y in edge["pts"])
        if edge["over"]:
            b += f"<path d='{d}' fill='none' stroke='#fff' stroke-width='10'/>"
        if mk:
            b += path(edge["pts"], color, 2.4, mk, dash)
        else:
            b += f"<path d='{d}' fill='none' stroke='{color}' stroke-width='2.4' stroke-linejoin='round' stroke-linecap='round'/>"
    for (lx, ly, lw), label in flow["group_labels"]:
        b += rect(lx, ly, lw, 30, 15, ink, "none", 0) + text(lx + lw / 2, ly + 21, label, 15, 600, "#fff")
    for node in flow["nodes"].values():
        x, y, w, h, name, sub = node["x"], node["y"], node["w"], node["h"], node["name"], node["sub"]
        fill, stroke = PALETTE[node["tone"]]
        b += rect(x, y, w, h, 14, fill, stroke, 2.2) + icon(node["icon"], x + 16, y + 15, 28, stroke, 2.2)
        b += text(x + 54, y + 36, name, round(min(19, (w - 66) / (len(name) * 0.56)), 1), 700, ink, "start")
        lines = sub.count("\n") + 1
        b += text(x + 16, y + (h - 46) / 2 + 52 - (lines - 1) * 9.5, sub, 14.5, 500, "#424a53", "start")
        if node["badge"]:
            bw = len(node["badge"]) * 7.2 + 20
            b += rect(x + w - bw - 12, y - 12, bw, 24, 12, stroke, "none", 0) + text(x + w - 12 - bw / 2, y + 4.5, node["badge"], 13, 600, "#fff")
    seen = set()
    for edge in edges:
        color = style[edge["kind"]][0]
        if edge["label"]:
            lw = len(edge["label"]) * 8.2 + 16
            b += f"<rect x='{edge['at'][0] - lw / 2}' y='{edge['at'][1] - 17}' width='{lw}' height='24' rx='6' fill='#fff' fill-opacity='.94'/>"
            b += text(edge["at"][0], edge["at"][1], edge["label"], 15, 600, color)
        if edge["step"] and edge["num"] is not False and (edge["num"] or edge["step"] not in seen):
            seen.add(edge["step"])
            (x1, y1), (x2, y2) = edge["pts"][0], edge["pts"][1]
            cx, cy = edge["num"] or ((x1 + x2) / 2, (y1 + y2) / 2)
            b += f"<circle cx='{cx}' cy='{cy}' r='14' fill='{blue if edge['kind'] == 'back' else ink}'/>" + text(cx, cy + 5.5, str(edge["step"]), 15, 700, "#fff")
    sx, sy, sw_, sh = flow["steps_at"]
    b += rect(sx, sy, sw_, sh, 14, "#f6f8fa", "#d0d7de", 1.5)
    half = flow.get("step_cols", 1) > 1 and (len(flow["steps"]) + 1) // 2
    for i, line in enumerate(flow["steps"]):
        if half:                                  # hai cột: nửa sau dời sang phải
            col, row = divmod(i, half)
            b += f"<circle cx='{sx + 28 + col * sw_ / 2}' cy='{sy + 27 + row * 26}' r='10' fill='{ink}'/>"
            b += text(sx + 28 + col * sw_ / 2, sy + 31.5 + row * 26, str(i + 1), 12, 700, "#fff")
            b += text(sx + 48 + col * sw_ / 2, sy + 32 + row * 26, line, 14.5, 500, ink, "start")
            continue
        b += f"<circle cx='{sx + 28}' cy='{sy + 27 + i * 26}' r='10' fill='{ink}'/>" + text(sx + 28, sy + 31.5 + i * 26, str(i + 1), 12, 700, "#fff")
        b += text(sx + 48, sy + 32 + i * 26, line, 14.5, 500, ink, "start")
    lx, ly = flow["legend_at"]
    for kind, label in flow["legend"]:
        color, mk, dash = style[kind]
        b += path([(lx, ly), (lx + 44, ly)], color, 2.4, mk, dash) + text(lx + 54, ly + 5, label, 14.5, 500, color, "start")
        lx += 80 + len(label) * 7.8
    return b


def page(name: str, body: str, height: int) -> None:
    html = (f"<!doctype html><html lang='vi'><head><meta charset='utf-8'>{FONTS}<style>html,body{{margin:0;background:#fff}}"
            f".page{{width:{W}px;height:{height}px}}svg{{display:block;font-family:'Be Vietnam Pro','Segoe UI',sans-serif}}</style></head>"
            f"<body><div class='page'><svg xmlns='http://www.w3.org/2000/svg' width='{W}' height='{height}' viewBox='0 0 {W} {height}'>{body}</svg>"
            "</div></body></html>")
    (HERE / f"{name}.html").write_text(html, encoding="utf-8")


# Luồng chatbot đầy đủ
GX = [440, 665, 890, 1115]                          # bốn nhóm công cụ đọc đồ thị
IN = 60                                             # mũi tên "gọi công cụ" đi vào cách mép trái khối chừng này (chừa chỗ cho nhãn số công cụ)
chat_nodes = {
    "khach": n(40, 170, 170, 110, "Khách", "gõ câu hỏi\ntrên trang web", "khach", YELLOW),
    "web": n(250, 170, 180, 110, "Trang chat", "Next.js · gắn phiên\nđăng nhập (cookie)", "web", BLUE_T),
    "api": n(470, 170, 200, 110, "Máy chủ API", "FastAPI · xác thực\nkhoá hội thoại (Redis)", "api", BLUE_T),
    "chan": n(710, 160, 225, 130, "Lớp chặn", "bằng luật, không gọi AI\ntầng 1: bảo mật\ntầng 2: câu quen thuộc", "chan", RED),
    "advisor": n(975, 155, 240, 140, "Advisor", "Gemini 3.5 Flash-Lite\nchọn công cụ, viết câu trả\nlời · tối đa 8 lần gọi", "advisor", VIOLET, "trợ lý AI 1"),
    "luat": n(1330, 155, 245, 140, "Kiểm bằng luật", "giá và tên sản phẩm\nphải khớp dữ liệu\nkhông gọi AI", "luat", RED),
    "evaluator": n(1345, 400, 230, 130, "Evaluator", "Gemini 3.1 Flash-Lite\nchấm kết quả tìm và\ncâu trả lời · lỗi thì bỏ qua", "evaluator", VIOLET, "trợ lý AI 2"),
    "keys": n(70, 400, 325, 116, "Khi Google báo lỗi", "hết hạn mức: đổi sang khoá khác\nquá tải: Advisor sang mô hình dự\nphòng, Evaluator tạm bỏ qua", "s_kt", GREY),
    "memory": n(70, 584, 325, 116, "Memory-writer", "Gemini 3.5 Flash-Lite · chạy nền\nghi điều đáng nhớ về khách:\ndị ứng, tình trạng da, sở thích", "memory", VIOLET, "trợ lý AI 3"),
    "g_sp": n(GX[0], 420, 205, 116, "Tìm sản phẩm", "theo nhu cầu · lọc\nchi tiết · tương tự\nnhận ra tên sản phẩm", "t_sp", GREEN, "5 công cụ"),
    "g_cn": n(GX[1], 420, 205, 116, "Cá nhân hoá", "hồ sơ · lịch sử mua\ngợi ý riêng · mua kèm\ndựng routine", "khach", GREEN, "5 công cụ"),
    "g_tn": n(GX[2], 420, 205, 116, "Trí nhớ", "nhớ lại dị ứng, sở\nthích khách từng kể", "memory", GREEN, "1 công cụ"),
    "g_da": n(GX[3], 420, 205, 116, "Hồ sơ da", "kết quả Phân tích da\nvà routine đã lưu", "s_kq", GREEN, "1 công cụ"),
    "neo4j": n(440, 584, 880, 116, "Neo4j · đồ thị tri thức",
               "tìm lai: theo nghĩa (mô hình nhúng tiếng Việt) và theo từ khoá, rồi mở rộng theo đồ thị\n"
               "sản phẩm nối với thành phần, công dụng, loại da, thương hiệu, lượt mua · trí nhớ dài hạn · hồ sơ da", "neo4j", TEAL),
    "g_don": n(440, 772, 255, 104, "Đơn hàng", "danh sách đơn, chi tiết đơn\nmã khách lấy từ phiên", "t_don", GREEN, "2 công cụ"),
    "m_tb": n(745, 772, 255, 104, "MCP Toolbox", "chỉ chạy câu SQL viết sẵn\ngọi theo tên", "api", TEAL),
    "m_pg": n(1050, 772, 270, 104, "PostgreSQL", "tài khoản chỉ đọc\nđơn hàng, sản phẩm", "pg", TEAL),
    "g_lich": n(440, 902, 255, 116, "Đặt lịch", "tìm giờ trống, đặt, xem,\nđổi, huỷ · soạn sẵn\nlịch hẹn", "t_lich", GREEN, "5 công cụ"),
    "b_hitl": n(745, 902, 255, 116, "Chờ khách Xác nhận", "chỉ khi đặt, đổi, huỷ lịch\nthẻ xác nhận hiện ra\nchưa ghi gì cả", "chan", RED),
    "b_mcp": n(1050, 902, 270, 116, "MCP đặt lịch", "ghi lịch, chống trùng giờ\ngửi thư qua Gmail\nghi lịch Google của cửa hàng", "mcp", TEAL),
    "sse": n(520, 1084, 520, 92, "Trả về trình duyệt (SSE)", "từng chữ của câu trả lời · các bước công cụ · thẻ sản phẩm\nthẻ xác nhận · nút Thêm vào lịch (Apple hoặc Google)", "web", BLUE_T),
}
chat_edges = [
    e(1, [(210, 225), (250, 225)]), e(2, [(430, 225), (470, 225)]), e(3, [(670, 225), (710, 225)]), e(4, [(935, 225), (975, 225)]),
    e(5, [(1095, 295), (1095, 350), (GX[0] + IN, 350), (GX[0] + IN, 420)], "main", "gọi công cụ", (980, 340), (1095, 322)),
    *[e(5, [(1095, 350), (x + IN, 350), (x + IN, 420)], num=False) for x in GX[1:]],
    e(5, [(GX[0] + IN, 350), (415, 350), (415, 824), (440, 824)], num=False), e(5, [(415, 824), (415, 960), (440, 960)], num=False),
    *[e(6, [(x + 102, 536), (x + 102, 584)], num=(GX[0] + 102, 560) if x == GX[0] else False) for x in GX],
    e(6, [(695, 824), (745, 824)], num=(720, 824)), e(6, [(1000, 824), (1050, 824)], num=False),
    e(6, [(695, 960), (745, 960)], num=(720, 960)), e(6, [(1000, 960), (1050, 960)], num=False),
    e(7, [(1215, 200), (1330, 200)], "main", "bản nháp", (1272, 188), (1272, 225)),
    e(0, [(1330, 250), (1215, 250)], "back", "viết lại", (1272, 274)),
    e(8, [(1430, 295), (1430, 400)]),
    e(0, [(1390, 400), (1390, 325), (1195, 325), (1195, 295)], "back", "viết lại", (1292, 316)),
    e(9, [(1460, 530), (1460, 1130), (1040, 1130)], "back", num=(1460, 800)),
    e(9, [(520, 1130), (22, 1130), (22, 225), (40, 225)], "back", "câu trả lời hiện từng chữ", (270, 1118), False),
    e(0, [(822, 290), (822, 330), (170, 330), (170, 280)], "back", "câu quen thuộc hoặc bị chặn: trả lời soạn sẵn", (495, 320)),
    e(10, [(22, 642), (70, 642)], "bg"), e(10, [(395, 642), (440, 642)], "bg", num=False, over=True),
]
CHAT_FULL = {
    "height": 1215, "title": "Một tin nhắn đi qua chatbot LuxBerry như thế nào", "facts": "10 bước · 3 trợ lý AI · 19 công cụ · 2 MCP",
    "groups": [(425, 384, 910, 334), (425, 746, 910, 290)],
    "group_labels": [((1040, 702, 280), "12 công cụ đọc đồ thị tri thức"), ((1090, 1020, 230), "7 công cụ đi qua MCP")],
    "nodes": chat_nodes, "edges": chat_edges,
    "steps": ["Khách gửi câu hỏi", "Trang chat gắn phiên đăng nhập", "Máy chủ xác thực, khoá hội thoại", "Luật chặn câu xấu, trả lời câu quen",
              "Advisor chọn và gọi công cụ", "Công cụ đọc dữ liệu thật", "Luật kiểm giá và tên sản phẩm", "Evaluator chấm, sai thì viết lại",
              "Trả lời hiện từng chữ", "Ghi nhớ điều về khách (chạy nền)"],
    "steps_at": (70, 772, 325, 284),
    "legend": [("main", "câu hỏi đi vào, gọi công cụ"), ("back", "câu trả lời đi ra"), ("bg", "chạy nền")], "legend_at": (940, 120),
}

# Luồng Phân tích da đầy đủ
T_, M_, H_, L_ = (60, 400), (500, 260), (800, 360), (1200, 350)            # (x, rộng) của bốn cột trong khối ba phép đo
ROWS = [506, 632, 758]


def measure_row(y, key, train_name, train, model_name, model, how, level_name, level, ic, tone):
    return {f"{key}_t": n(T_[0], y, T_[1], 110, train_name, train, "advisor", GREY),
            f"{key}_m": n(M_[0], y, M_[1], 110, model_name, model, ic, tone),
            f"{key}_h": n(H_[0], y, H_[1], 110, "Cách đo", how, "s_moc", BLUE_T),
            f"{key}_l": n(L_[0], y, L_[1], 110, level_name, level, "s_luat", RED)}


skin_nodes = {
    "s_dt": n(40, 150, 250, 110, "Điện thoại", "quét ba góc, máy tự\nchụp ảnh rõ nét", "s_dt", YELLOW),
    "s_mt": n(40, 300, 250, 110, "Máy tính", "quét bằng webcam; ảnh\ncó sẵn: gửi trong chat", "s_mt", YELLOW),
    "s_moc": n(340, 225, 240, 110, "Trình duyệt", "MediaPipe tìm 478\nđiểm mốc khuôn mặt", "s_moc", BLUE_T),
    "s_kt": n(630, 225, 230, 110, "Kiểm ảnh", "không thấy da: dừng\nmờ, tối: có ghi chú", "s_kt", BLUE_T),
    "s_vung": n(910, 225, 220, 110, "Chia năm vùng da", "trán · mũi · cằm\nhai má", "s_vung", BLUE_T),
    **measure_row(ROWS[0], "mun", "Huấn luyện mô hình mụn",
                  "AcneSCU · 275 ảnh máy soi da, 7 loại\nUltralytics, RTX 3050 4 GB, ô 1280 px\ntest 27 ảnh: đúng mức 74 %, F1 0,29–0,57",
                  "Mụn", "mô hình YOLO11n, 7 loại\ntự huấn luyện",
                  "cắt vùng mặt, tìm từng nốt\ngán nốt vào vùng da, bỏ môi, mắt\nmỗi loại: lấy ảnh đếm nhiều nhất",
                  "Mức mụn (ước tính)", "theo QĐ 75/QĐ-BYT: không rõ\nnhẹ · vừa · nặng", "s_mun", VIOLET),
    **measure_row(ROWS[1], "nhan", "Huấn luyện mô hình nếp nhăn",
                  "FFHQ-Wrinkle · 800 mặt nạ vẽ tay\nPyTorch, mảnh cắt 640 px, hơn 2 giờ\ntest: F1 0,655 · đúng mức 89 / 77 / 68 %",
                  "Nếp nhăn", "mô hình U-Net (ResNet34)\ntự huấn luyện",
                  "căn mặt về khung FFHQ 1024 px\nkhoanh từng nếp nhăn\nmật độ ở trán, quanh mắt, miệng",
                  "Mức nếp nhăn", "ít · vừa · nhiều, so với\n800 khuôn mặt mẫu", "s_nhan", VIOLET),
    **measure_row(ROWS[2], "do", "Không cần huấn luyện",
                  "ngưỡng lấy từ 434 khuôn mặt mẫu\nphụ thuộc ánh sáng và trang điểm",
                  "Đỏ và bóng dầu", "đo bằng màu sắc\nkhông dùng AI",
                  "đỏ: kênh a* (CIELAB) so với da nền\ncủa chính khuôn mặt, ở má và mũi\nbóng dầu: tỉ lệ điểm ảnh loá mỗi vùng",
                  "Mức đỏ, vùng dầu", "đỏ vừa / nhiều: hơn 90 % / 95 % mặt mẫu\ndầu: vùng chữ T bóng gấp đôi hai má", "s_do", GREEN),
    "s_hoi": n(1250, 950, 310, 116, "Ba câu hỏi", "dầu · khô · nhạy cảm\n(ảnh không nói được)", "s_hoi", GREEN),
    "s_luat": n(955, 950, 250, 116, "Luật xếp loại", "loại da và mức độ\ntừng vấn đề", "s_luat", RED),
    "s_gemini": n(650, 950, 260, 116, "Gemini giải thích", "chỉ nhận con số\nkhông nhìn ảnh", "s_gemini", VIOLET),
    "s_kq": n(345, 950, 260, 116, "Kết quả", "lưu số liệu · ảnh chỉ\nlưu khi khách đồng ý\nchatbot đọc lại", "s_kq", TEAL),
    "s_routine": n(40, 950, 260, 116, "Routine", "khi khách bấm · từ đồ thị\nNeo4j · tránh thành phần\ndị ứng", "s_routine", GREEN),
}
skin_edges = [
    e(1, [(290, 205), (315, 205), (315, 265), (340, 265)], num=(315, 280)), e(1, [(290, 355), (315, 355), (315, 295), (340, 295)], num=False),
    e(2, [(580, 280), (630, 280)]), e(3, [(860, 280), (910, 280)]),
    e(4, [(1020, 335), (1020, 462)], "main", "ảnh đã chia vùng, tới cả ba phép đo", (850, 404), (1020, 398)),
    *[edge for y in ROWS for edge in (e(0, [(460, y + 55), (500, y + 55)], "bg"),
                                      e(5, [(760, y + 55), (800, y + 55)], num=(780, y + 55)),
                                      e(5, [(1160, y + 55), (1200, y + 55)], "back", num=False))],
    e(6, [(1405, 884), (1405, 950)], "main", "số đo theo vùng", (1318, 924)),
    e(7, [(1250, 1008), (1205, 1008)], "back"), e(8, [(955, 1008), (910, 1008)], "back"), e(9, [(650, 1008), (605, 1008)], "back"),
    e(10, [(345, 1008), (300, 1008)], "back"),
]
SKIN_FULL = {
    "height": 1150, "title": "Phân tích da: từ khuôn mặt tới routine", "facts": "10 bước · 2 mô hình tự huấn luyện · Gemini không nhìn ảnh",
    "groups": [(40, 462, 1530, 422)],
    "group_labels": [((60, 447, 580), "Ba phép đo trên ảnh: cách huấn luyện → mô hình → cách đo → mức độ")],
    "nodes": skin_nodes, "edges": skin_edges,
    "steps": ["Lấy hình: quét ba góc / ảnh trong chat", "Tìm điểm mốc khuôn mặt (tại máy khách)", "Kiểm ảnh: an toàn, có thấy da", "Chia năm vùng da, chạy ba phép đo",
              "Từng phép đo cho ra mức độ", "Hỏi ba câu ảnh không trả lời được", "Luật xếp loại da và mức độ", "Gemini viết lời giải thích",
              "Lưu lại; chatbot đọc đúng kết quả này", "Khách bấm: dựng routine"],
    "steps_at": (1180, 150, 380, 284),
    "legend": [("main", "ảnh và số đo đi vào"), ("back", "kết quả hình thành"), ("bg", "huấn luyện một lần, dùng nhiều lần")], "legend_at": (44, 1112),
}

if __name__ == "__main__":
    page("luong-chatbot-danh-so", draw_full(CHAT_FULL), CHAT_FULL["height"])
    page("luong-phan-tich-da-danh-so", draw_full(SKIN_FULL), SKIN_FULL["height"])
    print("wrote the two complete figures")
