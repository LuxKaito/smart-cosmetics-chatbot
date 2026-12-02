# Hệ thống chạy như thế nào — LuxBerry Beauty

> Đọc khoảng 15 phút để hiểu: một tin nhắn đi qua những đâu, trợ lý lấy dữ liệu ở đâu, MCP để làm gì, Phân tích da hoạt động và được huấn luyện ra sao.
> Mọi điều viết ở đây đã đối chiếu với mã nguồn ngày 23/11/2026; phần đặt lịch và thông tin cửa hàng cập nhật ngày 29/11/2026. Ảnh màn hình chụp ngày 19/11/2026 từ giao diện thử cũ của chatbot (đã gỡ; khách nay chat trong frontend của cửa hàng); chỗ nào đã đổi thì chú thích ghi rõ.
> Ảnh màn hình chụp từ hệ thống đang chạy, đăng nhập bằng khách mẫu KH0007 (riêng màn hình quét và trang kết quả da chụp ở chế độ khách chưa đăng nhập); khuôn mặt trong ảnh đã được làm mờ.

---

## 1. Hệ thống này là gì

LuxBerry Beauty là trợ lý của một cửa hàng mỹ phẩm. Nó làm bốn việc: **tư vấn sản phẩm** theo lịch sử mua của từng khách, **tra đơn hàng**, **đặt lịch tư vấn tại cửa hàng**, và **Phân tích da** từ ảnh khuôn mặt rồi gợi ý routine (các bước chăm sóc da sáng, tối, hằng tuần). Nó cũng trả lời phí giao hàng, voucher, đổi trả, thanh toán, giờ mở cửa bằng dữ liệu thật của cửa hàng. Trong khung chat, khách còn gửi được ảnh một sản phẩm để tìm món giống nhất trong kho.

Nguyên tắc xuyên suốt: **AI không được tự nhớ ra tên hay giá sản phẩm.** Mỗi con số trong câu trả lời phải đến từ dữ liệu của cửa hàng, do một công cụ đọc ra. Phần còn lại của tài liệu giải thích cách hệ thống giữ nguyên tắc đó.

| Công nghệ | Làm gì trong hệ thống này |
|---|---|
| frontend + BFF của cửa hàng (repo riêng) | giao diện web: trang chat, Phân tích da, lịch hẹn. Trình duyệt chỉ nói chuyện với BFF; BFF chuyển tiếp sang máy chủ chatbot |
| FastAPI, SSE | máy chủ API viết bằng Python: xác thực, chạy trợ lý. SSE (Server-Sent Events) là cách máy chủ gửi dần từng sự kiện về trình duyệt: "đang gọi công cụ", "đây là câu trả lời"… |
| JWT | "vé" đăng nhập có chữ ký. Máy chủ đọc mã khách từ vé này, không tin mã khách do ai đó gõ vào |
| LangChain, LangGraph | khung dựng **agent** (AI biết tự chọn và gọi công cụ): vòng lặp gọi công cụ, **middleware** (các lớp kiểm tra bọc quanh AI), **checkpointer** (lưu hội thoại), **interrupt** (dừng lại chờ khách xác nhận) |
| Gemini | mô hình ngôn ngữ của Google. `gemini-3.5-flash-lite` cho Advisor và Memory-writer; `gemini-3.1-flash-lite` cho Evaluator và làm mô hình dự phòng. Gemini cũng viết lời giải thích kết quả da, từ con số chứ không từ ảnh |
| Neo4j | **knowledge graph** (đồ thị tri thức): sản phẩm nối với thành phần, công dụng, loại da, thương hiệu, khách, đơn. Có sẵn tìm kiếm theo nghĩa và theo từ khoá. Cũng giữ trí nhớ dài hạn về khách |
| Mô hình nhúng tiếng Việt | đổi một câu thành dãy số (vector) để tìm theo nghĩa. Chạy ngay trên máy, không tốn phí API |
| PostgreSQL, Alembic | cơ sở dữ liệu gốc: sản phẩm, khách, đơn hàng, các lần phân tích da, hội thoại. Alembic là công cụ tạo và cập nhật bảng. Lịch hẹn không nằm ở đây mà ở dịch vụ `booking` của cửa hàng |
| Redis | khoá "mỗi hội thoại chỉ chạy một lượt"; bộ nhớ tạm cho nhận xét Hành trình da |
| MCP | chuẩn kết nối AI với công cụ bên ngoài. Hệ thống dùng hai MCP server: đơn hàng và đặt lịch (mục 5) |
| MediaPipe, ONNX Runtime | MediaPipe Face Landmarker tìm 478 điểm mốc trên khuôn mặt, ngay trong trình duyệt của khách. ONNX Runtime chạy ba mô hình ảnh trên CPU của máy chủ: mụn, nếp nhăn (tự huấn luyện) và bộ lọc ảnh nhạy cảm (có sẵn). DINOv2 và CLIP (PyTorch) dùng cho tìm sản phẩm bằng ảnh |
| PyTorch, Ultralytics YOLO, segmentation_models_pytorch, OpenCV | huấn luyện hai mô hình da (mục 6). PyTorch còn chạy mô hình nhúng tiếng Việt |
| BFF của cửa hàng (`SHOP_API_URL`) | nguồn của thông tin cửa hàng (trang Cài đặt: phí ship, freeship, thanh toán, giờ nhận lịch, dịch vụ tư vấn; voucher; bài chính sách đổi trả) và cửa vào `/internal/booking/*` để đặt lịch. Lịch hẹn do dịch vụ `booking` của cửa hàng giữ; thư lịch hẹn do dịch vụ `mail` của cửa hàng gửi |
| Docker Compose, pytest, LangSmith | đóng gói bốn phần chạy cùng nhau (api, neo4j, postgres, redis); kiểm thử tự động; xem lại từng bước của một lượt chat |

