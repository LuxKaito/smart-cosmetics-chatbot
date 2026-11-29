"""Năm hình chi tiết, cùng kiểu khối màu đánh số với hai hình đầy đủ (`make_full.py`, dùng lại `draw_full`):
  chi-tiet-cong-cu      20 công cụ: lọc nhóm, Advisor chọn, gắn mã khách, nơi lấy dữ liệu
  chi-tiet-mcp          MCP: đơn hàng qua MCP Toolbox, đặt lịch qua MCP đặt lịch, bốn MCP của người lập trình
  chi-tiet-ai           ba trợ lý AI trong một câu trả lời: tìm lai, chấm, kiểm, viết lại, ghi nhớ, khi Google lỗi
  chi-tiet-phep-do-da   bên trong các phép đo của Phân tích da (mụn, nếp nhăn, độ đỏ, bóng dầu)
  chi-tiet-huan-luyen   huấn luyện hai mô hình: dữ liệu -> chia tập -> huấn luyện -> đo, hiệu chỉnh -> đưa vào dùng

Số liệu lấy từ mã nguồn, `ml/skin/README.md` và `ml/skin/runs/*.json` (19/11/2026).
Chạy:  python docs/images/src/make_details.py     (rồi `uv run docs/build.py images` chụp ra PNG)
"""
from __future__ import annotations

from make_full import BLUE_T, GREEN, GREY, RED, TEAL, VIOLET, YELLOW, draw_full, e, n, page


def R(nd, dy=0):
    return (nd["x"] + nd["w"], nd["y"] + nd["h"] / 2 + dy)


def L(nd, dy=0):
    return (nd["x"], nd["y"] + nd["h"] / 2 + dy)


def mid_y(nd):
    return nd["y"] + nd["h"] / 2