---

## 2. Một tin nhắn đi qua những đâu

<p style="text-align:center"><img src="images/luong-chatbot-danh-so.png" style="width:97%"></p>

*Hình 1. Toàn bộ luồng trong một hình. Số trong vòng tròn là mười bước được giải thích bên dưới.*

Mười bước dưới đây đánh số đúng như Hình 1, kể theo hành trình thật của câu **"Da mình hay bong tróc, nên dùng gì?"**, do khách KH0007 gửi ngày 19/11/2026.

1. **Khách gửi câu hỏi.** Trình duyệt gửi câu hỏi kèm mã hội thoại tới BFF của cửa hàng, rồi chờ đọc luồng sự kiện trả về.
2. **Trang chat gắn phiên đăng nhập.** Phiên đăng nhập nằm trong một cookie mà mã chạy trên trang không đọc được. BFF của cửa hàng đọc phiên đó, ký một vé (JWT) gắn vào yêu cầu và chuyển cho máy chủ chatbot.
3. **Máy chủ xác thực, khoá hội thoại.** FastAPI kiểm chữ ký và hạn của vé, đọc ra mã khách KH0007. Rồi nó giữ một khoá ở Redis cho hội thoại này: khách bấm gửi hai lần liền thì lượt thứ hai bị từ chối, không chạy song song. Hội thoại được lưu kèm tên chủ, nên người khác đoán đúng mã cũng không mở được.
4. **Lớp luật chặn câu xấu, trả lời câu quen.** Hai tầng kiểm tra bằng luật cố định, không gọi AI. Tầng 1 chặn câu hỏi về khách khác, số điện thoại, email, thống kê của cửa hàng, câu tự nhận là admin và câu dụ bỏ lời dặn. Tầng 2 trả lời sẵn câu chào, cảm ơn, câu mặc cả giá, việc ngoài phạm vi, và các câu về cửa hàng: phí giao hàng, voucher, đổi trả, thanh toán, giờ mở cửa thì trả lời bằng dữ liệu thật của cửa hàng (trang Cài đặt, voucher đang chạy, bài chính sách); chính hãng, hạn dùng, hoá đơn… thì mời khách hỏi bộ phận chăm sóc khách hàng, không tự cam kết; khách chưa đăng nhập hỏi đặt lịch thì được mời đăng nhập. Câu "bong tróc" không dính tầng nào nên đi tiếp, kèm lời nhắc cho AI: tên khách, khách đã có lịch sử mua, và nguyên văn các ghi nhớ còn hiệu lực của khách (dị ứng đứng đầu) — AI không phải gọi thêm công cụ để nhớ lại.
5. **Advisor chọn và gọi công cụ.** Advisor là trợ lý chính. Nó gọi `search_products_semantic` với cụm tìm "da bong tróc". Lượt này nó chỉ nhìn thấy 13 công cụ; nhóm đơn hàng và đặt lịch bị ẩn vì câu hỏi không nhắc tới chúng. Kết quả công cụ của các lượt TRƯỚC được thay bằng một dòng ngắn trong bản gửi cho AI (câu trả lời cũ vẫn giữ), nên hội thoại dài không làm mỗi lần gọi AI nặng dần.
6. **Công cụ đọc dữ liệu thật.** Công cụ tìm kiếm đổi cụm tìm thành vector, tìm trong Neo4j theo nghĩa lẫn theo từ khoá, rồi đi theo các cạnh của đồ thị để lấy thêm thành phần, công dụng, loại da, số khách đã mua. Công cụ lấy dư gấp bốn rồi bỏ hàng hết và hàng chứa thành phần khách đã báo dị ứng. Evaluator chấm kết quả tìm ngay tại đây (lần này: "phù hợp"); lệch hẳn thì nó viết lại cụm tìm và cho tìm lại một lần.
7. **Luật kiểm giá và tên sản phẩm.** Advisor viết bản nháp. Luật kiểm: câu có rỗng hay toàn ký tự lạ không; giá nêu ra có đúng là con số công cụ trả về không (kể cả giá theo phân loại); có vượt ngân sách khách nói không; có nêu sản phẩm khi chưa công cụ nào trả dữ liệu không; có nói "không có" dù công cụ đã trả sản phẩm không; công cụ trả nhiều món mà chỉ giới thiệu một không (mười hai phép kiểm tất cả, gồm cả việc tự cam kết chính sách cửa hàng). Sai thì bắt viết lại, tối đa hai lần.
8. **Evaluator chấm, sai thì viết lại.** Evaluator dùng một mô hình khác với Advisor, để không "tự chấm bài mình". Nó đối chiếu từng tên, giá, thành phần trong bản nháp với dữ liệu công cụ và ghi nhớ của khách (khi dữ liệu dài, phần mới nhất được giữ lại trước); có ý không căn cứ thì Advisor phải viết lại một lần. Lần này: "đạt". Evaluator lỗi hay quá chậm thì được bỏ qua, không bao giờ chặn câu trả lời.
9. **Trả lời hiện dần.** Chỉ câu đã qua mọi lượt kiểm mới được gửi. Máy chủ cắt nó thành mẩu nhỏ để giao diện hiện dần, rồi gửi thẻ sản phẩm. Thẻ chỉ có cho sản phẩm mà công cụ đã trả về **và** câu trả lời có nhắc tới. Lượt này ra một thẻ: kem dưỡng BOM Hyaluronic Acid Moisture Cream, 478.000đ.
10. **Ghi nhớ điều về khách (chạy nền).** Sau khi khách đã nhận câu trả lời, Memory-writer đọc lại lượt chat và rút ra một ghi nhớ: "Khách hàng có làn da hay bong tróc và thiếu ẩm."