# 1. Hai mươi công cụ
GY = [340, 486, 632, 778]                                  # bốn nhóm luôn có, mỗi khối cao 134
t = {
    "q": n(40, 170, 330, 96, "Câu hỏi của khách", "đã qua lớp chặn bằng luật", "khach", YELLOW),
    "scope": n(40, 306, 330, 130, "Lọc nhóm công cụ", "bằng luật, không gọi AI\n13 công cụ luôn có · đơn hàng,\nđặt lịch: khi 10 tin gần nhắc tới", "chan", RED),
    "adv": n(40, 476, 330, 140, "Advisor", "Gemini 3.5 Flash-Lite\nchỉ thấy công cụ được lộ\nchọn công cụ, điền tham số", "advisor", VIOLET, "trợ lý AI 1"),
    "jwt": n(420, 170, 540, 104, "Phiên đăng nhập (JWT)", "mã khách lấy từ vé đăng nhập\nAI không thấy, không sửa được", "web", BLUE_T),
    "safe": n(1030, 170, 530, 104, "Vì sao an toàn", "AI chỉ chọn công cụ, không tự viết Cypher hay SQL\nkhông công cụ nào nhận mã khách từ AI", "luat", RED),
    "g_sp": n(420, GY[0], 540, 134, "Tìm sản phẩm", "tìm theo nhu cầu, lọc, xem chi tiết, tương tự\nsearch_products_semantic · filter_products\n"
              "get_product_details · find_similar_products\nresolve_product_entities", "t_sp", GREEN, "5 công cụ"),
    "g_cn": n(420, GY[1], 540, 134, "Cá nhân hoá", "hồ sơ, đã mua, gợi ý riêng, mua kèm, routine\nget_my_profile · get_my_purchases\n"
              "recommend_for_me · build_my_routine\nsuggest_complementary_products", "khach", GREEN, "5 công cụ"),
    "g_tn": n(420, GY[2], 540, 134, "Trí nhớ", "nhớ lại dị ứng, sở thích khách từng kể\nrecall_user_facts", "memory", GREEN, "1 công cụ"),
    "g_da": n(420, GY[3], 540, 134, "Hồ sơ da · cửa hàng", "kết quả Phân tích da gần nhất · get_my_skin_profile\nphí ship, voucher, đổi trả, thanh toán\nget_shop_policies", "s_kq", GREEN, "2 công cụ"),
    "g_don": n(420, 984, 540, 104, "Đơn hàng", "danh sách đơn, chi tiết một đơn\nget_my_orders · get_my_order_detail", "t_don", GREEN, "2 công cụ"),
    "g_lich": n(420, 1104, 540, 140, "Đặt lịch", "tìm giờ, đặt, xem, đổi, huỷ lịch\nfind_consultation_slots · book_consultation\n"
                "list_my_consultations · cancel_my_consultation\nreschedule_my_consultation", "t_lich", GREEN, "5 công cụ"),
    "d_sp": n(1030, GY[0], 530, 134, "Neo4j · sản phẩm", "tìm lai: theo nghĩa (vector) và theo từ khoá\nrồi đi theo cạnh tới thành phần, công dụng,\n"
              "loại da · chỉ lấy hàng còn bán", "neo4j", TEAL),
    "d_cn": n(1030, GY[1], 530, 134, "Neo4j · khách và đơn", "khách → đã mua → sản phẩm\nsản phẩm hay được mua cùng nhau\nhồ sơ mua sắm của khách", "neo4j", TEAL),
    "d_tn": n(1030, GY[2], 530, 134, "Neo4j · trí nhớ", "ghi nhớ dài hạn: dị ứng, tình trạng da,\nsở thích, mục tiêu · bản cũ hết hiệu lực\nchứ không bị xoá",
              "neo4j", TEAL),
    "d_da": n(1030, GY[3], 530, 134, "Neo4j · hồ sơ da · BFF", "Neo4j: lần Phân tích da gần nhất, routine\nBFF cửa hàng: GET /shop, /vouchers,\nbài chính sách đổi trả (loại POLICY)", "neo4j", TEAL),
    "d_tb": n(1030, 984, 530, 104, "MCP Toolbox → PostgreSQL", "câu SQL viết sẵn, gọi theo tên\ntài khoản chatbot_ro chỉ đọc", "pg", TEAL),
    "d_bk": n(1030, 1104, 530, 140, "MCP đặt lịch", "tìm giờ, xem lịch: chạy ngay\nđặt, đổi, huỷ: chờ khách bấm Xác nhận\n"
              "gọi BFF /internal/booking bằng token khách\ncửa hàng ghi lịch, gửi thư", "mcp", TEAL),
}
ROWS_Y = [mid_y(t[k]) for k in ("g_sp", "g_cn", "g_tn", "g_da", "g_don", "g_lich")]
tool_edges = [
    e(1, [(205, 266), (205, 306)]), e(2, [(205, 436), (205, 476)]),
    e(3, [(370, 546), (390, 546), (390, ROWS_Y[0]), (420, ROWS_Y[0])], num=(390, 546)),
    e(3, [(390, 546), (390, ROWS_Y[-1])], "mlink", num=False),
    *[e(3, [(390, y), (420, y)], num=False) for y in ROWS_Y[1:]],
    e(4, [(690, 274), (690, 320)], "bg", "gắn vào mọi công cụ", (810, 304), (690, 297)),
    *[e(5, [(960, y), (1030, y)], num=(995, y) if i == 0 else False) for i, y in enumerate(ROWS_Y)],
    *[e(6, [(1560, y), (1580, y)], "link", num=False) for y in ROWS_Y[1:]],
    e(6, [(1560, ROWS_Y[0]), (1580, ROWS_Y[0]), (1580, 1300), (24, 1300), (24, 546), (40, 546)], "back",
      "dữ liệu thật trả về cho Advisor để viết câu trả lời", (1100, 1306), (1580, 940)),
]
TOOLS = {
    "height": 1340, "title": "20 công cụ: trợ lý lấy dữ liệu ở đâu", "facts": "6 bước · 13 + 7 công cụ · Neo4j, BFF và 2 MCP",
    "groups": [(405, 320, 570, 622), (405, 964, 570, 310)],
    "group_labels": [((760, 927, 200), "13 công cụ luôn có"), ((710, 1259, 250), "7 công cụ chỉ hiện khi cần")],
    "nodes": t, "edges": tool_edges,
    "steps": ["Câu hỏi đã qua lớp chặn", "Lọc nhóm công cụ theo câu hỏi", "Advisor chọn công cụ, điền tham số", "Tự gắn mã khách từ phiên",
              "Chạy truy vấn viết sẵn", "Dữ liệu thật trả về Advisor"],
    "steps_at": (40, 660, 330, 186),
    "legend": [("main", "Advisor gọi công cụ"), ("back", "dữ liệu trả về"), ("bg", "gắn tự động, AI không thấy")], "legend_at": (870, 120),
}