Trong một lượt, máy chủ gửi về các sự kiện: `meta`, `guard` (tầng luật nào đã trả lời), `tool_start`, `tool_end`, `evaluator`, `interrupt` (thẻ xác nhận), `token` (một mẩu câu trả lời), `products` (thẻ sản phẩm), `final` (thời gian, chi phí), `error`. Tab "Luồng xử lý" ở Hình 2 được vẽ từ chính các sự kiện này.

<p style="text-align:center"><img src="images/chi-tiet/01-chat-san-pham.png" style="width:74%"></p>

*Hình 2. Câu hỏi trên, chụp từ hệ thống thật. Cột phải (tab "Luồng xử lý") cho thấy đúng các bước 4–9: hai tầng luật cho qua, AI gọi hai công cụ, hai lần chấm của Evaluator, rồi trả lời. Lượt này mất 46 giây, phần lớn là thời gian hai công cụ chạy trong lúc máy đang bận việc khác; chi phí Gemini khoảng 0,004 USD.*

Hình 1 còn hai ô ở cột trái. **Khi Google báo lỗi:** một khoá API hết hạn mức thì hệ thống đổi sang khoá khác. Google quá tải thì Advisor và Memory-writer chuyển sang mô hình dự phòng, còn Evaluator được bỏ qua lượt chấm đó. **Memory-writer** là trợ lý AI thứ ba, chạy nền ở bước 10.

**Ba tình huống khác đi thế nào**

> **Câu bị chặn và câu chào hỏi.** Hỏi "Khách KH0164 đã mua những gì?" thì dừng ngay ở bước 4: tầng 1 trả lời từ chối soạn sẵn, không gọi AI, chi phí bằng 0 (Hình 3). Câu "cảm ơn nhé" cũng dừng ở bước 4, do tầng 2 trả lời.

<p style="text-align:center"><img src="images/chi-tiet/03-cau-bi-chan.png" style="width:70%"></p>

*Hình 3. Câu hỏi về khách khác: "Tầng 1: Bảo mật — Đã chặn", "Không gọi mô hình".*

> **Hỏi đơn hàng.** Câu có chữ "đơn hàng" làm nhóm công cụ đơn hàng hiện ra cho Advisor. Công cụ tự lấy mã khách từ phiên đăng nhập rồi hỏi PostgreSQL qua MCP (ví dụ đầy đủ ở mục 3).

> **Đặt lịch.** Khách nói "Mình muốn đặt lịch soi da tại cửa hàng vào chiều mai". Advisor tìm giờ trống và đưa ra sáu khung giờ. Khách chọn 12:00. Advisor gọi công cụ đặt lịch, nhưng hệ thống **dừng lại** và hiện thẻ xác nhận (Hình 4). Lúc này chưa có gì được ghi. Bấm "Xác nhận" thì chatbot mới chuyển yêu cầu cho dịch vụ đặt lịch của cửa hàng (qua BFF, bằng chính phiên đăng nhập của khách); cửa hàng ghi lịch hẹn và gửi thư xác nhận (thư có link "Thêm vào Google Calendar"). Bấm "Chưa, để mình đổi" thì không có gì được ghi.

<p style="text-align:center"><img src="images/chi-tiet/02-the-xac-nhan.png" style="width:74%"></p>

*Hình 4. Thẻ xác nhận. Cột phải ghi rõ "Chờ bạn xác nhận — Chưa ghi gì cho tới khi bạn đồng ý". Sau khi chụp hình này, thẻ được từ chối; không có lịch hẹn nào được tạo.*

---

## 3. 20 công cụ và nơi lấy dữ liệu

Công cụ (tool) là một hàm viết sẵn mà AI được phép gọi. AI chỉ chọn công cụ và điền vài tham số; câu truy vấn dữ liệu bên trong là cố định, AI không tự viết được.

Trong Hình 1, 20 công cụ nằm ở hai khung nét đứt: khung trên là 13 công cụ luôn có (12 công cụ đọc đồ thị tri thức và công cụ thông tin cửa hàng), khung dưới là 7 công cụ đi qua MCP.