# 2. MCP
C = [(60, 250), (360, 260), (670, 300), (1020, 260), (1330, 230)]       # (x, rộng) năm cột


def col(i, y, h, name, sub, icon_key, tone, badge=""):
    return n(C[i][0], y, C[i][1], h, name, sub, icon_key, tone, badge)


m = {
    "o_q": col(0, 176, 120, "Khách hỏi", "“Đơn gần nhất của\nmình thế nào?”", "khach", YELLOW),
    "o_tool": col(1, 176, 120, "get_my_orders", "AI điền: limit=1\nmã khách: tự gắn từ phiên", "t_don", GREEN, "Advisor gọi"),
    "o_tb": col(2, 176, 120, "MCP Toolbox", "của Google · chạy như tiến\ntrình con của máy chủ API\nchỉ chạy SQL trong tools.yaml", "api", TEAL),
    "o_pg": col(3, 176, 120, "PostgreSQL", "tài khoản chatbot_ro\nchỉ đọc, chỉ đơn của\nđúng khách này", "pg", TEAL),
    "o_out": col(4, 176, 120, "Kết quả", "DH000305 · Hoàn thành\n165.000đ\ntrợ lý viết thành lời", "s_kq", TEAL),
    "b_q": col(0, 406, 120, "Khách hỏi", "“Đặt lịch soi da\nchiều mai”", "khach", YELLOW),
    "b_find": col(1, 406, 120, "find_consultation_slots", "tìm giờ trống\nchạy ngay, không cần\nkhách xác nhận", "t_lich", GREEN, "Advisor gọi"),
    "b_mcp": col(2, 406, 120, "MCP đặt lịch", "tự viết · tiến trình con\ncủa máy chủ API · hỏi giờ\ntrống ở BFF cửa hàng", "mcp", TEAL),
    "b_slots": col(3, 406, 120, "Giờ trống", "6 khung giờ chiều mai\ntrợ lý đưa ra cho khách", "s_kq", TEAL),
    "c_pick": col(0, 600, 150, "Khách chọn giờ", "“12:00 nhé”", "khach", YELLOW),
    "c_book": col(1, 600, 150, "book_consultation", "AI soạn lịch hẹn\nchưa ghi gì", "t_lich", GREEN, "Advisor gọi"),
    "c_hitl": col(2, 600, 150, "Chờ khách Xác nhận", "lượt chat dừng lại\nthẻ xác nhận hiện ra\n“Chưa” thì không ghi gì", "chan", RED),
    "c_mcp": col(3, 600, 150, "MCP đặt lịch", "gọi BFF /internal/booking\nbằng token của khách\nbooking chặn trùng giờ", "mcp", TEAL),
    "c_out": col(4, 600, 150, "Sau khi ghi", "dịch vụ mail của\ncửa hàng gửi thư\nxác nhận, nhắc\ntrước 1 ngày", "s_kq", TEAL),
    "d_neo": n(60, 870, 330, 90, "neo4j", "xem, truy vấn đồ thị tri thức", "neo4j", GREY),
    "d_redis": n(410, 870, 330, 90, "redis", "xem khoá hội thoại, bộ nhớ tạm", "api", GREY),
    "d_pg": n(60, 976, 330, 90, "postgres", "xem bảng dữ liệu PostgreSQL", "pg", GREY),
    "d_bk": n(410, 976, 330, 90, "booking", "gọi thử MCP đặt lịch khi viết mã", "mcp", GREY),
}


def row_edges(keys, step0, last_back=True):
    out = []
    for i, (a, b) in enumerate(zip(keys, keys[1:], strict=False)):
        kind = "back" if last_back and i == len(keys) - 2 else "main"
        out.append(e(step0 + i, [R(m[a]), L(m[b])], kind))
    return out