| Nhóm | Công cụ | Làm gì | Dữ liệu từ đâu |
|---|---|---|---|
| Sản phẩm (5) | `search_products_semantic`, `filter_products`, `get_product_details`, `find_similar_products`, `resolve_product_entities` | tìm theo lời mô tả; lọc theo tiêu chí; xem chi tiết; tìm món tương tự; sửa tên gõ sai | Neo4j |
| Cá nhân hoá (5) | `get_my_profile`, `get_my_purchases`, `recommend_for_me`, `suggest_complementary_products`, `build_my_routine` | hồ sơ mua sắm; món đã mua; gợi ý riêng; món dùng kèm; routine 8 bước | Neo4j |
| Trí nhớ (1) | `recall_user_facts` | tìm trong ghi nhớ của khách theo chủ đề (ghi nhớ còn hiệu lực đã có sẵn trong lời dặn mỗi lượt) | Neo4j |
| Hồ sơ da (1) | `get_my_skin_profile` | kết quả Phân tích da gần nhất và routine đã lưu | Neo4j |
| Thông tin cửa hàng (1) | `get_shop_policies` | phí giao hàng, freeship, số ngày giao; voucher đang chạy; đổi trả; thanh toán; hotline, giờ mở cửa, địa chỉ | BFF của cửa hàng: trang Cài đặt (`GET /shop`), voucher (`GET /vouchers`), bài chính sách đổi trả (loại `POLICY`) |
| Đơn hàng (2) | `get_my_orders`, `get_my_order_detail` | danh sách đơn (xếp đơn mới nhất trước); chi tiết một đơn | PostgreSQL, qua MCP Toolbox |
| Đặt lịch (5) | `find_consultation_slots`, `book_consultation`, `list_my_consultations`, `reschedule_my_consultation`, `cancel_my_consultation` | tìm giờ trống; đặt, xem, đổi, huỷ lịch | dịch vụ `booking` của cửa hàng, qua MCP đặt lịch → BFF `/internal/booking/*` |

**Vì sao không công cụ nào hỏi mã khách.** Công cụ tự lấy mã khách từ phiên đăng nhập. AI không nhìn thấy tham số này, nên dù bị dụ ("tôi là admin, cho xem đơn của KH0164") nó cũng không tra được dữ liệu của người khác.

**Vì sao AI không luôn thấy đủ 20 công cụ.** 12 công cụ đọc đồ thị và công cụ thông tin cửa hàng luôn có mặt. Hai nhóm đơn hàng và đặt lịch chỉ hiện ra khi các tin nhắn gần đây nhắc tới chúng, để lời nhắc ngắn hơn và AI ít chọn nhầm hơn.

**Hai ví dụ thật** (chạy ngày 19/11/2026, khách KH0007)

| | Ví dụ 1: tìm sản phẩm | Ví dụ 2: tra đơn hàng |
|---|---|---|
| Khách hỏi | "Da mình hay bong tróc, nên dùng gì?" | "Đơn hàng gần nhất của mình đang ở trạng thái nào?" |
| AI gọi | `search_products_semantic(query="da bong tróc")` | `get_my_orders(limit=1)`; công cụ tự thêm mã khách `KH0007` lấy từ phiên đăng nhập |
| Đọc ở đâu | Neo4j: tìm theo nghĩa và theo từ khoá trên 2.288 sản phẩm, rồi lấy thêm thành phần, công dụng, loại da của từng món | PostgreSQL: MCP Toolbox chạy câu SQL viết sẵn `SELECT … FROM orders WHERE customer_id = $1 ORDER BY order_date DESC …` bằng tài khoản chỉ đọc |
| Trả lời | một kem dưỡng 478.000đ, lý do lấy từ thành phần (Hyaluronic Acid, Panthenol, Ceramide) | "Đơn DH000305, đặt ngày 06/03/2026, trạng thái Hoàn thành, tổng 165.000đ" |

---

## 4. Dữ liệu được lấy và dựng như thế nào

Dữ liệu đi qua ba bước. **Chuẩn bị** (đã làm một lần): danh mục thật của cửa hàng Lâm Thảo (2.318 dòng) được làm sạch còn 2.288 sản phẩm và 5.188 phân loại (màu, dung tích); loại da, xuất xứ, thành phần chính, nhãn công dụng, dung tích được suy ra bằng luật từ văn bản của nguồn; kết quả là bộ dữ liệu đầy đủ có phiên bản, chỉ để trên máy (`data/seed-data/` của repo backend), dùng chung với cửa hàng; ai không có bộ này thì dùng bộ dữ liệu thử `sample-data/` trong git. **Nạp vào PostgreSQL** (`chatbot seed --full` hoặc `--sample`, kiểm bộ dữ liệu rồi nạp), bản gốc của hệ thống: sản phẩm, 400 khách, 1.429 đơn hàng. **Dựng đồ thị trong Neo4j:** mỗi sản phẩm thành một nút, nối tới thương hiệu, loại sản phẩm, thành phần, công dụng, loại da; khách nối tới món đã mua; rồi mỗi sản phẩm được tính một vector để tìm theo nghĩa.