mcp_edges = [
    *row_edges(["o_q", "o_tool", "o_tb", "o_pg", "o_out"], 1),
    *row_edges(["b_q", "b_find", "b_mcp", "b_slots"], 5),
    e(8, [(1150, 526), (1150, 563), (185, 563), (185, 600)], "main", "khách chọn một giờ", (660, 569), (1150, 545)),
    *row_edges(["c_pick", "c_book", "c_hitl", "c_mcp", "c_out"], 9),
]
MCP = {
    "height": 1150, "title": "MCP: trợ lý đọc đơn và đặt lịch qua đâu", "facts": "12 bước · 2 MCP phục vụ khách · 4 MCP cho người lập trình",
    "groups": [(40, 150, 1536, 190), (40, 380, 1536, 410), (40, 846, 720, 250)],
    "group_labels": [((1256, 325, 300), "Đơn hàng · MCP Toolbox · chỉ đọc"), ((1160, 775, 400), "Đặt lịch · MCP đặt lịch · ghi phải chờ xác nhận"),
                     ((270, 1081, 474), "4 MCP cho trợ lý lập trình · không nằm trong luồng khách")],
    "nodes": m, "edges": mcp_edges,
    "steps": ["Khách hỏi, Advisor gọi công cụ đơn hàng", "Gắn mã khách, gửi sang MCP Toolbox", "Chạy câu SQL viết sẵn, chỉ đọc",
              "Trả đúng đơn của khách này", "Khách xin đặt lịch, Advisor tìm giờ", "MCP đặt lịch hỏi giờ trống ở BFF", "Trả các khung giờ trống",
              "Khách chọn giờ", "Advisor soạn lịch hẹn", "Dừng lại, hiện thẻ xác nhận", "Khách bấm Xác nhận, MCP gọi BFF",
              "Cửa hàng ghi lịch, gửi thư"],
    "step_cols": 2, "steps_at": (800, 846, 760, 250),
    "legend": [("main", "yêu cầu đi vào"), ("back", "kết quả trả về")], "legend_at": (1180, 120),
}

# 3. Ba trợ lý AI
a = {
    "q": n(40, 210, 300, 130, "Câu hỏi", "“Da mình hay bong tróc,\nnên dùng gì?”", "khach", YELLOW),
    "adv1": n(380, 210, 270, 130, "Advisor", "Gemini 3.5 Flash-Lite\nchọn công cụ tìm\nsản phẩm theo nhu cầu", "advisor", VIOLET, "trợ lý AI 1"),
    "hyb": n(690, 210, 270, 130, "Tìm lai", "mô hình nhúng tiếng Việt\n(chạy trên máy) + tìm\ntheo từ khoá trong Neo4j", "neo4j", TEAL),
    "graph": n(1000, 210, 270, 130, "Mở rộng theo đồ thị", "đi theo cạnh: thành phần,\ncông dụng, loại da,\nsố khách đã mua", "neo4j", TEAL),
    "grade": n(1310, 210, 250, 130, "Evaluator", "Gemini 3.1 Flash-Lite\nchấm kết quả tìm:\ncó hợp ý khách không?", "evaluator", VIOLET, "trợ lý AI 2"),
    "draft": n(1310, 440, 250, 130, "Advisor", "viết bản nháp chỉ từ\ndữ liệu công cụ trả về", "advisor", VIOLET, "trợ lý AI 1"),
    "rules": n(1000, 440, 270, 130, "Kiểm bằng luật", "giá, tên phải có trong\ndữ liệu · đúng ngân sách\nkhông gọi AI", "luat", RED),
    "crit": n(690, 440, 270, 130, "Evaluator", "chấm câu trả lời: đối chiếu\ntên, giá, thành phần\nlỗi hay chậm thì bỏ qua", "evaluator", VIOLET, "trợ lý AI 2"),
    "ans": n(380, 440, 270, 130, "Trả lời khách", "chỉ câu đã qua mọi lượt\nkiểm mới được gửi,\nhiện dần từng mẩu", "web", BLUE_T),
    "mem": n(380, 700, 270, 130, "Memory-writer", "Gemini 3.5 Flash-Lite\nchạy nền sau khi trả lời\nchỉ khách đã đăng nhập", "memory", VIOLET, "trợ lý AI 3"),
    "store": n(690, 700, 270, 130, "Neo4j · trí nhớ", "dị ứng, tình trạng da, sở\nthích, mục tiêu · lần sau\nAdvisor đọc lại", "neo4j", TEAL),
    "err": n(1000, 700, 560, 130, "Khi Google báo lỗi", "hết hạn mức: đổi sang khoá API khác\nquá tải: Advisor, Memory-writer sang Gemini 3.1 Flash-Lite\n"
             "Evaluator nghỉ 5 phút, các lượt đó trả lời không chấm", "s_kt", GREY),
}
ai_edges = [
    e(1, [R(a["q"]), L(a["adv1"])]), e(2, [R(a["adv1"]), L(a["hyb"])]), e(3, [R(a["hyb"]), L(a["graph"])]), e(4, [R(a["graph"]), L(a["grade"])]),
    e(0, [(1435, 210), (1435, 176), (825, 176), (825, 210)], "back", "lệch ý khách: viết lại cụm tìm, tìm lại một lần", (1130, 182)),
    e(5, [(1435, 340), (1435, 440)]),
    e(6, [L(a["draft"]), R(a["rules"])]), e(7, [L(a["rules"]), R(a["crit"])]), e(8, [L(a["crit"]), R(a["ans"])]),
    e(0, [(1135, 570), (1135, 600), (1400, 600), (1400, 570)], "back", "sai: viết lại, tối đa 2 lần", (1268, 606)),
    e(0, [(825, 570), (825, 640), (1480, 640), (1480, 570)], "back", "không căn cứ: viết lại một lần", (1150, 646)),
    e(9, [(515, 570), (515, 700)], "bg", num=(515, 635)), e(10, [R(a["mem"]), L(a["store"])], "bg"),
]
AI = {
    "height": 870, "title": "Ba trợ lý AI làm gì trong một câu trả lời", "facts": "10 bước · 3 trợ lý AI · 2 mô hình Gemini",
    "groups": [], "group_labels": [], "nodes": a, "edges": ai_edges,
    "steps": ["Advisor đọc câu hỏi", "Tìm lai theo nghĩa và từ khoá", "Mở rộng theo đồ thị", "Evaluator chấm kết quả tìm", "Advisor viết bản nháp",
              "Luật kiểm giá, tên, ngân sách", "Evaluator chấm câu trả lời", "Gửi câu trả lời cho khách", "Memory-writer rút điều đáng nhớ",
              "Ghi vào trí nhớ dài hạn"],
    "steps_at": (40, 440, 300, 390),
    "legend": [("main", "đi tới bước kế"), ("back", "quay lại sửa"), ("bg", "chạy nền")], "legend_at": (1040, 120),
}