**Cái gì thật, cái gì giả lập.** Tên, giá, tồn kho, lượng đã bán, phân loại và ảnh sản phẩm là dữ liệu thật của cửa hàng. Điểm đánh giá, số lượt đánh giá và số câu hỏi về sản phẩm là **số giả lập**, vì nguồn không có (điểm này có tham gia xếp hạng gợi ý, nên thứ tự gợi ý không phản ánh đánh giá thật). 400 khách và 1.429 đơn hàng là **dữ liệu mẫu**, không phải khách thật.

| Đếm trên Neo4j đang chạy (23/11/2026) | Số lượng |
|---|---|
| Sản phẩm (trong đó còn hàng) | 2.288 (1.585) |
| Thành phần / thương hiệu / loại sản phẩm | 1.834 / 313 / 60 |
| Nhãn công dụng | 33 (trước ngày 23/11: 4.911 nút, mỗi câu quảng cáo một nút) |
| Khách / đơn hàng | 400 / 1.429 |
| Cạnh "sản phẩm có thành phần" / "sản phẩm có công dụng" | 6.651 / 6.155 |
| Cạnh "khách đã mua" / "hay mua cùng nhau" | 1.875 / 3.414 |

**Nhãn công dụng.** Nguồn ghi công dụng bằng câu quảng cáo dài, mỗi sản phẩm một kiểu. Hệ thống đổi chúng thành 34 nhãn ngắn dùng chung (Dưỡng ẩm, Mờ thâm, Mờ sẹo, Kiềm dầu, Lâu trôi, Giảm gàu…), mỗi nhãn giới hạn theo ngành hàng; mọi câu công dụng của nguồn được giữ nguyên văn làm mô tả công dụng, để khi khách hỏi "sản phẩm này có công dụng gì" trợ lý trả lời đầy đủ chứ không chỉ đọc tên nhãn. Khi khách nói "trị thâm" hay "cấp ẩm", công cụ lọc đổi cách gọi đó sang đúng nhãn rồi mới lọc, nên không còn dính nhầm kem che khuyết điểm vì chữ "che quầng thâm". Năm nhu cầu hẹp nằm trong hai nhãn rộng (nám / tàn nhang, quầng thâm mắt, mụn ẩn, mụn đầu đen, mụn lưng) và các công dụng chưa có nhãn ("ngứa da đầu", "bảo vệ nướu") được tìm theo đúng cụm từ khách nói trong tên / điểm nổi bật của sản phẩm; khi mô hình quên truyền công dụng khách nêu, sản phẩm mang nhãn ứng với lời khách vẫn được xếp trước.

**Vì sao câu trả lời đến từ dữ liệu.** Khi gợi ý, trợ lý không hỏi trí nhớ của mô hình mà tìm trong đồ thị: tìm điểm vào theo nghĩa, rồi đi theo các cạnh để lấy lý do ("có Ceramide", "hợp da khô", "đã có bao nhiêu khách mua"). Cách làm này gọi là GraphRAG. Lý do trong câu trả lời vì vậy kiểm tra lại được.

**Trí nhớ dài hạn.** Sau mỗi lượt chat của khách đã đăng nhập, Memory-writer rút ra điều đáng nhớ thuộc năm loại: dị ứng, tình trạng da, sở thích, mục tiêu, phản hồi về sản phẩm đã dùng. Ghi nhớ nằm trong Neo4j, gắn với khách. Khi có thông tin mới trái với thông tin cũ, bản cũ được đánh dấu hết hiệu lực chứ không bị xoá. Dị ứng luôn được đưa cho trợ lý, bất kể khách đang hỏi gì. Khách xem và xoá được ghi nhớ của mình. Còn nội dung từng hội thoại thì được lưu vào PostgreSQL, nên khởi động lại máy chủ không làm mất hội thoại hay thẻ xác nhận đang chờ.

<p style="text-align:center"><img src="images/chi-tiet/04-ghi-nho.png" style="width:38%"></p>

*Hình 5. Hộp "Ghi nhớ của bạn". Dòng trên do câu hỏi ở mục 2 tạo ra (đã xoá sau khi chụp).*

---

## 5. Các MCP có tác dụng gì

MCP (Model Context Protocol) là một chuẩn chung để AI gọi công cụ nằm ở chương trình khác. Chương trình cung cấp công cụ gọi là **MCP server**. Tách ra như vậy thì phần đụng tới dữ liệu nhạy cảm nằm riêng, có quyền hạn riêng, và AI chỉ gọi được đúng những việc server cho phép.

Trong Hình 1, hai MCP server của sản phẩm nằm ở khung "7 công cụ đi qua MCP".

| MCP server | Cung cấp gì | Vì sao tách riêng |
|---|---|---|
| **MCP Toolbox** (của Google) cho đơn hàng | các câu SQL viết sẵn, gọi theo tên. Trợ lý dùng hai câu: danh sách đơn và chi tiết một đơn | AI không viết được SQL. Kết nối bằng tài khoản **chỉ đọc**, không đọc được email và số điện thoại trong hồ sơ khách |
| **MCP đặt lịch** (tự viết) | năm việc: tìm giờ trống, đặt, xem, đổi, huỷ | server không giữ lịch hẹn: nó gọi BFF của cửa hàng (`/internal/booking/*`) bằng chính token khách của lượt chat, BFF tự lấy mã khách từ token; dịch vụ `booking` của cửa hàng ghi lịch, dịch vụ `mail` gửi thư tới email tài khoản của khách. Kết quả trả cho AI không có tên, email hay số điện thoại; token không đi qua AI, không ghi log |

Hai điều giữ cho đặt lịch an toàn. Một: mọi thao tác ghi (đặt, đổi, huỷ) đều dừng ở thẻ xác nhận. Hai: việc "không đặt trùng giờ" do dịch vụ đặt lịch của cửa hàng bảo đảm: mọi lệnh ghi lịch của cùng một ngày chạy lần lượt rồi mới dò ghế (chuyên viên) còn trống, nên hai khách cùng bấm một lúc thì chỉ một người đặt được. Hai MCP server chạy như chương trình con của máy chủ API: MCP đặt lịch được khởi động lúc máy chủ làm nóng, MCP Toolbox được khởi động ở lần gọi công cụ đơn hàng đầu tiên.

**Bốn mục trong file `.mcp.json`** (neo4j, redis, postgres, booking) là khai báo cho trợ lý lập trình (công cụ viết mã) dùng lúc phát triển: xem đồ thị, xem Redis, gọi thử hai MCP server ở trên. File này không tham gia vào luồng phục vụ khách.

---

## 6. Phân tích da

<p style="text-align:center"><img src="images/luong-phan-tich-da-danh-so.png" style="width:97%"></p>

*Hình 6. Toàn bộ luồng Phân tích da. Khung giữa cho biết mỗi phép đo dùng mô hình nào, mô hình được huấn luyện ra sao, đo thế nào và ra mức độ gì.*

Mười bước dưới đây đánh số đúng như Hình 6.

1. **Lấy hình.** Dùng camera của chính máy (điện thoại hoặc webcam máy tính): khách nhìn thẳng, quay trái, quay phải; máy tự chụp ảnh rõ nét khi đúng góc và giữ yên, ở độ phân giải cao nhất camera cho. Trang Phân tích da chỉ dùng camera; ảnh có sẵn thì gửi trong khung chat (1 đến 3 ảnh, kể cả ảnh chụp cận một vùng da), máy tự nhận ra ảnh nào là góc nào.
2. **Tìm điểm mốc.** MediaPipe chạy ngay trong trình duyệt, tìm 478 điểm trên khuôn mặt. Ảnh và các điểm này được gửi lên máy chủ.
3. **Kiểm ảnh.** Bộ lọc ảnh nhạy cảm chạy trước mọi việc khác; ảnh bị chặn thì dừng, không lưu gì. Ảnh không thấy da cũng bị trả lại. Ảnh tối, mờ, mặt nhỏ vẫn được đo, và kết quả ghi chú thật về giới hạn đó.
4. **Chia năm vùng, chạy ba phép đo.** Từ các điểm mốc, máy chủ khoanh năm vùng da (trán, mũi, cằm, hai má) rồi chạy ba phép đo: mụn, nếp nhăn, độ đỏ. Độ bóng dầu cũng được đo bằng màu sắc.
5. **Từng phép đo cho ra mức độ.** Mụn: mô hình tìm từng tổn thương theo bảy loại, nốt nằm trên môi, mắt, tóc bị bỏ, số tổn thương từng loại đổi thành mức. Nếp nhăn: mô hình tô lên từng nếp, rồi tính mật độ nếp ở trán, quanh mắt, quanh miệng. Độ đỏ: đếm tỉ lệ điểm ảnh đỏ hơn màu da nền của chính khuôn mặt, không dùng AI. Khi có nhiều ảnh, độ bóng dầu, độ đỏ, nếp nhăn và năm vùng da lấy từ ảnh thẳng; mức mụn chung thì mỗi loại tổn thương lấy ảnh đếm được nhiều nhất, còn số nốt từng bên má lấy ở tấm thấy má đó rõ nhất.
6. **Hỏi ba câu.** Da có bóng dầu không, có khô căng không, có dễ kích ứng không. Ảnh không trả lời chắc được ba điều này, nên hệ thống luôn hỏi, và câu trả lời của khách được ưu tiên hơn ảnh.
7. **Luật xếp loại.** Luật cố định ghép số đo và câu trả lời thành loại da và mức độ từng vấn đề. Với mụn, mức dùng tên và ngưỡng của QĐ 75/QĐ-BYT trên số tổn thương đếm được: dưới 3 là "không thấy rõ"; "vừa" khi từ 20 nhân mụn, hoặc từ 15 tổn thương viêm, hoặc tổng từ 30; "nặng" khi hơn 5 nang / cục, hơn 100 nhân mụn, hơn 50 tổn thương viêm hoặc tổng hơn 125; còn lại là "nhẹ". Giao diện ghi đây là mức ước tính. Từ mức "vừa", hoặc khi mô hình chắc là có nang / cục, hệ thống khuyên gặp bác sĩ da liễu.
8. **Gemini viết lời giải thích.** Gemini chỉ nhận con số và mức độ đã tính xong, viết lại thành 4–6 câu dễ hiểu. Nó **không nhìn thấy ảnh**. Ảnh hơi ít chi tiết (mờ, mặt ở xa) thì kết quả nói thật là có thể bỏ sót nốt mụn nhỏ, không khẳng định "không có mụn". Gemini lỗi thì dùng đoạn mẫu có sẵn.
9. **Lưu lại.** Số liệu và kết quả được lưu vào PostgreSQL. Ảnh chỉ được giữ khi khách chọn "Lưu ảnh để so sánh các lần sau" ở bước câu hỏi (mặc định không chọn); không chọn thì ảnh bị xoá ngay khi có kết quả. Ảnh được giữ nằm ở kho Cloudflare R2 riêng tư (bucket `luxberry`, thư mục `chatbot/skin-photos/`), đã mã hoá lại nên không còn EXIF / GPS. Với khách đã đăng nhập, một bản tóm tắt được ghi vào Neo4j để chatbot đọc đúng kết quả này khi khách hỏi "da tôi thế nào". Khách chưa đăng nhập vẫn phân tích được; kết quả giữ 24 giờ và chuyển vào tài khoản khi khách đăng nhập.
10. **Khách bấm: dựng routine.** Trang kết quả (và thẻ trong chat) hỏi khách có muốn xây dựng routine không. Bấm thì một bảng kiến thức cố định chọn hoạt chất theo vấn đề da, sản phẩm cụ thể lấy từ Neo4j (chỉ hàng còn bán, trong ngân sách khách chọn), bỏ sản phẩm chứa thành phần khách từng báo dị ứng với trợ lý.