# 4. Bên trong các phép đo
K = [(40, 230), (310, 280), (630, 300), (970, 280), (1290, 270)]
MY = [170, 320, 470, 620]


def cell(r, c_, name, sub, icon_key, tone, badge=""):
    return n(K[c_][0], MY[r], K[c_][1], 126, name, sub, icon_key, tone, badge)


ms = {
    "k1": cell(0, 0, "Mụn", "dùng cả ba ảnh:\nthẳng, trái, phải", "s_mun", YELLOW),
    "k2": cell(0, 1, "Cắt vùng mặt", "theo điểm mốc khuôn mặt\ngiữ độ phân giải gốc\nđể thấy nốt nhỏ", "s_moc", BLUE_T),
    "k3": cell(0, 2, "YOLO11n tìm nốt", "ảnh 1280 px\ngiữ nốt có độ tin cậy\ntừ 0,15 trở lên", "advisor", VIOLET, "tự huấn luyện"),
    "k4": cell(0, 3, "Gán vào 5 vùng", "bỏ nốt trên môi, mắt, tóc\nảnh nghiêng chỉ bổ sung\ncho má thấy rõ hơn", "s_vung", BLUE_T),
    "k5": cell(0, 4, "Mức mụn", "dưới 3 nốt: không rõ\n<13 ít · <48 vừa · <102 nhiều\ntừ 102: rất nhiều", "s_luat", RED),
    "w1": cell(1, 0, "Nếp nhăn", "dùng ảnh thẳng", "s_nhan", YELLOW),
    "w2": cell(1, 1, "Căn mặt kiểu FFHQ", "xoay, co về khung\n1024 x 1024 theo\nhai mắt và miệng", "s_moc", BLUE_T),
    "w3": cell(1, 2, "U-Net tô nếp nhăn", "xác suất từng điểm ảnh\ntừ 0,3 trở lên là\nnếp nhăn", "advisor", VIOLET, "tự huấn luyện"),
    "w4": cell(1, 3, "Mật độ 3 vùng", "trán · quanh mắt\nquanh miệng", "s_vung", BLUE_T),
    "w5": cell(1, 4, "Mức nếp nhăn", "ít · vừa · nhiều, so với\n800 khuôn mặt mẫu\nnhiều ở ≥ 2 vùng: cần chăm", "s_luat", RED),
    "r1": cell(2, 0, "Độ đỏ", "dùng ảnh thẳng", "s_do", YELLOW),
    "r2": cell(2, 1, "Đổi sang CIELAB", "lấy kênh a*\n(xanh lục ↔ đỏ)", "s_moc", BLUE_T),
    "r3": cell(2, 2, "So với da nền", "da nền: bách phân vị 25\ncủa a* trên da mặt\nđiểm đỏ: hơn nền từ 12", "luat", GREEN, "không dùng AI"),
    "r4": cell(2, 3, "Tỉ lệ điểm đỏ", "ở hai má và mũi", "s_vung", BLUE_T),
    "r5": cell(2, 4, "Mức đỏ", "má: vừa từ 0,22 · nhiều 0,34\nmũi: vừa từ 0,29 · nhiều 0,41\n= 90 % / 95 % của 434 mặt", "s_luat", RED),
    "o1": cell(3, 0, "Bóng dầu", "dùng ảnh thẳng", "s_kt", YELLOW),
    "o2": cell(3, 1, "Đổi sang HSV", "độ sáng và\nđộ đậm màu", "s_moc", BLUE_T),
    "o3": cell(3, 2, "Tìm điểm loá", "rất sáng (≥ 92 %) và gần\nnhư không màu (≤ 20 %)\n= lớp dầu phản chiếu", "luat", GREEN, "không dùng AI"),
    "o4": cell(3, 3, "Tỉ lệ loá mỗi vùng", "vùng chữ T: trán, mũi, cằm\nvùng U: hai má", "s_vung", BLUE_T),
    "o5": cell(3, 4, "Vùng dầu", "T dầu: loá ≥ 6 % và gấp đôi\nmá (từ 2,5 %: ít chắc)\nmá dầu: loá ≥ 4 %", "s_luat", RED),
    "q3": n(970, 800, 280, 120, "Ba câu hỏi", "dầu · khô căng · dễ kích ứng\ncâu trả lời của khách\nđược ưu tiên hơn ảnh", "s_hoi", GREEN),
    "law": n(1290, 800, 270, 120, "Luật xếp loại", "loại da và mức độ\ntừng vấn đề\n→ routine, lời giải thích", "s_luat", RED),
}
measure_edges = []
for row in ("k", "w", "r", "o"):
    for i in range(1, 5):
        measure_edges.append(e(i, [R(ms[f"{row}{i}"]), L(ms[f"{row}{i + 1}"])], "back" if i == 4 else "main"))