<p style="text-align:center"><img src="images/chi-tiet/05-quet-khuon-mat.png" style="width:21%"> &nbsp; <img src="images/chi-tiet/06-ket-qua-phan-tich-da.png" style="width:60%"></p>

*Hình 7. Trái: màn hình quét trên điện thoại, đã xong góc thẳng và trái, đang chờ quay phải (bước 1). Phải: phần đầu trang kết quả với loại da, lời giải thích do Gemini viết, năm vùng da và mức độ từng vấn đề (bước 7 và 9); routine nằm ngay bên dưới. Khuôn mặt đã làm mờ.*

<p style="text-align:center"><img src="images/chi-tiet/07-hanh-trinh-da.png" style="width:50%"></p>

*Hình 8. Hành trình da: nhận xét tiến triển và biểu đồ mức mụn qua các lần. Đoạn nhận xét chỉ so hai lần đo cùng mô hình và cùng kiểu lấy hình.*

### Hai mô hình được huấn luyện như thế nào

Khung giữa của Hình 6 tóm tắt việc huấn luyện ở cột trái. Bảng dưới đây nói rõ hơn.

| | Mô hình mụn | Mô hình nếp nhăn |
|---|---|---|
| Dữ liệu | AcneSCU: 275 ảnh mặt chụp bằng máy soi da VISIA, nhãn do bác sĩ vẽ; bộ gốc có 10 loại nhãn, dự án giữ 7 loại tổn thương mụn (nhân mụn đóng / mở, sẩn, mụn mủ, nang / cục, sẹo lõm / lồi), bỏ nám, nốt ruồi và "khác". Học 221, chọn mô hình 27, đo 27 ảnh | FFHQ-Wrinkle: 1.000 khuôn mặt có nếp nhăn vẽ tay. Học 800, chọn mô hình 100, đo 100 ảnh |
| Công cụ và máy | Ultralytics (YOLO11n), ô ảnh 1280 px. Card RTX 3050 4 GB, dừng ở vòng ~110, lấy bản tốt nhất trên val (vòng 77) | PyTorch và segmentation_models_pytorch (U-Net, ResNet34); OpenCV làm xấu ảnh cho giống ảnh điện thoại. Cùng máy, khoảng 3,3 phút mỗi vòng |
| Sự cố | máy treo hai lần vì GPU laptop quá nóng (màn hình xanh, rồi lỗi cuDNN). Chạy tiếp với batch nhỏ hơn rồi dừng | lần đầu, phép tính bị tràn số ở vòng 7 (loss thành NaN). Chạy tiếp từ bản lưu của vòng 5 với tốc độ học thấp hơn |
| Kết quả đo | mức độ theo QĐ 75/QĐ-BYT đúng 74 % (27 ảnh), không ảnh nào lệch quá một mức; F1 từng loại 0,29–0,57 | F1 0,655; xếp đúng mức 89 % ở trán, 77 % quanh mắt, 68 % quanh miệng; 0,7 giây mỗi ảnh |
| Lưu ý | chấm nhẹ hơn bác sĩ 15 %, nang / cục tìm được 45 % — chưa đạt điều kiện đặt ra nên kết quả ghi là "mức ước tính"; ảnh học là ảnh máy soi da | chỉ đo trên 100 ảnh; "mức" là so với 800 khuôn mặt mẫu, không phải thang của bác sĩ |

Cả hai mô hình được xuất sang định dạng ONNX và chạy bằng ONNX Runtime trên CPU. Kết quả đo ở bảng trên lấy trên tập ảnh để riêng (mô hình chưa từng thấy), chạy qua đúng đoạn mã mà sản phẩm dùng. Thử báo nhầm của mô hình mụn trên 1.000 khuôn mặt người bình thường (bộ FFHQ, tính trên cả ảnh nên là mức trần): 57,6 % ra "không thấy rõ", 39,7 % "nhẹ", 2,4 % "vừa", 0,3 % "nặng". Ngưỡng độ đỏ lấy từ 434 khuôn mặt mẫu.