LEVEL_Y = [mid_y(ms[f"{row}5"]) for row in ("k", "w", "r", "o")]
measure_edges += [
    *[e(5, [(1560, y), (1580, y)], "link", num=False) for y in LEVEL_Y[1:]],
    e(5, [(1560, LEVEL_Y[0]), (1580, LEVEL_Y[0]), (1580, 780), (1425, 780), (1425, 800)], "back", num=(1580, 760)),
    e(5, [R(ms["q3"]), L(ms["law"])], num=False),
]
MEASURES = {
    "height": 1000, "title": "Phân tích da: bên trong các phép đo", "facts": "5 bước · 2 mô hình tự huấn luyện · 2 phép tính màu",
    "groups": [], "group_labels": [], "nodes": ms, "edges": measure_edges,
    "steps": ["Chuẩn hoá ảnh: cắt, căn, đổi hệ màu", "Đo: mô hình AI hoặc phép tính màu", "Gom kết quả theo vùng da",
              "Đổi thành mức so với mặt mẫu", "Luật ghép số đo với ba câu trả lời"],
    "steps_at": (40, 800, 890, 160),
    "legend": [("main", "ảnh đi qua từng bước"), ("back", "ra mức độ, gửi tới luật")], "legend_at": (1030, 120),
}

# 5. Huấn luyện
T5 = [(60, 270), (365, 270), (670, 290), (995, 290), (1320, 240)]


def tc(i, y, name, sub, icon_key, tone, badge=""):
    return n(T5[i][0], y, T5[i][1], 150, name, sub, icon_key, tone, badge)


tr = {
    "t1": tc(0, 196, "ACNE04 + nhãn v2", "1.204 ảnh, 32.443 nốt\ndo chuyên gia khoanh\nchỉ dùng cho học thuật", "pg", TEAL, "dữ liệu"),
    "t2": tc(1, 196, "Chia tập", "bỏ 16 ảnh trùng\ntrain 807 · val 143\ntest 238, để riêng", "s_vung", BLUE_T),
    "t3": tc(2, 196, "Huấn luyện YOLO11n", "Ultralytics · ảnh 1280 px\ncard RTX 3050 4 GB\n80 vòng trong 59 phút", "advisor", VIOLET),
    "t4": tc(3, 196, "Đo và hiệu chỉnh", "test: tìm 63 % số nốt,\n69 % nốt báo là đúng\nmức khớp bác sĩ 61 %,\nlệch ≤ 1 mức: 95 %", "evaluator", BLUE_T),
    "t5": tc(4, 196, "Đưa vào dùng", "xuất ONNX 11 MB\nchạy CPU máy chủ\n0,21 giây mỗi ảnh", "s_kq", TEAL),
    "u1": tc(0, 426, "FFHQ-Wrinkle", "1.000 khuôn mặt có\nnếp nhăn vẽ tay\nphi thương mại", "pg", TEAL, "dữ liệu"),
    "u2": tc(1, 426, "Chia tập", "train 800 · val 100\ntest 100 của tác giả\nmảnh 640 px, làm xấu\nảnh như điện thoại", "s_vung", BLUE_T),
    "u3": tc(2, 426, "Huấn luyện U-Net", "ResNet34 · PyTorch\ncard RTX 3050 4 GB\n3,3 phút mỗi vòng\ntổng hơn 2 giờ", "advisor", VIOLET),
    "u4": tc(3, 426, "Đo và hiệu chỉnh", "test: F1 0,655\nngưỡng mức từ 800 mặt\nđúng mức trán 89 %,\nmắt 77 %, miệng 68 %", "evaluator", BLUE_T),
    "u5": tc(4, 426, "Đưa vào dùng", "xuất ONNX 98 MB\nchạy CPU máy chủ\n0,72 giây mỗi ảnh", "s_kq", TEAL),
    "fail": n(40, 640, 560, 134, "Sự cố đã gặp", "YOLO11s: lỗi bộ nhớ GPU ở vòng 2 → dùng YOLO11n\nU-Net: loss NaN ở vòng 7 → chạy tiếp từ vòng 5,\n"
              "tốc độ học thấp hơn, tự nạp lại khi lỗi", "s_kt", GREY),
    "none": n(640, 640, 500, 134, "Chưa huấn luyện", "lỗ chân lông, đốm nâu, quầng thâm,\nloại da: đã rà dữ liệu công khai, Kaggle,\n"
              "Roboflow, không bộ nào đủ tin cậy", "chan", RED),
}
train_edges = []
for row in ("t", "u"):
    for i in range(1, 5):
        train_edges.append(e(i, [R(tr[f"{row}{i}"]), L(tr[f"{row}{i + 1}"])], "back" if i == 4 else "main"))
TRAIN = {
    "height": 810, "title": "Huấn luyện hai mô hình của Phân tích da", "facts": "4 bước · RTX 3050 4 GB · chạy bằng ONNX trên CPU",
    "groups": [(40, 176, 1536, 200), (40, 406, 1536, 200)],
    "group_labels": [((1340, 361, 220), "Mô hình mụn · YOLO11n"), ((1320, 591, 240), "Mô hình nếp nhăn · U-Net")],
    "nodes": tr, "edges": train_edges,
    "steps": ["Chia tập, để riêng ảnh test", "Huấn luyện trên card RTX 3050", "Đo trên ảnh test, chỉnh ngưỡng mức", "Xuất ONNX, chạy trên máy chủ"],
    "steps_at": (1180, 640, 380, 134),
    "legend": [("main", "dữ liệu đi qua từng bước"), ("back", "mô hình đạt thì đưa vào dùng")], "legend_at": (990, 120),
}

if __name__ == "__main__":
    for name, flow in (("chi-tiet-cong-cu", TOOLS), ("chi-tiet-mcp", MCP), ("chi-tiet-ai", AI), ("chi-tiet-phep-do-da", MEASURES),
                       ("chi-tiet-huan-luyen", TRAIN)):
        page(name, draw_full(flow), flow["height"])
        print("wrote", name)