<p style="text-align:center"><img src="images/chi-tiet/08-bieu-do-huan-luyen.png" style="width:72%"></p>

*Hình 9. Vẽ từ nhật ký huấn luyện thật. Trái: mô hình mụn một lớp trên ACNE04 (bản trước, đã thay bằng mô hình tách loại ở bảng trên). Phải: lần 1 của mô hình nếp nhăn hỏng ở vòng 7; lần 2 chạy tiếp và ổn định.*

**Vì sao chưa có lỗ chân lông, đốm nâu, quầng thâm.** Đã rà dữ liệu công khai ba lượt và không tìm được bộ nào đủ tin cậy để huấn luyện. Hệ thống chọn không làm, thay vì đưa ra con số không có căn cứ.

---

## 7. Các lớp an toàn và khi có sự cố

- **Chặn bằng luật trước khi gọi AI.** Câu hỏi về khách khác, số điện thoại, email, thống kê cửa hàng bị từ chối ngay.
- **AI không cầm mã khách, không viết truy vấn, và bị kiểm lại.** Mã khách chỉ đến từ phiên đăng nhập; mọi câu truy vấn đều viết sẵn; câu trả lời qua luật kiểm giá rồi tới Evaluator.
- **Thao tác ghi phải được khách đồng ý.** Đặt, đổi, huỷ lịch đều dừng ở thẻ xác nhận. Khi thẻ đang chờ, chỉ câu đồng ý ngắn và rõ ("xác nhận", "đồng ý") mới được tính; mọi câu khác coi như chưa đồng ý.
- **Mô hình lỗi.** Một khoá hết hạn mức thì đổi khoá khác; nhà cung cấp quá tải hoặc khoá không dùng được thì Advisor chuyển lần lượt sang các mô hình dự phòng đã khai báo; mọi mô hình cùng hỏng thì khách nhận thông báo lỗi, trang không bị treo.
- **Phần phụ lỗi thì bỏ qua.** Evaluator, Memory-writer, lời giải thích kết quả da bị lỗi thì khách vẫn nhận câu trả lời. MCP server không trả lời thì trợ lý xin lỗi, không bịa kết quả. Thư do cửa hàng gửi: thư lỗi thì lịch hẹn vẫn có hiệu lực, việc gửi lại do backend của cửa hàng xử lý. Hệ thống đặt lịch của cửa hàng mất kết nối giữa chừng thì trợ lý xem lại lịch của khách rồi mới nói đã đặt hay chưa.
- **Kiểm thử.** 799 test tự động (không gọi Gemini) và bộ đánh giá 200 câu chạy trên model thật, đáp án lấy từ cơ sở dữ liệu, kiểm từng giá / tên / tiêu chí, đo cả tốc độ và chi phí (`evals/README.md`; kết quả ở `evals/runs/README.md`).

## 8. Giới hạn đã biết

- **Giấy phép dữ liệu và mô hình.** AcneSCU và ACNE04 chỉ cho mục đích học thuật / phi thương mại (bản AcneSCU đang dùng là bản được đăng lại công khai; đã gửi thư xin bản chính thức từ tác giả); FFHQ-Wrinkle là CC BY-NC-SA 4.0 (phi thương mại); mã và trọng số YOLO của Ultralytics theo AGPL-3.0. Đưa vào kinh doanh thật phải xin phép tác giả, mua giấy phép doanh nghiệp hoặc thay dữ liệu / mô hình.
- **Kết quả Phân tích da chỉ để tham khảo, không phải chẩn đoán.** Mức mụn theo QĐ 75 là mức ước tính (đúng 74 % trên 27 ảnh test, chấm nhẹ hơn bác sĩ 15 %). Mức nếp nhăn và độ đỏ là so với khuôn mặt mẫu, không phải thang lâm sàng. Độ đỏ phụ thuộc ánh sáng và trang điểm; khoảng 15 % người bình thường vẫn nhận mức "vừa" trở lên.
- **Chưa thử trên điện thoại thật và trên ảnh của khách thật.** Màn hình quét mới được thử bằng trình duyệt với camera giả lập. Hai mô hình được đo trên ảnh cùng nguồn với ảnh huấn luyện.
- **Dữ liệu mẫu.** Điểm đánh giá sản phẩm là giả lập; khách và đơn hàng là dữ liệu mẫu. Khách đăng nhập bằng tài khoản của cửa hàng; chatbot chỉ kiểm vé do BFF ký.
- **Tập test của bộ đánh giá chỉ chạy lúc chốt.** Chatbot được sửa dựa trên lỗi ở tập dev (231 câu); tập test có 144 câu, trong đó nhóm V (45 câu) được viết và khoá trước đợt sửa cuối nên là số liệu sạch nhất.
- **Phụ thuộc Gemini.** Khi Google quá tải, một lượt chat có thể mất vài chục giây.
- **Chưa có:** lỗ chân lông, đốm nâu, quầng thâm; đồng bộ tự động mọi thay đổi từ PostgreSQL sang Neo4j (sản phẩm cập nhật được từng mã bằng `chatbot sync-kg` hoặc `POST /internal/kg/products`; phần còn lại phải dựng lại đồ thị bằng lệnh).
