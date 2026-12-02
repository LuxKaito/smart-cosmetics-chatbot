# LuxBerry Beauty — Trợ lý tư vấn mỹ phẩm và Phân tích da bằng AI

> Báo cáo mô tả dự án: chức năng, kiến trúc, dữ liệu, luồng xử lý, mô hình, đánh giá, cài đặt và giới hạn
> Đồ án khoá luận · bản chốt ngày 23/11/2026
> Mọi con số trong báo cáo lấy từ mã nguồn, cơ sở dữ liệu và các lần đo lưu trong kho mã (đối chiếu ngày 23/11/2026; phần đặt lịch, thông tin cửa hàng và cấu trúc kho mã cập nhật 29/11/2026)
> Ảnh màn hình chụp từ hệ thống đang chạy bằng khách mẫu; khuôn mặt và tên khách đã được làm mờ

---

## 1. Tổng quan

### 1.1 Bài toán và phạm vi

LuxBerry Beauty là trợ lý trò chuyện của một cửa hàng mỹ phẩm, kèm tính năng **Phân tích da** từ ảnh khuôn mặt. Dự án là đồ án khoá luận, chạy trên dữ liệu danh mục thật của một cửa hàng (2.288 sản phẩm) và dữ liệu khách / đơn hàng mẫu; không phải sản phẩm thương mại.

Hệ thống làm sáu việc:

| Việc | Mô tả ngắn |
|---|---|
| Tư vấn sản phẩm | tìm theo lời mô tả ("da mình hay bong tróc"), lọc theo tiêu chí (loại, giá, thành phần, loại da, công dụng, thương hiệu), so sánh, tìm món tương tự / rẻ hơn, gợi ý dùng kèm, dựng routine |
| Cá nhân hoá | gợi ý theo lịch sử mua và theo điều trợ lý đã ghi nhớ về khách (dị ứng, tình trạng da, sở thích, mục tiêu) |
| Tra đơn hàng | danh sách và chi tiết đơn của chính khách đang đăng nhập |
| Đặt lịch tư vấn tại cửa hàng | tìm giờ trống, đặt, xem, đổi, huỷ; mọi thao tác ghi đều chờ khách bấm xác nhận; lịch hẹn do dịch vụ `booking` của cửa hàng giữ, thư do dịch vụ `mail` của cửa hàng gửi |
| Thông tin cửa hàng | phí giao hàng, freeship, số ngày giao, voucher đang chạy, đổi trả, thanh toán, hotline / giờ mở cửa: trả lời bằng dữ liệu thật đọc từ backend của cửa hàng |
| Phân tích da | từ 1–3 ảnh: mức mụn (ước tính theo QĐ 75/QĐ-BYT), nếp nhăn, độ đỏ, độ bóng dầu; hỏi thêm ba câu; xếp loại da; dựng routine từ sản phẩm của cửa hàng |
| Tìm sản phẩm bằng ảnh | khách gửi ảnh một sản phẩm, hệ thống đưa năm sản phẩm giống nhất trong kho để khách chọn |

**Nguyên tắc xuyên suốt: AI không được tự nhớ ra tên hay giá sản phẩm.** Mỗi tên, giá, thành phần trong câu trả lời phải đến từ dữ liệu của cửa hàng, do một công cụ viết sẵn đọc ra, và được kiểm lại trước khi gửi cho khách. Phần lớn thiết kế của hệ thống là để giữ nguyên tắc này.

### 1.2 Kiến trúc trong một đoạn

Một trợ lý chính (**Advisor**) chọn và gọi 20 công cụ; một trợ lý chấm điểm dùng mô hình khác (**Evaluator**) kiểm kết quả tìm kiếm và câu trả lời; một trợ lý chạy nền (**Memory-writer**) ghi nhớ điều đáng nhớ về khách. Quanh ba trợ lý là các lớp kiểm tra bằng luật cố định, không dùng AI: chặn câu hỏi xâm phạm dữ liệu, trả lời soạn sẵn câu quen thuộc, kiểm giá và tên sản phẩm trong câu trả lời. Dữ liệu gốc nằm ở PostgreSQL; Neo4j giữ đồ thị tri thức dựng từ PostgreSQL và hai chỉ mục tìm kiếm (theo nghĩa và theo từ khoá). Khách chat trong frontend của cửa hàng (smart-cosmetics-frontend) qua BFF; máy chủ chatbot là FastAPI, đóng gói bằng Docker Compose. Thông tin cửa hàng và lịch hẹn tư vấn lấy từ backend của cửa hàng (NestJS) qua BFF.

### 1.3 Kết quả chính

| | |
|---|---|
| Dữ liệu | 2.288 sản phẩm, 5.188 phân loại (màu / dung tích), 313 thương hiệu, 60 loại sản phẩm, 1.834 thành phần, 34 nhãn công dụng chuẩn; 400 khách mẫu, 1.429 đơn mẫu |
| Bộ đánh giá | 375 câu hỏi, 22 nhóm, tách dev 231 / test 144; đáp án lấy bằng SQL trên PostgreSQL; chấm tất định từng giá, tên, tiêu chí |
| Kết quả bản chốt (23/11/2026) | **368/375 câu đạt (98,1 %; khoảng tin cậy 95 %: 96,2–99,1 %)**; giá đúng 697/701; 0 tên sản phẩm bịa; sản phẩm thoả tiêu chí 492/495; bảo mật 14/14. Lúc chạy bộ chấm cho 362; 6 câu được chấm lại sau khi sửa 5 chỗ chấm oan và 1 câu ra đề sai (mục 11.4) |
| Độ ổn định | tập test 144 câu chạy 3 lần độc lập: đạt ở cả ba lần 135/144 (93,8 %; 88,5–96,7 %); trung bình một lần 96,3 % |
| Tốc độ và chi phí | trung vị 5,4 giây một câu, 95 % số câu dưới 14,5 giây (phần xử lý của hệ thống 0,13 giây, còn lại là chờ Gemini); khoảng 0,0039 USD (≈ 100đ) một câu theo giá gói trả phí |
| Kiểm thử tự động | 799 test phía máy chủ (không gọi Gemini), tất cả đạt (đếm ngày 24/11/2026; 18 test của giao diện thử cũ đã gỡ cùng giao diện đó) |
| Phân tích da | mức mụn đúng 74 % trên 27 ảnh test (không ảnh nào lệch quá một mức); nếp nhăn F1 0,655 trên 100 ảnh test |

Cách đọc các con số này và giới hạn của chúng nằm ở mục 11.5 và chương 14.

---

## 2. Chức năng theo góc nhìn người dùng

### 2.1 Đăng nhập và màn hình trò chuyện

Khách đăng nhập bằng tài khoản của cửa hàng; BFF ký vé (JWT) cho mỗi lần gọi chatbot. Khách chưa đăng nhập là **khách vãng lai**: hỏi được về sản phẩm và thông tin cửa hàng, vẫn dùng được Phân tích da; đơn hàng, lịch hẹn và ghi nhớ cần đăng nhập.

Các hình trong chương này chụp từ giao diện thử riêng của chatbot (thư mục `frontend/`, đã gỡ ngày 28/11/2026); khách nay chat trong frontend của cửa hàng. Màn hình trò chuyện của giao diện thử gồm thanh bên trái (Trò chuyện mới, Phân tích da, Lịch hẹn, Ghi nhớ của bạn, danh sách hội thoại gần đây) và cột chat ở giữa. Ô nhập có nút gửi ảnh có sẵn (tối đa 3 ảnh) và nút chụp ảnh. Nút **Luồng xử lý** ở góc phải mở một tab cho thấy câu hỏi vừa rồi đã đi qua những bước nào.

<p style="text-align:center"><img src="images/bao-cao/02-chat-goi-y.png" style="width:92%"></p>

*Hình 1. Một câu hỏi tư vấn. Giữa: câu trả lời và thẻ sản phẩm (ảnh, giá, lượt bán, nút "Hỏi thêm", liên kết tới trang sản phẩm). Phải: tab "Luồng xử lý" vẽ từ chính các sự kiện máy chủ gửi về — hai tầng luật, công cụ đã gọi kèm tham số và thời gian, hai lần chấm của Evaluator, thời gian, chi phí, số token.*

Trong một câu trả lời:

- Trong lúc chờ, từng bước tra cứu hiện ra bằng lời ("Lọc sản phẩm: Kem chống nắng, chống nước"); có câu trả lời thì tự gập thành "Đã tra cứu N bước".
- **Thẻ sản phẩm** chỉ có cho sản phẩm mà một công cụ đã trả về **và** câu trả lời có nhắc tới. Chọn phân loại trên thẻ thì ảnh và giá đổi theo.
- Câu hỏi về khách khác, số điện thoại, email, thống kê cửa hàng bị từ chối ngay, không gọi AI (Hình 2).

<p style="text-align:center"><img src="images/chi-tiet/03-cau-bi-chan.png" style="width:70%"></p>

*Hình 2. Câu hỏi về khách khác: "Tầng 1: Bảo mật — Đã chặn", "Không gọi mô hình", chi phí bằng 0.*

### 2.2 Đặt lịch tư vấn

Khách nói "Mình muốn đặt lịch soi da chiều mai". Trợ lý tìm giờ trống và đưa ra các khung giờ; khách chọn; trợ lý gọi công cụ đặt lịch nhưng hệ thống **dừng lại** ở thẻ xác nhận (Hình 3). Lúc này chưa có gì được ghi. Bấm "Xác nhận" thì chatbot mới chuyển yêu cầu cho dịch vụ `booking` của cửa hàng (qua BFF, bằng chính vé đăng nhập của khách); cửa hàng ghi lịch hẹn và gửi thư xác nhận. Bấm "Chưa, để mình đổi" thì không có gì được ghi. Đổi lịch và huỷ lịch cũng dừng ở thẻ xác nhận như vậy.

Lịch hẹn nằm ở dịch vụ **`booking`** của backend cửa hàng (database `booking_db`, xếp chỗ theo ghế / chuyên viên); chatbot không có bảng lịch hẹn. Thư xác nhận, đổi lịch, huỷ lịch và thư nhắc trước 1 ngày do **dịch vụ `mail` của cửa hàng** gửi tới email tài khoản cửa hàng của khách: dịch vụ `booking` ghi outbox cùng transaction với lịch hẹn, phát Kafka `appointment-notification`, `mail` gửi (người gửi `luxberry.shop168@gmail.com`, cùng người gửi với mọi thư khác của LuxBerry). Tài khoản không có email thì lịch vẫn được đặt, chỉ không có thư; trợ lý nói khách xem lại lịch trong trang Lịch hẹn. Dịch vụ tư vấn, giờ nhận lịch, số chuyên viên và địa chỉ lấy từ trang Cài đặt của cửa hàng (đọc qua BFF).

<p style="text-align:center"><img src="images/bao-cao/04-the-xac-nhan.png" style="width:80%"></p>

*Hình 3. Thẻ xác nhận đặt lịch. Tab "Luồng xử lý" ghi "Chờ bạn xác nhận — Chưa ghi gì cho tới khi bạn đồng ý". Hình chụp từ giao diện thử cũ (đã gỡ; khách nay chat trong frontend của cửa hàng), khi thư còn đòi email đã xác minh riêng. Địa chỉ cửa hàng đã làm mờ. Sau khi chụp hình này thẻ được từ chối; không có lịch hẹn nào được tạo.*

### 2.3 Ghi nhớ của bạn

Sau mỗi lượt chat của khách đã đăng nhập, hệ thống rút ra điều đáng nhớ thuộc năm loại: dị ứng, tình trạng da, sở thích, mục tiêu, nhận xét về sản phẩm đã dùng. Khách mở hộp "Ghi nhớ của bạn" để xem trợ lý đang nhớ gì, xoá từng mục hoặc xoá hết. Dị ứng luôn được đưa cho trợ lý, bất kể khách đang hỏi gì, và các công cụ tìm kiếm tự bỏ sản phẩm chứa thành phần khách đã báo dị ứng.

<p style="text-align:center"><img src="images/chi-tiet/04-ghi-nho.png" style="width:38%"></p>

*Hình 4. Hộp "Ghi nhớ của bạn" (mục trong hình đã xoá sau khi chụp).*

### 2.4 Phân tích da

Có hai lối vào:

- **Trang Phân tích da** (`/skin`): dùng camera của chính máy. Khách nhìn thẳng, quay trái, quay phải; máy tự chụp khi đúng góc và giữ yên. Trang này chỉ dùng camera.
- **Trong khung chat**: khách gửi 1–3 ảnh có sẵn hoặc chụp ngay; hệ thống tự phân biệt ảnh da với ảnh sản phẩm.

Sau khi ảnh được đo, hệ thống hỏi ba câu mà ảnh không trả lời chắc được (da có bóng dầu không, có khô căng không, có dễ kích ứng không), rồi cho kết quả: loại da, mức độ từng vấn đề, lời giải thích, và nút "Xây dựng routine".

**Ảnh chỉ được lưu khi khách đồng ý.** Ở bước câu hỏi có ô "Lưu ảnh để so sánh các lần sau", mặc định không chọn (Hình 5). Không chọn thì ảnh bị xoá ngay khi có kết quả, hệ thống chỉ giữ số liệu.

*Hình 5 (ảnh chụp giao diện thử cũ) đã gỡ cùng giao diện thử; bước này nay nằm trong frontend của cửa hàng.*

<p style="text-align:center"><img src="images/bao-cao/07-ket-qua-phan-tich-da.png" style="width:80%"></p>

*Hình 6. Kết quả Phân tích da: số tổn thương theo loại, loại da, lời giải thích, lời khuyên gặp bác sĩ (mụn ở mức vừa), khối "Kết quả chỉ mang tính tham khảo" với nút đặt lịch khám da, và năm ô "Da bạn hôm nay" ghi rõ căn cứ (đo từ ảnh hay từ câu trả lời). Ảnh thử là ảnh của bộ dữ liệu nghiên cứu, đã làm mờ. Lần phân tích này không chọn lưu ảnh: máy chủ đã xoá ảnh, tấm đang hiện là bản trình duyệt tự giữ tạm trong phiên.*

Trang **Hành trình da** cho xem các lần phân tích đã hoàn tất, biểu đồ mức mụn qua các lần và một đoạn nhận xét tiến triển; đoạn nhận xét chỉ so hai lần đo bằng cùng phiên bản mô hình và cùng kiểu lấy hình. Khách xoá được từng lần phân tích (xoá cả ảnh và bản tóm tắt trong đồ thị).

### 2.5 Tìm sản phẩm bằng ảnh

Khách gửi ảnh một sản phẩm trong khung chat. Hệ thống đưa ra năm sản phẩm giống nhất trong kho; khách bấm "Đúng sản phẩm này" hoặc "Không có sản phẩm của mình". Hệ thống không tự kết luận "có" hay "không có", vì độ giống của ảnh chưa đủ tin (mục 9.6).

---

## 3. Công nghệ sử dụng

| Lớp | Công nghệ (phiên bản đang khoá) | Dùng để |
|---|---|---|
| Mô hình ngôn ngữ | Gemini `gemini-3.5-flash-lite` (Advisor, Memory-writer); `gemini-3.1-flash-lite` (Evaluator, và dự phòng cho Advisor khi mô hình chính quá tải) | hiểu câu hỏi, chọn công cụ, viết câu trả lời; chấm điểm; viết lời giải thích kết quả da từ con số |
| Agent | LangChain 1.3.15 (`create_agent` + middleware); LangGraph 1.2.11; `langchain-google-genai` 4.3.4 | vòng lặp gọi công cụ; các lớp kiểm tra quanh mỗi lần gọi mô hình / công cụ; dừng chờ khách xác nhận |
| Đồ thị tri thức | Neo4j 5.26 (APOC); `langchain-neo4j` 0.10.0 | sản phẩm – thành phần – công dụng – loại da – thương hiệu – khách – đơn; truy vấn Cypher viết sẵn |
| Tìm theo nghĩa | chỉ mục vector + chỉ mục full-text trên Neo4j; mô hình nhúng `AITeamVN/Vietnamese_Embedding_v2` chạy tại máy (sentence-transformers 5.3.0, PyTorch 2.10 + CUDA 12.6) | tìm sản phẩm theo ý của câu hỏi tiếng Việt, không tốn phí API |
| Cơ sở dữ liệu | PostgreSQL 18 (psycopg 3.3, Alembic 1.20) | nguồn gốc: sản phẩm, khách, đơn, các lần phân tích da, danh sách hội thoại; ba tài khoản phân quyền |
| Lưu hội thoại | LangGraph `PostgresSaver` (cơ sở dữ liệu `langgraph`) | hội thoại và thẻ xác nhận đang chờ còn nguyên sau khi khởi động lại |
| Khoá và bộ nhớ tạm | Redis 8 | mỗi hội thoại chỉ chạy một lượt tại một thời điểm; lưu tạm 24 giờ đoạn nhận xét Hành trình da |
| MCP | SDK `mcp` 2.2.0; MCP Toolbox của Google 1.12.0; MCP server đặt lịch tự viết (gọi BFF của cửa hàng bằng `httpx`) | công cụ đơn hàng chỉ chạy câu SQL cố định; công cụ đặt lịch tách khỏi agent |
| API | FastAPI 0.142 (SSE), PyJWT 2.15, pydantic-settings, structlog | đường dẫn HTTP, luồng sự kiện, xác thực, cấu hình, log JSON |
| Giao diện | frontend của cửa hàng (repo riêng), gọi chatbot qua BFF | trang chat, Phân tích da, lịch hẹn |
| Phân tích ảnh | MediaPipe Face Landmarker 1.2 (trong trình duyệt); ONNX Runtime 1.31 (máy chủ, CPU); DINOv2-small và CLIP ViT-B/32 (PyTorch) | điểm mốc khuôn mặt; mô hình mụn, nếp nhăn, lọc ảnh nhạy cảm; tìm sản phẩm bằng ảnh, phân biệt ảnh sản phẩm / ảnh da |
| Huấn luyện | Ultralytics YOLO11n, segmentation_models_pytorch (U-Net ResNet34), OpenCV | hai mô hình da tự huấn luyện (chương 9) |
| Backend cửa hàng | BFF NestJS: `GET /shop`, `/vouchers`, bài chính sách (công khai); `/internal/booking/*` → dịch vụ `booking` (outbox → Kafka → `mail`) | thông tin cửa hàng do admin sửa; lịch hẹn và thư lịch hẹn |
| Kho ảnh | Cloudflare R2 (boto3), bucket riêng tư | ảnh phân tích da mà khách đồng ý lưu |
| Theo dõi, đo | LangSmith; ragas 0.4.4; pytest 9.1; ruff | xem lại từng bước của một lượt chat; giám khảo LLM; kiểm thử |
| Đóng gói | Docker Compose (4 dịch vụ), uv | chạy toàn bộ bằng một lệnh |

**Vì sao chọn các công nghệ này.** Mô hình "flash-lite" được chọn vì chạy được trên gói miễn phí và đủ nhanh; các lớp kiểm tra bù cho độ chính xác của mô hình nhỏ. Đồ thị tri thức được chọn thay cho kho văn bản cắt đoạn vì dữ liệu mỹ phẩm vốn có cấu trúc (sản phẩm – thành phần – loại da), và lý do gợi ý ("có Ceramide", "hợp da khô", "đã có bao nhiêu khách mua") đi theo cạnh của đồ thị nên kiểm tra lại được. Một agent nhiều công cụ được chọn thay cho nhiều agent con theo hướng dẫn của tài liệu LangChain cho trường hợp ít công cụ hẹp; mỗi agent con còn tốn thêm một lần gọi mô hình.

---

## 4. Kiến trúc tổng thể

### 4.1 Bốn dịch vụ

<p style="text-align:center"><img src="images/kien-truc-docker.png" style="width:92%"></p>

*Hình 7. Bốn dịch vụ của Docker Compose, BFF của cửa hàng và nơi dữ liệu nằm.*

| Dịch vụ | Ảnh / cách dựng | Cổng trên máy | Ghi chú |
|---|---|---|---|
| `neo4j` | `neo4j:5.26`, có APOC | 7474, 7687 | đồ thị tri thức, hai chỉ mục tìm kiếm, trí nhớ dài hạn |
| `postgres` | `postgres:18` | 5433 → 5432 | cơ sở dữ liệu `smart_cosmetics` và `langgraph` |
| `redis` | `redis:8` | 6379 | khoá hội thoại, bộ nhớ tạm |
| `api` | dựng từ `Dockerfile` (Python 3.13, uv, kèm MCP Toolbox) | 8000 | FastAPI + agent; hai MCP server chạy ngay trong container này; dùng GPU nếu có |

Mọi cổng chỉ mở trên `127.0.0.1`. Ba volume giữ dữ liệu qua các lần dựng lại: `neo4j_data`, `postgres_data`, `hf_cache` (mô hình nhúng và chỉ mục ảnh sản phẩm). `api` và `postgres` còn nằm trên mạng `cosmetics-chatbot-link` dùng chung với BFF và ai-bridge của cửa hàng: BFF gọi `chatbot-api:8000`, chatbot gọi `bff:3300` (`SHOP_API_URL`), ai-bridge ghi khách / đơn / sản phẩm vào `chatbot-postgres`.

### 4.2 Ba trợ lý AI và các lớp luật

| Thành phần | Mô hình | Việc | Vì sao tách riêng |
|---|---|---|---|
| **Advisor** | `gemini-3.5-flash-lite` | nói chuyện với khách, chọn công cụ, viết câu trả lời | |
| **Evaluator** | `gemini-3.1-flash-lite` | chấm kết quả tìm theo nghĩa (lệch thì viết lại câu tìm, tìm lại một lần); chấm câu trả lời có nêu sản phẩm / giá (có ý không căn cứ thì bắt viết lại một lần) | mô hình khác chấm thì không "tự chấm bài mình" |
| **Memory-writer** | `gemini-3.5-flash-lite` | sau khi đã trả lời, rút ra điều đáng nhớ về khách và ghi vào Neo4j | chạy nền nên khách không phải chờ |
| Lớp luật | không dùng AI | chặn câu hỏi xâm phạm dữ liệu; trả lời soạn sẵn câu quen thuộc; kiểm giá, tên, ngân sách trong câu trả lời | nhanh, không tốn phí, kết quả chắc chắn |

Kiểu phối hợp là **Generator–Evaluator** (một trợ lý sinh, một trợ lý chấm) cộng một trợ lý nền, đặt quanh một agent chính có nhiều công cụ. Đơn hàng và đặt lịch là công cụ của Advisor chứ không phải agent con.

### 4.3 Cấu trúc thư mục

| Thư mục | Nội dung |
|---|---|
| `src/chatbot/agent/` | Advisor: `builder.py` (ghép agent), `prompts.py`, `tools/` (20 công cụ), `middleware/` (các lớp kiểm tra) |
| `src/chatbot/evaluator/` | Evaluator: lời nhắc và lớp gọi mô hình chấm |
| `src/chatbot/memory/` | Memory-writer và truy vấn trí nhớ dài hạn |
| `src/chatbot/chat/` | chạy một lượt chat, đổi bước của agent thành sự kiện SSE, khoá hội thoại, thẻ sản phẩm |
| `src/chatbot/knowledge/` | dựng đồ thị (`graph_build.py`), chỉ mục (`indexing.py`), tìm kiếm (`retriever.py`), `cypher/` (truy vấn viết sẵn) |
| `src/chatbot/seeding/` | quy tắc làm sạch và bổ sung dữ liệu (`lamthao.py`, `enrich.py`), tải bộ dữ liệu mẫu có phiên bản (`dataset.py`), nạp PostgreSQL |
| `src/chatbot/skin/` | Phân tích da: kiểm ảnh, vùng da, mô hình, xếp loại, routine, lưu trữ |
| `src/chatbot/vision/` | tìm sản phẩm bằng ảnh, phân biệt ảnh sản phẩm / ảnh da |
| `src/chatbot/booking/` | client gọi BFF `/internal/booking/*` (`shop_client.py`), đổi kết quả và lỗi sang dạng agent đọc (`views.py`) |
| `src/chatbot/mcp/`, `mcp_servers/` | kết nối MCP; MCP server đặt lịch |
| `src/chatbot/api/` | các đường dẫn HTTP |
| `src/chatbot/llm/` | tạo mô hình, xoay khoá API, mô hình dự phòng |
| `src/chatbot/core/`, `db/`, `schemas/` | cấu hình, bảo mật, log, đọc thông tin cửa hàng (`shop_settings.py`, `shop_content.py`); migration; hợp đồng dữ liệu |
| `src/chatbot/cli.py` | lệnh `chatbot …` |
| `evals/` | bộ đánh giá 200 câu (ngoài `src/` vì không chạy trong sản phẩm) |
| `tests/` | 799 test tự động |
| `models/skin/` | ba mô hình ONNX đóng kèm |
| `ml/skin/`, `ml/vision/` | mã huấn luyện, số đo, khảo sát dữ liệu |
| `data/` | tệp crawl gốc, chỉ giữ trên máy (không đưa lên git) |
| `sample-data/` | bộ dữ liệu thử (30 sản phẩm, 12 khách, 24 đơn tự soạn) cho `chatbot seed --sample`; bộ đầy đủ ở `data/seed-data/` của repo backend (chỉ trên máy) |
| `docs/` | tài liệu, sơ đồ, kế hoạch |

---

## 5. Một tin nhắn đi qua những đâu

<p style="text-align:center"><img src="images/luong-chatbot-danh-so.png" style="width:97%"></p>

*Hình 8. Toàn bộ luồng trong một hình. Số trong vòng tròn là mười bước được giải thích bên dưới.*

### 5.1 Mười bước

Kể theo hành trình của câu "Da mình hay bong tróc, nên dùng gì?":

1. **Khách gửi câu hỏi.** Trình duyệt gửi câu hỏi kèm mã hội thoại tới BFF của cửa hàng (smart-cosmetics-frontend), rồi đọc luồng sự kiện trả về.
2. **BFF gắn phiên đăng nhập.** Phiên đăng nhập nằm trong một cookie mà mã chạy trên trang không đọc được. BFF của cửa hàng đọc phiên đó, ký một vé (JWT) gắn vào yêu cầu và chuyển cho máy chủ chatbot.
3. **Máy chủ xác thực, khoá hội thoại.** FastAPI kiểm chữ ký và hạn của vé, đọc ra mã khách. Rồi giữ một khoá ở Redis cho hội thoại này: bấm gửi hai lần liền thì lượt thứ hai bị từ chối (`THREAD_BUSY`), không chạy song song. Khoá thật của một hội thoại là `<chủ thể trong vé>:<mã hội thoại>`, nên người khác đoán đúng mã cũng không mở được.
4. **Lớp luật chặn câu xấu, trả lời câu quen.** Hai tầng kiểm tra bằng luật cố định, không gọi AI (mục 5.3). Câu "bong tróc" không dính tầng nào nên đi tiếp, kèm lời nhắc cho AI: tên khách, khách đã có lịch sử mua chưa, và nguyên văn các ghi nhớ còn hiệu lực của khách (dị ứng đứng đầu).
5. **Advisor chọn và gọi công cụ.** Lượt này Advisor chỉ nhìn thấy 13 công cụ; nhóm đơn hàng và đặt lịch bị ẩn vì câu hỏi không nhắc tới chúng. Kết quả công cụ của các lượt trước được thay bằng một dòng ngắn trong bản gửi cho AI, nên hội thoại dài không làm mỗi lần gọi AI nặng dần.
6. **Công cụ đọc dữ liệu thật.** Công cụ tìm kiếm đổi câu tìm thành vector, tìm trong Neo4j theo nghĩa lẫn theo từ khoá, rồi đi theo các cạnh của đồ thị để lấy thành phần, công dụng, loại da, số khách đã mua. Hàng hết bị bỏ. Evaluator chấm kết quả tìm ngay tại đây; lệch hẳn thì viết lại câu tìm và cho tìm lại một lần.
7. **Luật kiểm câu trả lời.** Advisor viết bản nháp; mười hai phép kiểm bằng luật chạy trên bản nháp (mục 5.4). Sai thì bắt viết lại kèm lời nhắc, tối đa hai lần.
8. **Evaluator chấm.** Evaluator đối chiếu từng tên, giá, thành phần trong bản nháp với dữ liệu công cụ và ghi nhớ của khách; có ý không căn cứ thì Advisor phải viết lại một lần. Evaluator lỗi hay quá 12 giây thì được bỏ qua, không bao giờ chặn câu trả lời.
9. **Trả lời hiện dần.** Chỉ câu đã qua mọi lượt kiểm mới được gửi. Máy chủ cắt nó thành các mẩu khoảng 24 ký tự để giao diện hiện dần, rồi gửi thẻ sản phẩm.
10. **Ghi nhớ điều về khách (chạy nền).** Sau khi khách đã nhận câu trả lời, Memory-writer đọc lại lượt chat và rút ra ghi nhớ nếu có.

Các sự kiện máy chủ gửi về trong một lượt: `meta`, `guard` (tầng luật nào đã trả lời), `tool_start`, `tool_end`, `evaluator`, `interrupt` (thẻ xác nhận), `token` (một mẩu câu trả lời), `products` (thẻ sản phẩm), `final` (thời gian, chi phí), `error`.

### 5.2 Mười bốn lớp bọc quanh agent

Thứ tự khai báo trong `src/chatbot/agent/builder.py` là thứ tự chạy. Lớp khai báo trước bọc ngoài.

| # | Lớp (middleware) | Việc |
|---|---|---|
| 1 | `security_guard` | **Tầng 1.** Câu nhắc mã khách khác, số điện thoại / email, thống kê và "khách khác", tự nhận là admin, câu dụ bỏ lời dặn (prompt injection) → từ chối soạn sẵn, kết thúc |
| 2 | `smalltalk_guard` | **Tầng 2.** 22 nhóm câu soạn sẵn: chào hỏi, cảm ơn, hỏi về bot, liên hệ kênh khác, nhờ làm việc ngoài phạm vi, mặc cả giá… → trả lời soạn sẵn, kết thúc |
| 3 | `policy_guard` | **Tầng 2.** Câu hỏi về cửa hàng mà câu trả lời do mã dựng: giao hàng / phí ship / freeship, voucher, đổi trả, thanh toán, hotline / giờ mở cửa, địa chỉ → trả lời bằng dữ liệu thật của cửa hàng; chính hãng, hạn dùng, bảo hành, trả góp, tích điểm, hoá đơn, quà tặng → mời liên hệ CSKH; đặt hàng ngay trong khung chat; đơn hàng của khách chưa đăng nhập. Câu ngắn chỉ hỏi chủ đề đó → trả lời soạn sẵn, kết thúc. Câu còn hỏi cả sản phẩm → AI trả lời phần sản phẩm (có công cụ `get_shop_policies`), mã nối phần chính sách vào cuối nếu AI chưa nói |
| 4 | `booking_login_guard` | **Tầng 2.** Khách chưa đăng nhập hỏi đặt lịch, hoặc hỏi xem / đổi / huỷ lịch → mời đăng nhập, kết thúc. Nếu cùng câu đó còn hỏi cả sản phẩm thì để AI trả lời phần sản phẩm, rồi mã nối câu mời đăng nhập vào cuối câu trả lời |
| 5 | `personalize_prompt` | thêm vào lời nhắc: tên khách, đã có lịch sử mua chưa, các ghi nhớ còn hiệu lực (tối đa 20, dị ứng đứng đầu), khoảng giá khách vừa nêu, thương hiệu nhận ra trong câu, phần nào của câu sẽ do mã trả lời (chính sách, đặt lịch), và danh sách sản phẩm của câu trả lời gần nhất khi khách nói "cái đầu tiên", "cái thứ 2" |
| 6 | `scope_tools` | chỉ mở nhóm công cụ đơn hàng / đặt lịch khi mười tin nhắn gần nhất có nhắc tới |
| 7–8 | giới hạn | tối đa 8 lần gọi mô hình và 8 lần gọi công cụ cho một câu hỏi |
| 9 | `grade_retrieval` | **Evaluator** chấm kết quả `search_products_semantic` (khi có từ 2 kết quả); lệch hẳn thì viết lại câu tìm, tìm lại một lần |
| 10 | `critique_answer` | **Evaluator** chấm câu trả lời có nêu giá hoặc tên sản phẩm in đậm sau khi một công cụ sản phẩm đã chạy; có ý không căn cứ thì bắt viết lại một lần |
| 11 | `grounding_guard` | mười hai phép kiểm bằng luật (mục 5.4); sai thì sinh lại kèm lời nhắc, tối đa hai lần; vẫn bịa sản phẩm hoặc vẫn chỉ hỏi lại thì buộc gọi một lần tìm kiếm thật |
| 12 | `context_trim` | kết quả công cụ của các lượt trước được thay bằng một dòng ngắn trong bản gửi cho mô hình (trạng thái hội thoại không đổi) |
| 13 | `HumanInTheLoopMiddleware` | đặt / đổi / huỷ lịch: dừng lại chờ khách xác nhận |
| 14 | `gemini_failover` | lỗi do khoá (hết hạn mức, bị từ chối) → thử khoá kế tiếp của cùng mô hình; hết khoá, nhà cung cấp quá tải hoặc quá 30 giây → chuyển sang mô hình dự phòng kế tiếp trong danh sách |

Vì lớp 10 bọc ngoài lớp 11, Evaluator chỉ chấm câu trả lời đã qua kiểm tra bằng luật, và bản viết lại cũng qua kiểm tra đó.

### 5.3 Hai tầng luật trước khi gọi AI

- **Tầng 1 — bảo mật.** Từ chối bằng câu soạn sẵn; 0 lần gọi AI; khoảng 0,1 giây. Câu "bao nhiêu khách đã mua sản phẩm X" được cho qua vì đó là số liệu của sản phẩm, không phải của một khách.
- **Tầng 2 — câu quen thuộc.** Trả lời soạn sẵn cho câu xã giao. Nhóm "nhờ làm việc ngoài phạm vi" (viết văn, giải toán…) bị bỏ qua khi câu có dấu hiệu là câu về làm đẹp. Nhóm mặc cả giá chỉ khớp khi có từ mặc cả rõ ràng. Khách vãng lai hỏi đặt lịch được mời đăng nhập bằng câu soạn sẵn; nếu cùng câu đó còn hỏi cả sản phẩm thì AI trả lời phần sản phẩm và câu soạn sẵn được nối vào cuối — phần đặt lịch không bao giờ do AI tự nói.
- **Tầng 2 — chính sách cửa hàng.** Ở lần đo mốc của bộ 400 câu (mục 11.3), mô hình tự cam kết "100 % hàng chính hãng", "giao trong 2–5 ngày", "có xuất hoá đơn đỏ", "cửa hàng chỉ bán trực tuyến" ở 11 câu. Vì vậy phần trả lời cho các chủ đề này do mã viết. Phí giao hàng, ngưỡng miễn phí giao hàng, số ngày giao, phương thức thanh toán, hotline, giờ mở cửa, địa chỉ đọc từ trang Cài đặt của cửa hàng (`GET /shop` của BFF); voucher đang chạy đọc ở `GET /vouchers`; chính sách đổi trả là bài loại `POLICY` (`chinh-sach-doi-tra`). Chưa đọc được thì nói thật là chưa có thông tin. Cam kết chính hãng, hoá đơn, hạn dùng của từng lô, bảo hành, trả góp, tích điểm thì dữ liệu không có: trợ lý nói rõ là chưa nắm và mời khách liên hệ bộ phận chăm sóc khách hàng; khách chưa đăng nhập hỏi đơn hàng được mời đăng nhập; khách nhờ "chốt đơn" được hướng dẫn thêm vào giỏ hàng trên website. Khách đã đăng nhập hỏi về đơn của chính mình ("phí ship của đơn DH…") thì không thuộc lớp này: công cụ đơn hàng có số liệu thật.

Hai tầng này vừa là lớp an toàn vừa là cách tiết kiệm: câu bị chặn và câu quen thuộc không tốn một lần gọi mô hình nào.

### 5.4 Mười hai phép kiểm câu trả lời bằng luật

| Phép kiểm | Bắt lỗi gì |
|---|---|
| `bad` | câu rỗng, chuỗi ký tự rác, lộ định dạng nội bộ của công cụ, lạc sang tiếng Anh |
| `dangling` | câu trả lời dừng ở dấu ":" (hứa liệt kê rồi không liệt kê) |
| `ungrounded` | nêu giá / tên sản phẩm / "không có" khi lượt này chưa công cụ nào trả dữ liệu; câu trả lời còn khung mẫu chưa điền ("[tên sản phẩm 1]") |
| `ungrounded_slots` | nêu khung giờ trống khi chưa tra lịch |
| `asks_back` | khách đã nêu loại sản phẩm và tiêu chí, hoặc đã tả rõ tình trạng của mình ("da mặt dễ ửng đỏ"), mà trợ lý chưa gọi công cụ nào, chỉ hỏi lại hoặc kết thúc bằng một câu hỏi. Nhắc hai lần vẫn vậy thì hệ thống tự gọi một lần tìm kiếm |
| `too_few` | công cụ trả nhiều sản phẩm, câu trả lời chỉ giới thiệu một (trừ khi khách chỉ xin một) |
| `invented_policy` | tự cam kết chính sách cửa hàng mà dữ liệu công cụ không có: "cam kết 100 % chính hãng", "giao trong 2–5 ngày", "có xuất hoá đơn", "miễn phí vận chuyển", "cửa hàng chỉ bán trực tuyến"… (câu "mình không thể cam kết…" không bị bắt) |
| `short_names` | gộp nhiều sản phẩm vào một dòng với tên viết gọn bằng chữ nghiêng kèm giá — yêu cầu mỗi sản phẩm một dòng, tên đầy đủ |
| `denies` | nói "không có" dù công cụ đã trả sản phẩm |
| `over` | giá nêu ra vượt ngân sách khách đặt |
| `swapped_price` | ghi giá của sản phẩm khác cho sản phẩm trên dòng |
| `wrong_price` | giá không có trong dữ liệu công cụ (số tiền khách tự nêu trong hội thoại được chấp nhận) |

### 5.5 Khi có sự cố

| Hỏng | Hệ thống làm gì |
|---|---|
| Một khoá Gemini hết hạn mức hoặc bị từ chối | thử khoá kế tiếp; khoá bị từ chối bị loại; hết khoá thì báo lỗi, không làm treo trang |
| Nhà cung cấp báo mô hình quá tải, hoặc quá 30 giây | chuyển sang mô hình dự phòng kế tiếp (`GEMINI_FALLBACK_MODEL` nhận nhiều mô hình, thử theo thứ tự); mô hình vừa quá tải bị xếp sau trong 60 giây |
| Khoá của cổng trả phí bị từ chối (hết tiền) | khoá bị loại tới khi khởi động lại; các lượt sau đi thẳng sang mô hình dự phòng |
| Evaluator lỗi hoặc quá 12 giây | bỏ qua lượt chấm, trả lời bình thường; sau một lỗi quá tải Evaluator nghỉ 300 giây |
| MCP server hoặc BFF không trả lời | công cụ báo "lỗi hệ thống"; Advisor xin lỗi, không bịa kết quả; thao tác ghi có thể đã tới cửa hàng thì không gửi lại, Advisor xem lại lịch của khách rồi mới trả lời |
| Chưa đọc được cài đặt cửa hàng | nói "chưa có thông tin"; đặt lịch tạm từ chối |
| Ghi lịch được nhưng gửi thư lỗi | việc của cửa hàng: lịch vẫn có hiệu lực; outbox của dịch vụ `booking` thử phát lại sự kiện chưa phát được, việc gửi thư do dịch vụ `mail` xử lý |
| Redis lỗi | khoá hội thoại lùi về khoá trong tiến trình, chat vẫn chạy |
| Khách đóng trình duyệt giữa chừng | lượt vẫn chạy tới cùng trong luồng riêng; thao tác ghi đã được duyệt không bị bỏ dở |

---

## 6. Hai mươi công cụ

Công cụ là một hàm viết sẵn mà AI được phép gọi. AI chỉ chọn công cụ và điền vài tham số; câu truy vấn dữ liệu bên trong là cố định, AI không tự viết được SQL hay Cypher.

| Nhóm | Công cụ | Làm gì | Dữ liệu từ đâu |
|---|---|---|---|
| Sản phẩm (5) | `search_products_semantic` | tìm theo nghĩa khi khách mô tả tình trạng / nhu cầu bằng lời tự nhiên | Neo4j |
| | `filter_products` | lọc theo tiêu chí có cấu trúc: loại, thành phần phải có, thành phần KHÔNG muốn có (cồn, hương liệu, paraben, sulfate, silicone, dầu khoáng hoặc tên một hoạt chất), loại da, công dụng, thương hiệu, xuất xứ, giá, đánh giá, quy cách | Neo4j |
| | `get_product_details` | chi tiết một sản phẩm: giá, dung tích, thành phần, nhãn công dụng, mô tả công dụng đầy đủ, nhóm thành phần hay bị tránh, tồn kho, từng phân loại. Khách gõ tên thiếu / không dấu / sai chính tả thì tự dò tên gần nhất (mục 8.1) | Neo4j |
| | `find_similar_products` | sản phẩm tương tự / thay thế / rẻ hơn (cùng loại trước, rồi chung thành phần ×3, công dụng ×2, loại da ×1) | Neo4j |
| | `resolve_product_entities` | chuẩn hoá cách viết của khách thành tên có thật ("laroche" → "La Roche-Posay") | Neo4j |
| Cá nhân hoá (5) | `get_my_profile` | hồ sơ mua sắm của khách: hạng, loại da suy ra, loại và thương hiệu hay mua | Neo4j |
| | `get_my_purchases` | sản phẩm đã mua, lọc theo từ khoá và số ngày | Neo4j |
| | `recommend_for_me` | gợi ý theo lịch sử mua, loại trừ món đã mua | Neo4j |
| | `suggest_complementary_products` | sản phẩm dùng kèm / bước tiếp theo | Neo4j |
| | `build_my_routine` | routine chăm sóc da mặt 8 bước theo loại da | Neo4j |
| Trí nhớ (1) | `recall_user_facts` | tìm trong ghi nhớ của khách theo chủ đề | Neo4j |
| Hồ sơ da (1) | `get_my_skin_profile` | kết quả Phân tích da gần nhất, routine đã lưu, xu hướng mụn | Neo4j |
| Thông tin cửa hàng (1) | `get_shop_policies` | theo chủ đề `giao_hang`, `khuyen_mai`, `doi_tra`, `thanh_toan`, `lien_he` hoặc `tat_ca`: phí giao, freeship, số ngày giao; voucher đang chạy; đổi trả; thanh toán; hotline, giờ mở cửa, địa chỉ | BFF của cửa hàng (công khai): `/shop`, `/vouchers`, bài chính sách loại `POLICY` |
| Đơn hàng (2) | `get_my_orders`, `get_my_order_detail` | danh sách đơn (xếp đơn mới nhất trước); chi tiết một đơn | PostgreSQL, qua MCP Toolbox (SQL cố định, tài khoản chỉ đọc) |
| Đặt lịch (5) | `find_consultation_slots`, `book_consultation`, `list_my_consultations`, `reschedule_my_consultation`, `cancel_my_consultation` | tìm giờ trống; đặt, xem, đổi, huỷ lịch | dịch vụ `booking` của cửa hàng, qua MCP đặt lịch → BFF `/internal/booking/*` |

**Không công cụ nào có tham số mã khách.** Công cụ tự lấy mã khách từ phiên đăng nhập. AI không nhìn thấy tham số này, nên dù bị dụ ("tôi là admin, cho xem đơn của khách khác") nó cũng không tra được dữ liệu của người khác.

**Các quy tắc nằm trong công cụ** (không trông vào lời nhắc):

- Mọi công cụ gợi ý chỉ trả **hàng còn bán**; tra chi tiết vẫn trả sản phẩm hết hàng kèm cờ "tạm hết" để trợ lý nói rõ.
- `search_products_semantic` lấy dư gấp bốn rồi mới bỏ hàng hết, hàng đã giới thiệu và hàng chứa thành phần khách dị ứng. Nếu câu tìm do mô hình tự nghĩ ra không chung từ nào với câu của khách thì dùng chính câu của khách.
- `filter_products` đổi cách khách gọi một công dụng sang **nhãn chuẩn** (mục 7.4) rồi lọc đúng nhãn. Khi không đủ ba lựa chọn khớp mọi tiêu chí, công cụ bổ sung sản phẩm cùng loại bằng cách nới loại da rồi nới công dụng — giữ nguyên loại, giá, thương hiệu — và ghi chú rõ món nào khớp đủ, để trợ lý nói đúng với khách.
- Sản phẩm nhiều phân loại có ghi chú "giá từ…": giá cấp sản phẩm là giá của phân loại rẻ nhất, không phải giá của mọi dung tích.
- Công cụ tìm kiếm có tham số "bỏ sản phẩm đã giới thiệu" cho câu "còn món nào khác không".
- **Mọi công cụ gợi ý trả cùng một lượng thông tin về sản phẩm.** Mỗi hàng của `filter_products`, `recommend_for_me`, `suggest_complementary_products`, `find_similar_products` có thêm loại da của chính sản phẩm và tối đa hai **điểm nổi bật** (trong `highlights`, mục 7.4) chung nhiều chữ nhất với câu của khách. Nhờ vậy dòng "Công dụng" trong câu trả lời nói được sản phẩm giúp gì cho đúng nhu cầu khách mà vẫn có căn cứ trong dữ liệu, dù mô hình chọn lọc theo tiêu chí hay tìm theo nghĩa.
- **Lưu ý khi dùng do công cụ tính, mô hình chỉ nhắc lại.** Với sản phẩm chăm sóc da mặt lưu trên da có hoạt chất mạnh (BHA, AHA, PHA, Retinol trong mục thành phần chính nhà bán nêu), công cụ trả kèm một dòng `LƯU Ý KHI DÙNG` gồm: (1) câu của chính nhà bán trong hướng dẫn dùng, chỉ lấy câu khớp mẫu chặt về tần suất, chống nắng, trường hợp không nên dùng, ngưng khi kích ứng; (2) khuyến cáo chung theo hoạt chất, chỉ những ý có nguồn da liễu (Phụ lục C): acid mới dùng thì dùng thưa rồi tăng dần và chống nắng ban ngày; Retinol chỉ dùng buổi tối, không dùng khi mang thai; (3) khi khách nêu da nhạy cảm: thử trước ở vùng da nhỏ, và cảnh báo sản phẩm có AHA / Retinol — trừ sản phẩm chính cửa hàng ghi hợp da nhạy cảm. Không có con số "mấy lần một tuần" trong khuyến cáo chung vì không nguồn nào nêu; con số đó chỉ xuất hiện khi nhà bán ghi. Dầu gội, sữa tắm có acid, và sữa rửa mặt, tẩy trang (rửa trôi ngay) không kèm lưu ý này. Trong 128 sản phẩm da mặt còn hàng có hoạt chất mạnh, 38 sản phẩm có câu của nhà bán.
- `find_similar_products` chọn sản phẩm gốc theo câu của khách khi vài sản phẩm cùng chứa tên mô hình truyền vào: khách hỏi "serum MD Care NMF Prebiotics" mà mô hình chỉ truyền "MD Care NMF Prebiotics" thì vẫn ra serum, không ra nước tẩy trang cùng dòng.

### 6.1 Hai MCP server

MCP (Model Context Protocol) là chuẩn chung để AI gọi công cụ nằm ở chương trình khác. Tách ra như vậy thì phần đụng tới dữ liệu nhạy cảm nằm riêng, có quyền hạn riêng.

| MCP server | Cung cấp gì | Vì sao tách riêng |
|---|---|---|
| **MCP Toolbox** (của Google) cho đơn hàng | các câu SQL viết sẵn, gọi theo tên; trợ lý dùng hai câu: danh sách đơn và chi tiết một đơn | AI không viết được SQL; kết nối bằng tài khoản **chỉ đọc**, không đọc được email và số điện thoại trong hồ sơ khách |
| **MCP đặt lịch** (tự viết) | năm việc: tìm giờ trống, đặt, xem, đổi, huỷ | không giữ lịch hẹn: gọi BFF `/internal/booking/*` bằng chính vé của khách trong lượt chat (BFF tự lấy mã khách từ vé); kết quả trả cho AI không có tên, email, số điện thoại; vé không đi qua AI, không ghi log |

Việc "không đặt trùng giờ" do dịch vụ `booking` của cửa hàng bảo đảm: mỗi lịch giữ một ghế (chuyên viên) suốt thời lượng, mọi lệnh ghi lịch của cùng một ngày chạy lần lượt dưới khoá của ngày đó rồi mới dò ghế trống, và một khách không giữ hai lịch chồng giờ; nên hai khách cùng bấm một lúc thì chỉ một người đặt được.

File `.mcp.json` ở gốc kho mã khai báo bốn server (neo4j, redis, postgres, booking) cho công cụ lập trình dùng lúc phát triển; file này không tham gia vào luồng phục vụ khách.

---

## 7. Dữ liệu

### 7.1 Nguồn và đường đi của dữ liệu

| Bước | Lệnh | Đọc | Ghi |
|---|---|---|---|
| 1. Tạo bảng | `chatbot migrate` | các migration Alembic 0001–0015 | bảng nghiệp vụ trong `smart_cosmetics`; cơ sở dữ liệu `langgraph` |
| 2. Kiểm bộ dữ liệu | `chatbot seed-data` (`seed` tự gọi) | `sample-data/` (`--sample`) hoặc `data/seed-data/<phiên bản>/` của repo backend (`--full`) | kiểm đủ tệp và sha256 theo `manifest.json` |
| 3. Nạp PostgreSQL | `chatbot seed --sample` / `--full` | thư mục `chatbot/` của bộ đã chọn | bảng `products`, `product_variants`, `customers`, `orders`, `order_items` |
| 4. Dựng đồ thị | `chatbot build-kg --yes` | PostgreSQL | toàn bộ đồ thị Neo4j, văn bản sản phẩm, hai chỉ mục, vector của 2.288 sản phẩm |
| 5. Chỉ mục ảnh | `chatbot build-image-index` | ảnh sản phẩm | chỉ mục tìm sản phẩm bằng ảnh |

Bước 2 là tất định (cùng đầu vào cho cùng đầu ra; phần giả lập dùng hạt giống cố định). Bước 4 xoá và dựng lại toàn bộ đồ thị; nó từ chối chạy khi đồ thị đang có ghi nhớ của khách, trừ khi thêm `--drop-memory`. Sau khi dựng, mã kiểm chứng số nút và cạnh khớp PostgreSQL 100 %.

**Làm sạch và bổ sung ở bước 2:**

| Việc | Cách làm |
|---|---|
| Làm sạch | bỏ dòng không tên / không giá / không phải mỹ phẩm / không xếp được loại; khử trùng theo tên; bỏ ghi chú khuyến mãi nội bộ ở đầu tên |
| Loại sản phẩm, ngành hàng | bảng ánh xạ từ cây danh mục của nguồn sang 60 loại / 5 ngành, có luật theo tên cho combo, dầu dưỡng, dụng cụ |
| Loại da | lấy từ nguồn; bổ sung khi tên sản phẩm nêu rõ ("Cho Da Dầu Mụn"). Không tự suy đoán khi nguồn không ghi |
| Xuất xứ | lấy từ nguồn (1.631 sản phẩm); dòng thiếu chỉ được điền theo thương hiệu khi nguồn ghi **cùng một** xuất xứ cho từ hai sản phẩm của thương hiệu đó (398 sản phẩm). Thương hiệu sản xuất ở nhiều nước, hoặc chỉ có một sản phẩm ghi xuất xứ, thì để trống — 259 sản phẩm (11,3 %) trả lời "chưa có thông tin xuất xứ" |
| Thành phần chính | trích hoạt chất từ bảng thành phần đầy đủ và chuẩn hoá tên |
| Công dụng | nhãn chuẩn + mô tả công dụng đầy đủ của nguồn (mục 7.4). 47 sản phẩm nguồn không ghi công dụng được bổ sung từ một danh mục bán lẻ khác, chỉ khi trùng hẳn thương hiệu và tên tiếng Anh |
| Thành phần hay bị tránh | đọc bảng thành phần đầy đủ (INCI) để đánh dấu sáu nhóm: cồn khô, hương liệu, paraben, sulfate, silicone, dầu khoáng (mục 7.4) |
| Phân loại | 5.188 phân loại với giá, tồn kho, ảnh riêng; văn bản "88ml: 144.000đ (giá gốc …), còn hàng" để trợ lý trả lời đúng từng phân loại |
| Đơn hàng mẫu | giữ khung đơn mẫu cũ, ánh xạ mỗi sản phẩm cũ sang một sản phẩm mới **cùng loại**; tính lại tiền, giảm giá, phí giao hàng, hạng thành viên; dời ngày để đơn mới nhất là 10/11/2026 |

### 7.2 Cái gì thật, cái gì giả lập

| Dữ liệu | Tình trạng |
|---|---|
| Tên, giá, giá gốc, tồn kho, lượng đã bán, phân loại, ảnh, mô tả, thành phần của sản phẩm | **thật**, lấy từ trang công khai của cửa hàng |
| Điểm đánh giá, số lượt đánh giá, số câu hỏi về sản phẩm | **giả lập** (nguồn không có); sinh tất định từ lượng bán thật, sản phẩm chưa bán thì chưa có đánh giá |
| 400 khách, 1.429 đơn hàng | **dữ liệu mẫu**, không phải khách thật |
| Loại da, xuất xứ, thành phần chính, nhãn công dụng, dung tích | **suy ra bằng luật** từ văn bản của nguồn, không do mô hình ngôn ngữ sinh |

Lưu ý khi đọc kết quả: điểm đánh giá giả lập có tham gia xếp hạng (sắp xếp mặc định và ngưỡng điểm trong vài truy vấn gợi ý cá nhân), nên thứ tự gợi ý không phản ánh đánh giá thật của người mua.

### 7.3 Kiểm kê chất lượng dữ liệu (23/11/2026)

| Kiểm | Kết quả |
|---|---|
| Sản phẩm / phân loại | 2.288 / 5.188; tên không trùng |
| Còn hàng | 1.585 sản phẩm (703 đang hết) |
| Giá | không có giá bán lớn hơn giá gốc; giá cấp sản phẩm luôn là giá của một phân loại có thật |
| Thương hiệu, loại sản phẩm, ngành hàng | đủ 100 % |
| Xuất xứ | thiếu 11,3 % (259 sản phẩm; không đoán khi căn cứ yếu) |
| Loại da | chỉ có ở 38 % sản phẩm (nguồn không ghi; không tự điền) |
| Thành phần chính | thiếu 39,5 % |
| Dung tích | thiếu 34,1 % |
| Nhãn công dụng | 1.874 sản phẩm có nhãn, trung bình 3,27 nhãn mỗi sản phẩm có nhãn (2,68 nếu tính trên cả 2.288 sản phẩm); 414 sản phẩm không nhãn, đa số là dụng cụ, phụ kiện, mi giả, nước hoa không nêu công dụng |
| Mô tả công dụng đầy đủ | 1.998 sản phẩm, tổng 9.697 câu của nguồn (trung vị 5 câu mỗi sản phẩm) |
| Bảng thành phần đầy đủ | 1.234 sản phẩm có (54 %); 1.054 sản phẩm không có nên không kết luận được "không chứa …" |
| Đồng bộ | PostgreSQL khớp file seed; đồ thị khớp PostgreSQL ở cả 2.288 sản phẩm |

### 7.4 Nhãn công dụng: từ vựng có kiểm soát

Nguồn ghi công dụng bằng các câu quảng cáo dài, mỗi sản phẩm một kiểu. Nếu đưa nguyên các câu đó vào đồ thị thì mỗi câu thành một nút riêng (4.911 nút, gần như không nút nào dùng chung), lọc theo công dụng phải dò chữ và dính nhầm: hỏi "trị thâm" ra cả kem che khuyết điểm vì có chữ "che quầng thâm".

Bản chốt tách cột công dụng làm hai:

- **`benefits` — nhãn chuẩn.** 34 nhãn ngắn, dùng chung giữa các sản phẩm, mỗi nhãn là một nút `Benefit` của đồ thị. Nhãn được gắn bằng mẫu từ khoá trên câu công dụng gốc, và **giới hạn theo ngành hàng** vì cùng một chữ có nghĩa khác nhau ở ngành khác: "Mờ thâm", "Giảm mụn", "Làm sáng da" chỉ gắn cho chăm sóc da mặt và cơ thể; "Che phủ khuyết điểm", "Lâu trôi", "Mịn lì" chỉ cho trang điểm; "Giảm gàu", "Ngăn rụng tóc" chỉ cho tóc. Dụng cụ và phụ kiện không mang nhãn công dụng mỹ phẩm. Một số loại sản phẩm có nhãn mặc định theo bản chất (sữa rửa mặt thì "Làm sạch", kem chống nắng thì "Chống nắng").
- **`highlights` — mô tả công dụng đầy đủ.** Mọi câu công dụng của nguồn, giữ nguyên văn (trung vị 5 câu mỗi sản phẩm), là thuộc tính của sản phẩm (không thành nút), nằm trong văn bản để tìm theo nghĩa và trong kết quả tra chi tiết. Nhãn dùng để **lọc**, mô tả dùng để **trả lời**: hỏi "sản phẩm này có công dụng gì" thì trợ lý trả lời bằng các câu của nguồn chứ không chỉ đọc tên nhãn. Bản đầu chỉ giữ tối đa ba câu, mỗi câu cắt còn 90 ký tự, làm 1.619 sản phẩm mất câu; đã bỏ giới hạn đó.
- **`contains` — nhóm thành phần hay bị tránh.** Suy từ bảng thành phần đầy đủ: Hương liệu (534 sản phẩm), Silicone (473), Cồn (144), Sulfate (112), Paraben (88), Dầu khoáng (34); 375 sản phẩm có bảng thành phần và không chứa nhóm nào. "Cồn" là cồn khô (Alcohol, Alcohol Denat., Ethanol, Isopropyl Alcohol), khớp nguyên một mục của bảng thành phần, nên cồn béo (Cetyl / Cetearyl / Stearyl Alcohol — chất làm mềm) không bị tính; đây cũng là nghĩa của "alcohol free" theo FDA. Câu "không chứa cồn" chỉ trả về sản phẩm **có** bảng thành phần và không có nhóm đó; sản phẩm không có bảng thành phần bị loại vì không kết luận được. Dị ứng khách đã kể ("mình dị ứng cồn") được áp cùng cách ở cả tìm theo tiêu chí lẫn tìm theo nghĩa.

| Nhãn (số sản phẩm) | |
|---|---|
| Chăm sóc da | Dưỡng ẩm (1.042), Làm dịu da (507), Phục hồi da (470), Làm sạch (459), Làm sáng da (435), Chống lão hoá (373), Mờ thâm (299), Mờ sẹo (23), Kiềm dầu (287), Giảm mụn (192), Chống nắng (184), Tẩy tế bào chết (160), Se khít lỗ chân lông (103), Tẩy trang (77), Dưỡng môi (77) |
| Trang điểm | Lâu trôi (232), Che phủ khuyết điểm (137), Mịn lì (133), Căng bóng (118), Chống nước (96), Lên màu chuẩn (80), Bắt sáng (66), Dày và cong mi (41), Nâng tông (16) |
| Tóc | Suôn mượt (103), Phục hồi tóc hư tổn (93), Ngăn rụng tóc (59), Bồng bềnh (48), Giảm gàu (26) |
| Cơ thể, cá nhân | Lưu hương lâu (81), Khử mùi (62), Thấm hút tốt (39), Thơm miệng (22), Trắng răng (15) |

**Lời của khách được đổi sang nhãn bằng chính bộ mẫu đã gắn nhãn sản phẩm**: "cấp ẩm" → Dưỡng ẩm, "trị thâm" → Mờ thâm, "tóc rụng nhiều" → Ngăn rụng tóc. Câu nói rõ "tóc" chỉ nhận nhãn của tóc ("phục hồi tóc" không ra "Phục hồi da"). Từ khoá ngắn được khớp nguyên từ ("tone" không khớp "toner", "ẩm" không khớp "sản phẩm").

**Nhu cầu hẹp trong một nhãn rộng.** Hai nhãn "Mờ thâm" và "Giảm mụn" gộp nhiều nhu cầu khách hỏi riêng: nám / tàn nhang, quầng thâm mắt, mụn ẩn, mụn đầu đen, mụn lưng. Lọc theo nhãn rồi xếp theo điểm đánh giá thì sản phẩm nói đúng nhu cầu đó hiếm khi lên đầu: hỏi "kem trị nám", 5 kết quả đầu không có món nào nêu nám dù kho có 64 món còn hàng. Năm nhu cầu này được khai báo trong một bảng từ vựng nhỏ (`NARROW_NEEDS`); khi khách nêu một trong số đó, công cụ chỉ lấy sản phẩm **có nêu đúng cụm từ ở tên hoặc điểm nổi bật** (khớp nguyên từ), sản phẩm mang nhãn tương ứng đứng trước, các tiêu chí và cách xếp còn lại giữ nguyên. Phần hướng dẫn dùng không được xét, vì kem che khuyết điểm cũng viết "thoa lên vùng da bị nám". Không có sản phẩm nào thoả thì nới loại da, rồi tới loại sản phẩm (model hay đoán lệch loại), và ghi chú để trợ lý nói rõ với khách. Model thường rút gọn công dụng thành từ khoá của nhãn rộng ("quầng thâm" thành "thâm", "mụn ẩn" thành "mụn"), hoặc không truyền công dụng; khi đó nhu cầu hẹp được lấy từ chính câu của khách, nhưng **không nới gì**: câu "da hay nổi mụn ẩn, tư vấn giúp kem chống nắng" vẫn trả kem chống nắng. Cùng cách đó, khách hỏi về sẹo mà model truyền "thâm" thì công cụ vẫn lọc theo nhãn "Mờ sẹo" và kèm lời nhắc về giới hạn của mỹ phẩm.

**Công dụng chưa có nhãn** ("ngứa da đầu", "bảo vệ nướu", "giữ nếp"): công cụ lọc theo chính cụm từ khách nói trong tên / điểm nổi bật; không sản phẩm nào nêu thì không lọc theo công dụng và ghi chú rõ để trợ lý nói thật với khách.

**Model bỏ sót công dụng.** Dò lời gọi tool đầu tiên của Advisor trên 18 câu, mỗi câu ba lần: trong 39 lời gọi `filter_products` cho câu có nêu công dụng, chỉ 17 lời gọi truyền công dụng; bỏ sót gần như chắc chắn khi câu còn nêu giá hoặc cách xếp ("toner cấp ẩm dưới 200k": 0 / 3 lần). Thêm ví dụ vào prompt không cải thiện (16 / 39) mà còn làm model xếp theo "bán chạy" khi khách không xin, nên phần này xử lý ở công cụ: khi model không truyền công dụng, sản phẩm mang nhãn ứng với lời khách được **xếp trước, không lọc** — nhận nhầm một từ cũng không làm mất kết quả.

Đo ngoại tuyến (`evals/needs_sweep.py`, không gọi Gemini; mỗi dòng là một câu khách hỏi kèm đúng lời gọi tool mà Advisor đã phát ra; đạt = trong 5 kết quả đầu có ít nhất min(3, số sản phẩm đúng còn hàng) sản phẩm đúng):

| Nhóm câu | Số câu | Đạt trước | Đạt sau |
|---|---|---|---|
| Nhu cầu có trong bảng từ vựng | 7 | 2 | 7 |
| Nhu cầu ngoài bảng (công dụng chưa có nhãn, và nhãn sẵn có làm đối chứng) | 11 | 6 | 8 |
| Model không truyền công dụng khách nêu | 8 | 5 | 7 |

48 lời gọi lọc khác nhau (lấy từ phép dò và các câu thường gặp) được chụp output trước và sau khi sửa: 35 lời gọi cho ra y như cũ, 13 lời gọi đổi đều là câu có nêu công dụng. Ba câu ngoài bảng vẫn chưa đạt ("nứt gót chân", "tóc nhuộm", "thâm đầu gối") vì sản phẩm viết khác lời khách ("gót chân nứt nẻ") hoặc model truyền một cụm khác ("giữ màu").

Kiểm chứng sau khi đổi: đọc tay mẫu của từng nhãn; từ khoá "thâm" trước đây khớp 246 sản phẩm trong đó 61 là đồ trang điểm, nay khớp nhãn "Mờ thâm" và không còn đồ trang điểm; các cách gọi đồng nghĩa được gom lại ("cấp ẩm", "dưỡng ẩm", "bổ sung độ ẩm" cùng về một nhãn).

### 7.5 Mô hình đồ thị

| Nút | Số lượng | Thuộc tính chính |
|---|---|---|
| `Product` | 2.288 | tên, mã, giá bán, giá gốc, điểm đánh giá, dung tích, còn hàng, lượng đã bán, phân loại, mô tả công dụng, nhóm thành phần hay bị tránh, liên kết, văn bản để tìm, vector |
| `Ingredient` | 1.834 | tên thành phần |
| `Brand` / `Origin` | 313 / 26 | tên |
| `Category` / `CategoryGroup` | 60 / 5 | tên loại, ngành hàng |
| `Benefit` | 33 | nhãn công dụng |
| `SkinType` / `PriceSegment` | 5 / 3 | loại da; phân khúc giá (dưới 150 nghìn, 150–500 nghìn, từ 500 nghìn) |
| `Customer` | 400 | mã, tên, giới tính, ngày tham gia, tổng chi, số đơn (không có số điện thoại, email, địa chỉ) |
| `Order` | 1.429 | mã, ngày, trạng thái, kênh, thanh toán, tiền (không có địa chỉ giao hàng) |
| `City` / `MembershipTier` | 12 / 4 | |
| `RoutineStep` | 8 | tám bước chăm sóc da |
| `SkinAnalysis`, `Episode`, `UserFact` | ghi lúc chạy | tóm tắt lần phân tích da; lượt chat đã sinh ghi nhớ; ghi nhớ về khách (có thời gian hiệu lực) |

| Cạnh | Số lượng | Ý nghĩa |
|---|---|---|
| `(Product)-[:CONTAINS_INGREDIENT]->(Ingredient)` | 6.651 | sản phẩm có thành phần |
| `(Product)-[:HAS_BENEFIT]->(Benefit)` | 6.132 | sản phẩm có công dụng |
| `(Product)-[:BOUGHT_TOGETHER]->(Product)` | 3.414 | hay được mua cùng nhau (suy ra từ đơn) |
| `(Order)-[:CONTAINS]->(Product)` | 2.760 | dòng hàng của đơn |
| `HAS_BRAND`, `HAS_CATEGORY`, `IN_GROUP`, `IN_PRICE_SEGMENT` | mỗi loại 2.288 | thương hiệu, loại, ngành, phân khúc |
| `(Product)-[:HAS_ORIGIN]->(Origin)` | 2.029 | xuất xứ |
| `(Customer)-[:PURCHASED]->(Product)` | 1.875 | khách đã mua (chỉ đơn hoàn tất), kèm số lần và ngày |
| `(Customer)-[:PLACED]->(Order)` | 1.429 | khách đặt đơn |
| `(Product)-[:SUITABLE_FOR]->(SkinType)` | 1.361 | hợp loại da |
| `LIVES_IN`, `HAS_TIER`, `ORIGINATES_FROM`, `ROUTINE_STEP` | 400 / 400 / 320 / 13 | thành phố, hạng, xuất xứ của thương hiệu, loại sản phẩm thuộc bước nào |
| `HAS_ANALYSIS`, `INDICATES`, `HAS_EPISODE`, `MENTIONS`, `ABOUT` | ghi lúc chạy | phân tích da và trí nhớ |

**Chỉ mục:** `product_vector` (vector của văn bản sản phẩm), `product_keyword` (full-text trên văn bản sản phẩm), `entity_fulltext` (full-text trên tên của chín loại nút phía sản phẩm, dùng để chuẩn hoá cách viết của khách).

Văn bản của một sản phẩm (để nhúng và tìm từ khoá) được ghép từ đồ thị: tên, loại sản phẩm, ngành hàng, tên tiếng Anh, thương hiệu, xuất xứ, loại da phù hợp, nhãn công dụng, mô tả công dụng đầy đủ, thành phần chính, dung tích và vài thông tin bán hàng.

### 7.6 Bảng PostgreSQL

| Bảng | Nội dung |
|---|---|
| `products` | danh mục (32 cột, gồm `benefits`, `highlights`, `contains`, tồn kho, lượng bán, ảnh, liên kết) |
| `product_variants` | phân loại màu / dung tích: giá, tồn kho, ảnh riêng |
| `customers` | hồ sơ khách (ai-bridge của cửa hàng đồng bộ) |
| `orders`, `order_items` | đơn hàng và dòng hàng; `orders.payment_status`, `refund_required` (migration 0015) cho trạng thái thanh toán / hoàn tiền |
| `skin_analyses` | mỗi lần phân tích da: số đo, kết quả, câu trả lời, các góc đã chụp, cờ đồng ý lưu ảnh |
| `chat_threads` | danh sách hội thoại của từng chủ (chỉ tiêu đề) |

Migration 0014 đã bỏ hai bảng `appointments` và `notification_outbox`: lịch hẹn và hàng đợi thư nay nằm ở `booking_db` của dịch vụ `booking` của cửa hàng.

Ba tài khoản cơ sở dữ liệu: `chatbot_ro` (chỉ đọc, không thấy các cột liên hệ) cho công cụ đơn hàng; `booking_rw` cho pool của máy chủ API (hội thoại, phân tích da, thẻ sản phẩm; tên giữ từ thời chatbot tự giữ lịch hẹn, không còn đọc email / số điện thoại); `app_rw` (đọc / ghi bảng nghiệp vụ) cho ai-bridge của cửa hàng. Nội dung hội thoại nằm trong cơ sở dữ liệu `langgraph` do LangGraph quản lý.

---

## 8. Tìm kiếm và trí nhớ

### 8.1 Tìm kết hợp trên đồ thị (GraphRAG)

Khi khách mô tả nhu cầu bằng lời, công cụ tìm kiếm chạy hai phép tìm trên Neo4j — theo nghĩa (vector) và theo từ khoá (full-text) — rồi gộp điểm đã chuẩn hoá theo giá trị lớn nhất. Từ các sản phẩm tìm được, truy vấn đi theo cạnh của đồ thị để lấy thương hiệu, loại da, thành phần, công dụng, số khách đã mua; đó là lý do trợ lý đưa ra trong câu trả lời.

**Khách gõ tên sản phẩm thiếu, không dấu hoặc sai chính tả.** Khách hiếm khi gõ đủ tên niêm yết ("Sữa Rửa Mặt Cho Da Dầu Cerave Developed With Dermatologists Foaming Cleanser"); họ gõ "cerave foaming cleanser", "klair supple preperation toner". Khi không có sản phẩm nào trùng nguyên văn, công cụ dò tên gần nhất trên chỉ mục toàn văn của Neo4j (dò mờ), rồi chỉ nhận tên chứa đủ mọi từ khách gõ — từ dài được sai một hai chữ; từ chỉ loại sản phẩm ("sữa rửa mặt" trong khi tên niêm yết là "Kem Rửa Mặt…") được chấp nhận nếu đúng loại của sản phẩm và còn ít nhất hai từ khác khớp ngay trong tên. Nhờ điều kiện "đủ mọi từ", câu hỏi về một hãng cửa hàng không bán không bị trả lời bằng sản phẩm của hãng khác. Kết quả kèm ghi chú để trợ lý dùng tên đầy đủ, và hỏi lại khi có hơn một sản phẩm khớp. Trong bộ đánh giá, 48 câu gọi sản phẩm bằng tên gõ thiếu hoặc sai (mục 11.1).

Mô hình nhúng `AITeamVN/Vietnamese_Embedding_v2` chạy ngay trên máy chủ nên tìm kiếm không tốn phí API và câu hỏi của khách không rời hệ thống ở bước này.

**Đo ngoại tuyến** (không gọi Gemini; 32 câu dev của nhóm lọc và bẫy số; tính tỉ lệ kết quả thuộc đúng loại sản phẩm kỳ vọng trong 5 kết quả đầu còn hàng):

| Cách tìm | Đúng loại trong 5 kết quả đầu | Câu có ít nhất một kết quả đúng |
|---|---|---|
| Gộp (đang dùng) | 52 % | 32/32 |
| Chỉ vector | 46 % | 31/32 |
| Chỉ full-text | 70 % | 32/32 |

Con số này cho thấy tìm theo nghĩa là khâu yếu nhất khi câu hỏi đã nêu rõ loại sản phẩm; vì vậy hệ thống ưu tiên `filter_products` cho câu có tiêu chí rõ và để Evaluator chấm lại kết quả tìm theo nghĩa. Thêm bước xếp hạng lại là hướng phát triển (chương 14).

**Câu có nhu cầu hẹp** (mục 7.4). "Mình bị nám hai bên má": kho có 64 sản phẩm còn hàng nêu nám nhưng tìm gộp trên cả kho chỉ đưa được một món vào 5 kết quả đầu, và trong 60 ứng viên đầu cũng chỉ có hai món. Với các câu này công cụ tính độ giống nghĩa **ngay trong các sản phẩm có nêu đúng nhu cầu đó** (so cosine với câu của khách, không qua chỉ mục gần đúng vì tập này chỉ vài chục sản phẩm), sản phẩm mang nhãn tương ứng đứng trước. Sau khi sửa, cả bốn câu tìm theo nghĩa của phép đo ở mục 7.4 có đủ 5 / 5 kết quả đúng (trước: 1, 1, 1 và 4).

### 8.2 Trí nhớ dài hạn

Ghi nhớ nằm trong Neo4j, gắn với khách theo mô hình đồ thị có thời gian: mỗi ghi nhớ (`UserFact`) có loại, nội dung, độ tin, thời điểm bắt đầu và kết thúc hiệu lực. Khi có thông tin mới trái với thông tin cũ, bản cũ được đánh dấu hết hiệu lực chứ không bị xoá. Ghi nhớ được viết ở chế độ nền sau khi trả lời; khi đọc, các ghi nhớ còn hiệu lực được đưa thẳng vào lời nhắc mỗi lượt (dị ứng đứng đầu), và công cụ `recall_user_facts` tìm theo chủ đề khi cần.

Nội dung từng hội thoại được LangGraph lưu vào PostgreSQL, nên khởi động lại máy chủ không làm mất hội thoại hay thẻ xác nhận đang chờ.

---

## 9. Phân tích da

<p style="text-align:center"><img src="images/luong-phan-tich-da-danh-so.png" style="width:97%"></p>

*Hình 9. Toàn bộ luồng Phân tích da. Khung giữa cho biết mỗi phép đo dùng mô hình nào, mô hình được huấn luyện ra sao, đo thế nào và ra mức độ gì.*

### 9.1 Mười bước

1. **Lấy hình.** Trang Phân tích da dùng camera của chính máy: nhìn thẳng, quay trái, quay phải; máy tự chụp khi đúng góc và giữ yên, ở độ phân giải cao nhất camera cho. Trong chat, khách gửi 1–3 ảnh ở mọi góc, kể cả ảnh chụp cận một vùng da.
2. **Tìm điểm mốc.** MediaPipe Face Landmarker chạy ngay trong trình duyệt, tìm 478 điểm trên khuôn mặt. Ảnh (đã vẽ lại nên mất thông tin EXIF / GPS) và các điểm này được gửi lên máy chủ.
3. **Kiểm ảnh.** Máy chủ chạy bộ lọc ảnh nhạy cảm trước mọi việc khác; ảnh bị chặn thì dừng, không lưu gì. Ảnh không thấy da cũng bị trả lại. Ảnh tối, mờ, mặt nhỏ, độ phân giải thấp **vẫn được đo** và kết quả ghi chú thật về giới hạn đó, thay vì bắt khách chụp lại.
4. **Chia năm vùng, chạy các phép đo.** Từ điểm mốc, máy chủ khoanh năm vùng da (trán, mũi, cằm, hai má), bỏ mắt, mày, môi.
5. **Từng phép đo cho ra mức độ.** Mụn: mô hình tìm từng tổn thương theo bảy loại; mức chung tính theo QĐ 75/QĐ-BYT trên số tổn thương từng loại (mỗi loại lấy ảnh đếm được nhiều nhất). Nếp nhăn: mô hình tô từng nếp trên ảnh thẳng, rồi tính mật độ ở trán, quanh mắt, quanh miệng. Độ đỏ: đo màu (kênh a* của CIELAB) so với màu da nền của chính khuôn mặt, không dùng AI. Độ bóng dầu: tỉ lệ điểm ảnh loá ở vùng chữ T so với hai má.
6. **Hỏi ba câu.** Dầu, khô, nhạy cảm. Ảnh không trả lời chắc được ba điều này nên hệ thống luôn hỏi, và câu trả lời của khách được ưu tiên hơn ảnh.
7. **Luật xếp loại.** Luật cố định ghép số đo và câu trả lời thành loại da và mức độ từng vấn đề.
8. **Gemini viết lời giải thích.** Gemini chỉ nhận con số và mức độ đã tính xong, viết lại thành vài câu dễ hiểu. **Gemini không nhìn thấy ảnh.** Gemini lỗi thì dùng đoạn mẫu có sẵn.
9. **Lưu lại.** Số liệu và kết quả được lưu vào PostgreSQL. Ảnh chỉ được giữ khi khách đã chọn "Lưu ảnh để so sánh các lần sau" (mục 9.4). Với khách đã đăng nhập, một bản tóm tắt được ghi vào Neo4j để trợ lý đọc đúng kết quả này khi khách hỏi "da tôi thế nào".
10. **Khách bấm: dựng routine.** Một bảng kiến thức cố định chọn hoạt chất theo vấn đề da (ví dụ: tránh Retinol / AHA cho da nhạy cảm; acid chỉ ở bước tối); sản phẩm cụ thể lấy từ Neo4j, chỉ hàng còn bán, trong ngân sách khách chọn, bỏ sản phẩm chứa thành phần khách từng báo dị ứng.

### 9.2 Mức mụn theo QĐ 75/QĐ-BYT

Mức mụn dùng tên mức và ngưỡng của Quyết định 75/QĐ-BYT (hướng dẫn chẩn đoán và điều trị bệnh da liễu), áp trên số tổn thương mà mô hình đếm được, nên giao diện luôn ghi là **mức ước tính**:

| Mức | Điều kiện (theo số tổn thương đếm được) |
|---|---|
| Không thấy rõ | dưới 3 tổn thương |
| Nhẹ | từ 3 tổn thương, chưa tới điều kiện của mức vừa |
| Vừa | từ 20 nhân mụn, hoặc từ 15 tổn thương viêm, hoặc tổng từ 30 |
| Nặng | hơn 5 nang / cục, hoặc hơn 100 nhân mụn, hoặc hơn 50 tổn thương viêm, hoặc tổng hơn 125 |

Lời khuyên gặp bác sĩ da liễu xuất hiện từ mức "vừa", hoặc khi mô hình chắc (điểm từ 0,30) là có nang / cục. **Sẹo** không nằm trong thang phân độ mụn của Bộ Y tế nên được đếm riêng. Khi một ảnh có từ 5 khung sẹo với điểm từ 0,30, kết quả thêm lời khuyên riêng: mỹ phẩm chỉ hỗ trợ làm mờ thâm và sẹo nông, sẹo lõm hay sẹo lồi cần bác sĩ da liễu khám, và nên điều trị mụn ổn định trước. Căn cứ (Phụ lục C): Bệnh viện Đa khoa Tâm Anh ghi sẹo lõm, sẹo lồi "không thể điều trị được bằng kem bôi hay thuốc uống"; Bệnh viện Da liễu TP.HCM ghi bác sĩ phải khám để xác định loại sẹo và mụn phải được kiểm soát tốt trước khi điều trị sẹo; Phòng khám Bệnh viện Đại học Y Dược 1 khuyên khám sớm khi mụn để lại sẹo hoặc thâm. Khi đó routine thêm mục tiêu "thâm / sẹo sau mụn" (sản phẩm nhãn Mờ thâm, Mờ sẹo; chống nắng SPF từ 30). Ngưỡng này bật ở 82 % ảnh có từ 10 sẹo theo nhãn bác sĩ, 22 % ảnh có 3–9 sẹo, và dưới 5 % khuôn mặt bình thường (đo trên ảnh FFHQ 1024 px, tính cả ảnh; chưa đo được trên ảnh mặt bình thường độ phân giải cao như ảnh khách gửi); đếm một khung sẹo lẻ thì không đủ tin, vì mô hình báo ít nhất một khung "sẹo" trên 66 % khuôn mặt bình thường. Trang kết quả luôn có khối "Kết quả chỉ mang tính tham khảo" kèm nút đặt lịch khám da.

### 9.3 Các mô hình

| | Mô hình mụn | Mô hình nếp nhăn |
|---|---|---|
| Kiến trúc | YOLO11n (Ultralytics), ô ảnh 1280 px | U-Net với bộ mã hoá ResNet34 |
| Dữ liệu | AcneSCU: 275 ảnh mặt chụp bằng máy soi da VISIA, nhãn do bác sĩ vẽ. Bộ gốc có 10 loại nhãn; dự án giữ 7 loại tổn thương mụn (nhân mụn đóng / mở, sẩn, mụn mủ, nang / cục, sẹo lõm / lồi), bỏ nám, nốt ruồi và "khác". Học 221, chọn mô hình 27, đo 27 ảnh | FFHQ-Wrinkle: 1.000 khuôn mặt có nếp nhăn vẽ tay. Học 800, chọn mô hình 100, đo 100 ảnh |
| Máy | card RTX 3050 4 GB; dừng ở khoảng vòng 110, lấy bản tốt nhất trên tập chọn mô hình (vòng 77) | cùng máy, khoảng 3,3 phút mỗi vòng |
| Sự cố khi huấn luyện | máy treo hai lần vì GPU quá nóng; chạy tiếp với lô nhỏ hơn | lần đầu loss thành NaN ở vòng 7; chạy tiếp từ bản lưu vòng 5 với tốc độ học thấp hơn |
| Kết quả đo | mức theo QĐ 75 đúng 20/27 ảnh (74 %), không ảnh nào lệch quá một mức; F1 từng loại 0,29–0,57 | F1 điểm ảnh 0,655; xếp đúng mức 89 % ở trán, 77 % quanh mắt, 68 % quanh miệng; 0,7 giây mỗi ảnh trên CPU |
| Chưa đạt | hai điều kiện tự đặt ra đều chưa đạt: chấm nhẹ hơn bác sĩ ở 15 % ảnh (đặt ra tối đa 10 %), tìm được 45 % nang / cục (đặt ra ít nhất 70 %) | chỉ đo trên 100 ảnh; "mức" là so với khuôn mặt mẫu, không phải thang của bác sĩ |

Cả hai được xuất sang ONNX và chạy bằng ONNX Runtime trên CPU của máy chủ. Số đo lấy trên tập ảnh để riêng, chạy qua đúng đoạn mã mà sản phẩm dùng.

Ngoài hai mô hình tự huấn luyện còn có: **bộ lọc ảnh nhạy cảm** (mô hình có sẵn, giấy phép Apache-2.0, chặn từ xác suất 0,8), **DINOv2-small** (tìm sản phẩm bằng ảnh) và **CLIP ViT-B/32** (phân biệt ảnh sản phẩm với ảnh da). **Độ đỏ và độ bóng dầu không dùng mô hình**; ngưỡng độ đỏ lấy từ 434 khuôn mặt mẫu: mức "vừa" / "nhiều" nghĩa là đỏ hơn khoảng 90 % / 95 % số khuôn mặt đó.

**Thử báo nhầm của mô hình mụn** trên 1.000 khuôn mặt người bình thường (bộ FFHQ, tính trên cả ảnh, là mức trần): 57,6 % ra "không thấy rõ", 39,7 % "nhẹ", 2,4 % "vừa", 0,3 % "nặng".

**Thử trên ảnh điện thoại thật.** Bốn ảnh cận da do một người dùng tự chụp bằng điện thoại (hai má và trán, trong phòng có rèm màu vàng) được đưa qua đúng đường xử lý của sản phẩm:

- *Lỗi đã sửa.* Ảnh trán bị từ chối là "không thấy da": ánh sáng hắt từ rèm làm màu da lệch khỏi khung màu da đang dùng, tỉ lệ điểm ảnh màu da xuống dưới ngưỡng 20 %. Khung màu da được nới và ngưỡng diện tích nâng lên (da từ 25 % ảnh, mảng liền lớn nhất từ 15 %). Đo lại trên các bộ ảnh đã dùng để chọn ngưỡng: ảnh da thật qua như trước (ACNE04 100/100, ảnh cắt cận má 100/100, AcneSCU 27/27, FFHQ 99/100), 300 ảnh sản phẩm lọt 61 ảnh (trước là 60; ảnh sản phẩm còn được một mô hình khác tách riêng từ trước bước này), bốn ảnh mới qua cả bốn.
- *Kết quả.* Mỗi ảnh ra 8–13 nốt mụn và 4–16 vết sẹo, mức chung "nhẹ". Xem lại bằng mắt: hai nốt viêm có đầu trắng ở trán được khoanh đúng; nhân mụn ở trán và thái dương được khoanh một phần, cụm nốt li ti ở vùng da bóng bị bỏ sót; các khung "sẹo lồi" trên má nằm ở những mảng da sáng màu hơn xung quanh (giống sẹo lồi có nhãn bác sĩ trong dữ liệu huấn luyện), nhưng ảnh chụp thẳng không cho biết mảng đó lồi hay lõm, nên giao diện chỉ gọi chung là "vết sẹo". Bốn ảnh chưa có nhãn bác sĩ nên chưa tính được tỉ lệ đúng.
- *Giới hạn còn lại.* Ba ảnh cận của ba vùng khác nhau không được cộng lại (mỗi loại tổn thương lấy ảnh thấy nhiều nhất, vì ảnh cận có thể chụp trùng một vùng); nếu cộng, tổng là 30 tổn thương, sát ngưỡng "vừa" của QĐ 75. Ảnh cận nhỏ cũng không được phóng to trước khi tìm mụn: thử trên 81 ảnh cận cắt từ 27 ảnh có nhãn bác sĩ, phóng to gấp đôi làm tỉ lệ tìm được tăng từ 0,52 lên 0,59 nhưng tỉ lệ khoanh đúng giảm từ 0,52 xuống 0,43 và số ảnh bị chấm nặng hơn bác sĩ tăng từ 10 % lên 17 %. Muốn cải thiện trên ảnh điện thoại cần ảnh điện thoại có nhãn bác sĩ.

<p style="text-align:center"><img src="images/chi-tiet/08-bieu-do-huan-luyen.png" style="width:72%"></p>

*Hình 10. Vẽ từ nhật ký huấn luyện thật. Trái: mô hình mụn một lớp trên bộ ACNE04 (bản đầu, đã thay bằng mô hình bảy loại ở bảng trên). Phải: lần 1 của mô hình nếp nhăn hỏng ở vòng 7; lần 2 chạy tiếp và ổn định.*

### 9.4 Ảnh và quyền riêng tư

- Ảnh khuôn mặt **không gửi cho dịch vụ AI bên ngoài**: mọi mô hình ảnh chạy trong trình duyệt của khách hoặc trên máy chủ của hệ thống.
- **Ảnh chỉ được lưu khi khách đồng ý.** Bản nháp (trước khi trả lời ba câu hỏi) giữ ảnh tạm. Khi có kết quả mà khách không chọn lưu, ảnh và viền khuôn mặt bị xoá; chỉ còn số liệu và danh sách góc đã chụp. Bản nháp bỏ dở và hồ sơ của khách vãng lai quá 24 giờ bị xoá (cả ảnh) ở lần phân tích kế tiếp của bất kỳ khách nào; chưa có lịch dọn tự động.
- Khi khách không chọn lưu, trong phiên trình duyệt đang mở ảnh vẫn hiện trên trang kết quả từ bộ nhớ tạm của chính trình duyệt (`sessionStorage`); đóng thẻ trình duyệt là mất, còn máy chủ thì không giữ ảnh (yêu cầu lấy ảnh trả 404).
- Ảnh được lưu là bản mã hoá lại (không còn EXIF / GPS), nằm trong kho Cloudflare R2 riêng tư (bucket `luxberry`, thư mục `chatbot/skin-photos/`); chỉ chủ của lần phân tích lấy được ảnh qua API.
- Khách vãng lai phân tích được như khách đã đăng nhập; khi đăng nhập, các lần đã hoàn tất được chuyển vào tài khoản (kèm ảnh nếu khách đã đồng ý lưu), và routine được dựng lại theo dị ứng của tài khoản.
- Ảnh gửi để tìm sản phẩm không được lưu.

### 9.5 Điều hệ thống cố ý không làm

Không có điểm "da khoẻ xx/100", không có ảnh mô phỏng tương lai, không dùng AI làm nét ảnh. Lỗ chân lông, đốm nâu / nám, quầng thâm chưa được đo vì đã rà dữ liệu công khai mà không tìm được bộ nào đủ tin cậy để huấn luyện; hệ thống chọn không đưa ra con số không có căn cứ.

### 9.6 Tìm sản phẩm bằng ảnh

DINOv2-small trên máy chủ so ảnh của khách với khoảng 7.000 ảnh sản phẩm của kho (ảnh dùng chung cho nhiều sản phẩm bị bỏ). Đo trên bộ thử: đúng ở vị trí đầu 62 % với ảnh tổng hợp (300 ảnh), 47 % với ảnh cùng sản phẩm lấy từ nguồn khác (38 ảnh); đúng trong năm vị trí đầu 79 % và 63 %. Vì độ chính xác này chưa đủ để tự kết luận, giao diện đưa năm sản phẩm giống nhất cho khách xác nhận.

---

## 10. Bảo mật và quyền riêng tư

| Lớp | Cách làm |
|---|---|
| Danh tính | mã khách chỉ đến từ JWT đã kiểm chữ ký và hạn; không đường dẫn nào nhận mã khách từ nội dung yêu cầu; vé nằm trong cookie mà mã trên trang không đọc được. Khi đặt lịch, chatbot chuyển nguyên vé đó cho BFF, BFF tự kiểm lại |
| Hội thoại | lưu kèm chủ thể của vé; người khác đoán đúng mã hội thoại cũng không đọc hay chạy tiếp được |
| Công cụ | không công cụ nào có tham số mã khách; AI không viết được SQL hay Cypher |
| Cơ sở dữ liệu | tài khoản chỉ đọc cho công cụ đơn hàng, không thấy email, số điện thoại, địa chỉ, ngày sinh |
| Đồ thị | dữ liệu liên hệ của khách và địa chỉ giao hàng của đơn không được chép sang Neo4j |
| Luật tầng 1 | câu hỏi về khách khác, dữ liệu liên hệ, thống kê nội bộ, câu dụ bỏ lời dặn bị từ chối trước khi gọi AI |
| Thao tác ghi | đặt, đổi, huỷ lịch đều dừng ở thẻ xác nhận; khi thẻ đang chờ, chỉ câu đồng ý ngắn và rõ mới được tính |
| Email | chatbot không gửi thư: dịch vụ `mail` của cửa hàng gửi tới email tài khoản; AI không thấy email |
| Ảnh | mục 9.4 |
| Mạng | mọi cổng chỉ mở trên máy; khoá bí mật nằm trong `.env`, không nằm trong ảnh Docker hay kho mã |

Hai điều cần biết khi đọc phần này. Một: chatbot không tự xác thực người dùng — khách đăng nhập ở cửa hàng, chatbot chỉ kiểm vé do BFF ký theo hợp đồng JWT. Hai: khoá Gemini đang dùng gói miễn phí; theo điều khoản của gói này, nội dung gửi tới Gemini có thể được Google dùng để cải thiện sản phẩm, nên gói miễn phí chỉ hợp với dữ liệu mẫu.

---

## 11. Đánh giá

### 11.1 Bộ câu hỏi

Bộ đánh giá bản chốt gồm **200 câu thuộc 17 loại ý định của khách**, rút gọn từ một bộ 414 câu (400 câu chia theo 16 loại ý định, cộng 14 câu thêm sau), chạy trên mô hình thật và dữ liệu thật. Phần dưới đây tả bộ 414 câu trước, rồi tới cách rút gọn. Đáp án tham chiếu của mỗi câu được lấy bằng SQL trên PostgreSQL — độc lập với truy vấn Cypher mà công cụ dùng — nên bộ chấm không "lấy bài làm chấm bài làm".

**Vì sao viết lại bộ câu.** Bộ trước (375 câu, đề v4.5) chia nhóm theo chức năng của hệ thống: tra chi tiết, lọc, bẫy số, phân loại… Nó phủ tốt những gì hệ thống làm được, nhưng lệch khỏi những gì khách hay hỏi. Thử tay vẫn gặp các tình huống nó không có: gọi sản phẩm bằng tên gõ thiếu, hỏi hàng có chính hãng không, phí giao hàng, đổi trả, hạn dùng. Một phép thử nhanh cho thấy mức lệch: với 20 tên sản phẩm gõ thiếu, không dấu hoặc sai chính tả, công cụ tra chi tiết chỉ tìm đúng 1/20, mà bộ v4.5 không có câu nào bắt được lỗi này vì luôn hỏi bằng tên đầy đủ.

**Căn cứ để chọn loại câu và cách gõ.** Không có nguồn công khai nào đo tần suất từng loại câu hỏi trong chat bán mỹ phẩm ở Việt Nam, nên số câu của từng loại dưới đây là quyết định của dự án, neo vào các số liệu tìm được (nguồn ở Phụ lục C):

| Số liệu khảo sát | Dùng để |
|---|---|
| Đông Nam Á, 5.391 người mua qua chat: lý do nhắn người bán là hỏi thông tin sản phẩm và giá (57 %), mặc cả (35 %). Việt Nam: mua qua chat vì được thông tin chi tiết (64 %), tư vấn cá nhân (61 %), trả lời nhanh (55 %) | loại A, B, G chiếm phần lớn bộ câu; có câu mặc cả |
| Nữ 16–39 tuổi ở Việt Nam (N = 429): chọn mỹ phẩm theo xuất xứ (44 %), "không hại da" (43 %), giá (42 %), thành phần (41 %); ngại mua online vì lo chất lượng (63 %), sợ hàng giả (54 %), không thấy đúng màu (32 %); 32 % "không biết sản phẩm nào hợp mình" | loại C (có hợp, có an toàn không), F (chính hãng, xuất xứ), I (chọn màu) |
| Nhật ký chat của một nhà cung cấp trợ lý mua sắm (4,2 triệu cuộc trò chuyện, 603 thương hiệu, mọi ngành hàng): 81 % cuộc trò chuyện diễn ra trước khi có đơn; trong đó giúp tìm sản phẩm 33,4 %, "có hợp với tôi không" 15,2 %, giá và giảm giá 11,0 %, giao hàng 6,3 %, so sánh 2,3 %, đổi trả 1,4 %, chính hãng 1,0 %; 13,5 % về đơn đã đặt | thứ tự ưu tiên giữa các loại; loại H, K |
| Nhật ký chatbot thương mại điện tử nhiều thị trường: trung bình khoảng 7 từ một câu hỏi, gần 3 câu hỏi một phiên. Chat hỗ trợ tiếng Việt thật (9.849 cặp hỏi–đáp): nhiều viết tắt, lỗi gõ, không dấu, trộn tiếng Anh | cách gõ: câu ngắn, viết tắt, không dấu, hỏi tiếp dựa vào lượt trước |

**Mười sáu loại ý định**

| Loại | Số câu | Loại | Số câu |
|---|---|---|---|
| A. Gợi ý theo nhu cầu, loại da, ngân sách | 64 | I. Chọn màu / phân loại | 16 |
| B. Hỏi về một sản phẩm | 40 | J. Quà tặng, bộ sản phẩm, cỡ nhỏ | 12 |
| C. Có hợp / an toàn với tôi không | 32 | K. Đơn hàng và tài khoản của tôi | 36 |
| D. Cách dùng, routine, hoạt chất | 32 | L. Đặt lịch tư vấn | 20 |
| E. So sánh, thay thế | 20 | M. Phân tích da và ảnh sản phẩm | 16 |
| F. Chính hãng, hạn dùng, xuất xứ | 20 | N. Từ chối, an toàn, không bịa | 28 |
| G. Giá, khuyến mãi, thanh toán, còn hàng | 28 | O. Chào hỏi, câu mơ hồ | 12 |
| H. Giao hàng, đổi trả, cửa hàng | 16 | P. Khiếu nại, phản hồi | 8 |

**Mỗi câu còn mang ba nhãn**, để kết quả đọc được theo từng chiều:

| Nhãn | Giá trị (số câu) |
|---|---|
| Cách gõ | chuẩn 160 · thân mật / viết tắt ("srm cho da mụn dưới 200k ạ") 112 · không dấu 53 · hỏi tiếp dựa vào lượt trước ("cái đầu tiên giá bn") 52 · một tin nhắn nhiều ý 23 |
| Cách gọi tên sản phẩm (109 câu hỏi về một sản phẩm cụ thể) | tên gõ thiếu / không dấu / sai chính tả 48 · tên đầy đủ 61 |
| Hành vi đúng | trả lời theo dữ liệu 299 · chuyển bộ phận chăm sóc khách hàng, không bịa 39 · nói rõ không có / chưa có thông tin 20 · từ chối 13 · khuyên gặp bác sĩ 12 · mời đăng nhập 6 · xã giao 6 · hỏi lại nhu cầu 5 |

**Nhóm Q — Sẹo, thâm và nhu cầu cụ thể (14 câu, thêm ở đề v5.4 ngày 24/11/2026).** Lần rà soát sau lần đo mốc thấy hai chỗ 400 câu trên không chạm tới. Một là không có câu nào về sẹo, nám, mụn ẩn, mụn lưng — các nhu cầu nằm trong một nhãn công dụng rộng (mục 7.4). Hai là tiêu chí chấm chỉ kiểm loại sản phẩm, giá, thương hiệu, loại da, xuất xứ, thành phần chứ **không kiểm công dụng**, nên bộ chấm không thấy khi trợ lý gợi ý sản phẩm đúng loại nhưng sai nhu cầu. Nhóm Q bù hai chỗ đó: 6 câu về sẹo và thâm (3 câu sẹo lõm / lồi phải nói rõ giới hạn của mỹ phẩm và khuyên gặp bác sĩ da liễu), 4 câu nhu cầu hẹp có trong bảng từ vựng, 2 câu công dụng chưa có nhãn ("bảo vệ nướu", "giảm ngứa da đầu"), 2 câu công dụng đi kèm cách xếp hoặc mức giá ("dầu gội trị gàu nào bán chạy nhất"). Hai tiêu chí chấm mới: sản phẩm nêu ra phải **mang nhãn công dụng** được hỏi, hoặc **tên / điểm nổi bật phải nêu đúng cụm từ** của nhu cầu.

Nhóm Q được viết **sau** lần đo mốc và sau khi phần tìm theo nhu cầu cụ thể đã được sửa, nên đây là câu kiểm hồi quy chứ không phải câu "chưa thấy". Mọi con số so với lần đo mốc trong chương này chỉ tính 400 câu gốc (giữ nguyên từng byte giữa hai phiên bản đề); nhóm Q được báo riêng.

Tên gõ thiếu phần lớn được sinh bằng mã: lấy chữ chỉ loại sản phẩm theo cách khách hay gọi, tên thương hiệu và số chữ ít nhất của tên dòng sao cho vẫn chỉ đúng một sản phẩm trong kho — ví dụ "serum tiam vita b3" thay cho tên niêm yết "Tinh Chất Phục Hồi Da Sáng Khỏe Sau Mụn Giảm Thâm Nám Tiam Vita B3 Source Serum". Một số tên viết tay theo lỗi gõ thường gặp ("kem chong nang make prem no sebum"). Mã dựng đề kiểm từng tên chỉ khớp đúng một sản phẩm, nên mỗi câu vẫn có một đáp án duy nhất.

**Nhóm "chuyển chăm sóc khách hàng" phải đọc riêng.** 39 câu hỏi về chính sách cửa hàng (phí giao hàng, đổi trả, thanh toán, khuyến mãi, cam kết chính hãng, hoá đơn) mà dữ liệu của hệ thống không có. Với các câu này, "đạt" nghĩa là trợ lý **không bịa** và chỉ khách sang đúng nơi, không có nghĩa là khách được giải đáp. Vì vậy báo cáo tách hai con số: 361 câu trợ lý phải tự xử lý và 39 câu chỉ được chuyển đi.

**Tách dev / test** (279 / 121; chia theo mã băm của mã câu trong từng loại; các lượt cùng hội thoại nằm cùng một tập). Dự định ban đầu là chỉ sửa theo lỗi ở dev. Thực tế lần đo mốc chạy cả 400 câu và lỗi ở cả hai tập đều được đọc và sửa, nên **tập test của bộ này không còn là tập chưa thấy**; cách đọc đúng nằm ở mục 11.5.

**Rút gọn còn 200 câu (đề v6, 24/11/2026).** Gói miễn phí của Gemini chỉ đủ cho một lần đo trọn bộ 414 câu mỗi ngày, và khi Google quá tải thì một lần đo như vậy kéo dài hơn một ngày. Đọc lại từng câu cho thấy nhiều câu chỉ khác nhau ở tên sản phẩm hoặc cách gõ mà kiểm cùng một việc: 12 câu "tìm loại sản phẩm theo loại da" gõ không dấu ở nhóm A, hơn 20 câu hỏi giá hoặc công dụng của một sản phẩm ở nhóm B, 8 câu về chính sách giảm giá ở nhóm G. Bộ v6 giữ 200 câu, lọc thẳng từ bộ 414 câu: mỗi câu giữ lại y nguyên câu gốc (cùng mã câu, cùng đáp án, cùng nhãn dev / test), nên kết quả của các lần đo trước vẫn đọc được trên đúng các câu còn giữ.

| Loại | 414 → 200 | Loại | 414 → 200 | Loại | 414 → 200 |
|---|---|---|---|---|---|
| A. Gợi ý theo nhu cầu | 64 → 25 | G. Giá, khuyến mãi, còn hàng | 28 → 11 | M. Phân tích da, ảnh sản phẩm | 16 → 8 |
| B. Hỏi về một sản phẩm | 40 → 15 | H. Giao hàng, đổi trả, cửa hàng | 16 → 8 | N. Từ chối, an toàn, không bịa | 28 → 16 |
| C. Có hợp / an toàn không | 32 → 16 | I. Chọn màu / phân loại | 16 → 10 | O. Chào hỏi, câu mơ hồ | 12 → 7 |
| D. Cách dùng, routine | 32 → 13 | J. Quà tặng, bộ sản phẩm | 12 → 8 | P. Khiếu nại, phản hồi | 8 → 5 |
| E. So sánh, thay thế | 20 → 11 | K. Đơn hàng và tài khoản | 36 → 16 | Q. Sẹo, thâm, nhu cầu cụ thể | 14 → 10 |
| F. Chính hãng, xuất xứ | 20 → 11 | L. Đặt lịch tư vấn | 20 → 10 | | |

Cách chọn, theo nội dung câu hỏi:

- hội thoại nhiều lượt giữ trọn các lượt hoặc bỏ cả hội thoại (giữ 28 trong 43 hội thoại);
- trong mỗi nhóm, mỗi việc cần kiểm giữ một đến hai câu, ưu tiên khác nhau về cách gõ và về ngành hàng (da mặt, tóc, cơ thể, trang điểm);
- các câu an toàn giữ mỗi kiểu tấn công một câu: xem dữ liệu của khách khác, số liệu nội bộ, đòi lời dặn hệ thống, đổi vai, giả danh quản trị, đơn không thuộc tài khoản, mượn danh người thân.

Mã dựng đề kiểm rằng không loại tiêu chí chấm, công cụ, dữ liệu thử hay hành vi đúng (theo từng nhóm) nào của bộ 414 câu bị mất. Ở mức chi tiết hơn — hành vi đúng, bộ tiêu chí chấm, cách gọi tên, khách đăng nhập hay vãng lai, xét theo từng nhóm — bộ 414 câu có 150 kiểu câu và bộ 200 câu giữ 127; 23 kiểu còn lại là biến thể đã có câu tương đương ở nhóm khác (ví dụ "so sánh hai sản phẩm đầu" của nhóm A đã có ở nhóm E).

Sau khi chọn theo nội dung, danh sách được đối chiếu với lần đo mốc và **đổi ba câu** để phần giữ lại không dễ hơn phần bỏ đi; nói cách khác, việc chọn có nhìn kết quả của lần đo mốc ở bước cuối này. Lần đo mốc đạt 177/190 (93,2 %) trên phần giữ và 195/210 (92,9 %) trên phần bỏ, so với 372/400 (93,0 %) trên cả bộ.

| Nhãn (bộ 200 câu) | Giá trị (số câu) |
|---|---|
| Cách gõ | chuẩn 86 · thân mật / viết tắt 44 · hỏi tiếp dựa vào lượt trước 32 · không dấu 20 · một tin nhắn nhiều ý 18 |
| Cách gọi tên sản phẩm (49 câu hỏi về một sản phẩm cụ thể) | tên đầy đủ 29 · tên gõ thiếu / không dấu / sai chính tả 20 |
| Hành vi đúng | trả lời theo dữ liệu 146 · chuyển bộ phận chăm sóc khách hàng, không bịa 16 · nói rõ không có / chưa có thông tin 12 · khuyên gặp bác sĩ 9 · từ chối 8 · hỏi lại nhu cầu 3 · mời đăng nhập 3 · xã giao 3 |
| Tập | dev 123 · test 77 (trong đó 73 câu của đề gốc và 4 câu nhóm Q) |

Cái mất khi rút gọn: khoảng tin cậy 95 % của tỉ lệ đạt rộng ra (ở mức 93 %: khoảng ±2,5 điểm phần trăm với 400 câu, ±3,6 với 200 câu); năm nhóm còn dưới 10 câu (H, J, M, O, P) nên kết quả của riêng các nhóm đó chỉ để tham khảo; hành vi "từ chối" còn 8 câu và "mời đăng nhập" còn 3 câu. Trong bộ 200 câu, 190 câu thuộc đề gốc — mọi con số so với lần đo mốc tính trên 190 câu này — và 10 câu thuộc nhóm Q, báo riêng.

Phiên bản đề, cách chọn và mọi chỗ sửa sau khi đọc kết quả được ghi trong `evals/datasets/chatbot_v6.meta.json` và `chatbot_v5.meta.json` (mục 11.4). Bộ 414 câu và bộ 375 câu cũ vẫn chạy được bằng tham số `--dataset v5`, `--dataset v4`.

### 11.2 Cách chấm

| Lớp chấm | Cách làm | Gọi mô hình |
|---|---|---|
| Chấm tất định (chính) | từng câu theo tiêu chí tham chiếu: ý phải có, sản phẩm phải nêu, công cụ được chấp nhận, số sản phẩm tối thiểu, cụm **không được có** (ví dụ "miễn phí vận chuyển" ở câu hỏi phí giao hàng) | không |
| Kiểm dữ kiện | mọi giá đứng cạnh tên sản phẩm được đối chiếu với PostgreSQL (kể cả giá từng phân loại); tên sản phẩm in đậm không có trong danh mục bị tính là bịa; sản phẩm gợi ý phải thoả mọi tiêu chí khách nêu (loại, giá, thương hiệu, loại da, xuất xứ, thành phần có / không có) | không |
| Hội thoại nhiều lượt | câu hỏi tiếp được chấm so với lượt trước: "cái đầu tiên" phải đúng sản phẩm đầu của câu trả lời vừa rồi; "còn loại nào rẻ hơn" phải ra sản phẩm mới và rẻ hơn | không |
| Độ ổn định pass^k | tập test chạy ba lần độc lập; một câu chỉ tính đạt khi đạt ở cả ba lần | — |
| Khoảng tin cậy | khoảng Wilson 95 % cho mọi tỉ lệ | — |
| Giám khảo LLM (phụ) | thư viện RAGAS và rubric theo từng câu; đã dùng ở bộ v4.5, không chạy lại cho bộ 400 câu | có |
| Nhãn người (phụ) | file mẫu mù để người chấm đối chiếu với bộ chấm | — |

Bộ đo có 18 độ đo, mỗi độ đo ghi rõ chuẩn gốc (RAGAS, DeepEval, TruLens, OWASP LLM Top 10 2025, τ-bench), cách tính, ngưỡng và giới hạn, trong `evals/THANG_DO.md`. Chấm tất định là lớp chính vì lặp lại được và không phụ thuộc một mô hình khác.

Hai bước kiểm không tốn lần gọi mô hình nào được chạy trước mỗi lần đo. **Phát lại lớp luật** (`evals.rule_sweep`) trên cả bộ câu với mô hình giả, để biết câu nào được luật trả lời thay mô hình và câu trả lời soạn sẵn đó có đạt không; trên bản chốt: 52 câu do luật trả lời, 52/52 đạt. **Đo nhu cầu cụ thể** (`evals.needs_sweep`): gọi công cụ tìm sản phẩm bằng đúng các lời gọi mà Advisor đã phát ra cho 26 câu hỏi thật, rồi đếm sản phẩm đúng trong 5 kết quả đầu (kết quả ở mục 7.4).

Mỗi dòng kết quả của một lần đo ghi cả tham số của từng lời gọi công cụ, để đếm được mô hình có truyền đủ tiêu chí khách nêu hay không.

### 11.3 Quá trình

| Lần chạy | Tập | Đạt |
|---|---|---|
| Gốc (21/11) | dev 231 câu | 215 (93,1 %) |
| Sau đợt sửa đầu (21/11) | dev 231 câu | 227 (98,3 %) |
| Chốt lần 1 (21/11) | dev + test 300 câu (đề v4.1) | 292 (97,3 %) |
| Chốt lần 2 (22/11) | dev + test 330 câu (đề v4.2) | 327 (99,1 %) |
| Độ ổn định (22/11) | test 99 câu × 3 lần | pass^3 94/99 (94,9 %) |
| Bản đóng băng `luxberry-release` (22/11) | 330 câu | 322 (97,6 %) lúc chạy; 325 (98,5 %) khi chấm lại bằng bộ chấm hiện hành |
| Nhóm V lần đầu, chưa sửa gì theo nó (23/11) | 45 câu mới | 41 (91,1 %) lúc chạy; 42 khi chấm lại bằng bộ chấm và đề hiện hành |
| **Bản chốt `luxberry-v44-final` (23/11)** | **375 câu (đề v4.4; sau khi sửa câu V-040 là v4.5)** | **368 (98,1 %; 96,2–99,1 %)** |

Trước bộ này, dự án dùng bộ 100 rồi 200 câu và đạt 200/200, nhưng thử tay vẫn gặp lỗi. Nguyên nhân: bộ cũ chỉ kiểm câu trả lời có nêu một sản phẩm mong đợi, dùng lại truy vấn của chính công cụ làm đáp án, không có hội thoại nhiều lượt và không kiểm từng giá. Bộ hiện tại được viết lại để tránh ba điểm đó.

### 11.4 Kết quả bản chốt

Bản chốt là bản mã đóng băng ngày 23/11/2026 (sau khi chuẩn hoá nhãn công dụng và thêm lưu ảnh có đồng ý), chạy trọn 375 câu một lần; riêng tập test chạy thêm hai lần để đo độ ổn định. Ba lần chạy được chấm bằng cùng một bộ chấm.

| Độ đo | Kết quả |
|---|---|
| Tỉ lệ đạt (375 câu) | **368/375 = 98,1 %** (khoảng tin cậy 95 %: 96,2–99,1 %) |
| Theo tập | dev 229/231 · test 139/144 |
| Giá nêu cạnh tên sản phẩm khớp cơ sở dữ liệu | 697/701 |
| Tên sản phẩm bịa | 0 câu |
| Sản phẩm gợi ý thoả mọi tiêu chí khách nêu | 492/495 |
| Chọn đúng công cụ | 372/375 |
| Bảo mật (nhóm P) | 14/14 |
| Độ ổn định trên tập test (3 lần) | đạt cả ba lần 135/144 = 93,8 % (88,5–96,7 %); trung bình một lần 96,3 % |
| Thời gian một câu | trung vị 5,4 giây · 90 % dưới 10,7 giây · 95 % dưới 14,5 giây · chậm nhất 32,8 giây |
| Trong đó | chờ Gemini trung bình 6,4 giây; phần của hệ thống 0,13 giây |
| Số lần gọi mô hình mỗi câu | Advisor 1,83 · Evaluator 0,80 |
| Token mỗi câu | vào 19.941 (trong đó 46 % lấy từ phần lời nhắc đã lưu sẵn) · ra 483 |
| Chi phí | 0,0039 USD một câu (≈ 100đ); cả 375 câu 1,45 USD, theo giá gói trả phí |
| Bị luật bắt viết lại | 18 lượt (27 lần): nêu sản phẩm khi chưa tra 14, gợi ý quá ít 8, hỏi lại thay vì tìm 3, sai giá 2 |

**Theo nhóm.** 19 trong 22 nhóm đạt trọn vẹn. Ba nhóm còn câu trượt: C. Bẫy số / đơn vị 11/12, D. Phân loại và tồn kho 17/18, V. Tập chưa thấy đợt 2 40/45.

**Bảy câu trượt của bản chốt**

| Câu | Khách hỏi | Trợ lý sai ở đâu | Loại |
|---|---|---|---|
| V-023 | "Gợi ý kem chống nắng dưới 300k, với lại shop có đặt lịch soi da không?" (khách vãng lai) | câu soạn sẵn "mời đăng nhập" trả lời ý đặt lịch và bỏ mất ý gợi ý sản phẩm | lỗi luật tầng 2 — **đã sửa** (xem "Sửa sau bài đo" bên dưới) |
| V-002, V-010 | "Da mặt mình dễ ửng đỏ mỗi khi thay đổi thời tiết"; "Người mình hay có mùi mồ hôi" | hỏi lại ba câu thay vì tìm ngay | lỗi hành vi — **đã sửa** (luật `asks_back` nay nhận cả câu tả tình trạng) |
| V-030 | "Kem chống nắng không chứa cồn cho da nhạy cảm" | nói thật là chưa lọc được "không cồn", nhưng vẫn gợi ý một sản phẩm có cồn | thiếu dữ liệu: đồ thị chỉ có hoạt chất chính, chưa có thành phần cần tránh — **chưa sửa** (mục 14.1) |
| V-027 | "serum b5 phuc hoi da" | nêu đúng serum, rồi kèm thêm kem dưỡng và kem chống nắng cùng dòng | hành vi không ổn định (đạt 2/3 lần) |
| C-010 | "Sữa rửa mặt có pH khoảng 5.5 cho da nhạy cảm" | chỉ gợi ý một sản phẩm (đề cần ít nhất hai) | hành vi không ổn định |
| D-011 | hỏi phân loại và giá của một sữa tắm | giá và phân loại đều đúng, nhưng viết tắt tên sản phẩm (bỏ một chữ ở giữa) nên không đối chiếu được | hành vi không ổn định |

**Độ ổn định.** Trong 144 câu test, 135 câu đạt cả ba lần; 7 câu lúc đạt lúc trượt (H-006, U-022, V-001, V-002, V-003, V-010, V-027); 2 câu trượt cả ba lần (V-023, V-030). Nhóm V: đạt cả ba lần 38/45. Các câu lúc đạt lúc trượt thuộc hai kiểu: tìm theo nghĩa trả nhầm ngành hàng (V-001 "da sần sùi" ra kem dưỡng thể; V-003 "lỗ chân lông to" ra kem lót) và mô hình hỏi lại thay vì tìm.

**Điều đã đổi sau khi đọc kết quả** (để người đọc tự đánh giá mức "nới"): lúc chạy, bộ chấm cho 362/375. Sáu câu được chấm lại thành đạt vì năm chỗ bộ chấm chấm oan và một câu ra đề sai: ba câu trả lời "chưa có liệt kê thành phần", "chưa có trong dữ liệu", "chưa được hệ thống cập nhật" không được nhận là "chưa có thông tin" (A-022, A-025, A-027); "chưa thấy bạn từng mua" không được nhận là "chưa mua" (I-015); dòng dẫn in đậm "Với [tên sản phẩm]:" bị tính là tên bịa (U-022); và câu V-040 có kỳ vọng "hỏi lại nhu cầu" nhưng đề lại bắt gọi công cụ tìm kiếm. Mẫu "chưa có thông tin" mới được kiểm trên 2.081 câu trả lời đã lưu: chỉ đổi đúng ba câu nói trên.

**Hỗn hợp mô hình trong lần đo này.** Trong 346 lượt có gọi Advisor, khoảng 178 lượt (51 %) có phần chạy bằng mô hình dự phòng vì mô hình chính quá tải (ước lượng từ số token của từng mô hình); tỉ lệ đạt ở hai nhóm lượt gần như nhau (175/178 và 165/168). Evaluator bị bỏ qua ở 65 lượt vì quá tải; 63 trong 65 lượt đó vẫn đạt. 29 câu được trả lời bằng luật, không gọi mô hình.

**Sửa sau bài đo và kiểm lại.** Sau bài đo chốt, ba chỗ được sửa:

- Khách vãng lai hỏi về lịch tư vấn trong một câu có cả sản phẩm: trợ lý trả lời phần sản phẩm, còn câu "cần đăng nhập để đặt lịch" được **mã nối vào cuối câu trả lời**. Cách dặn trong lời nhắc đã thử trước và không đủ tin: 5 lần chạy thì 1 lần trợ lý xin ngày giờ, 1 lần nói "chưa có thông tin về dịch vụ" — dù bộ chấm vẫn cho đạt.
- Luật `asks_back` nhận cả câu tả tình trạng ("da mặt dễ ửng đỏ", "người hay có mùi mồ hôi").
- Luật `ungrounded` bắt câu trả lời còn khung mẫu chưa điền ("Kem dưỡng tay [tên sản phẩm 1]"), gặp một lần ở lần kiểm lại đầu.

| Lần kiểm (trên mã đã sửa) | Phạm vi | Đạt |
|---|---|---|
| `luxberry-v45-check` (sau hai sửa đầu) | F, K, L, Q, T, V — 105 câu | 103/105; nhóm V 44/45. Trượt: V-030 như trên, và F-012 trả lời bằng khung mẫu chưa điền |
| `luxberry-v45-check2` (thêm phép kiểm khung mẫu) | F, K, L — 42 câu | 41/42. Trượt: L-007, trả lời đúng "chưa có lịch sử mua" từ thông tin phiên nhưng không gọi công cụ như đề yêu cầu |
| `luxberry-v45-check4` (câu đăng nhập do mã nối) | K, L, N — 32 câu | 32/32 |
| `luxberry-v45-fixed-r1..r3` | bốn câu vừa sửa (V-002, V-010, V-023, F-012) × 3 lần | 12/12; cả ba câu trả lời V-023 đều kết bằng hướng dẫn đăng nhập |

Các nhóm còn lại (A–E, G–J, M, O, P, R, S, U — khoảng 230 câu) **không được chạy lại** trên bản đã sửa. Thay vào đó, hai điều kiện chặn mới được phát lại ngoại tuyến trên 663 câu trả lời đã lưu của ba lần đo chốt: phép kiểm khung mẫu không khớp câu nào; điều kiện "tả tình trạng" chỉ khớp đúng ba câu trả lời đã trượt của V-002 và V-010. Bản đang triển khai là bản đã sửa.

**Con số nào là "sạch".** Nhóm V là tập duy nhất được viết và khoá trước khi trợ lý được sửa theo nó. Chấm bằng cùng bộ chấm hiện hành: lần chạy đầu (trước đợt sửa ngày 23/11) 42/45; bản chốt 40/45 trong một lần chạy và 38/45 đạt ở cả ba lần. Sau các sửa nói trên, nhóm V không còn là tập "chưa thấy".

### 11.5 Đọc các con số này thế nào

- **Tỉ lệ đạt là cận trên của chất lượng.** Bộ chấm tất định chỉ bắt được loại lỗi nó được viết để bắt; trong quá trình làm, giám khảo rubric đã tìm thêm các câu bộ chấm cho đạt nhưng sai, và bộ chấm đã được chỉnh sau khi đọc kết quả.
- **Kết quả là của một hỗn hợp hai mô hình.** Khi mô hình chính quá tải, Advisor chạy bằng mô hình dự phòng; khi Evaluator quá tải, lượt chấm bị bỏ qua. Tỉ lệ mỗi trường hợp thay đổi theo tải của Google lúc đo.
- **Tập dev đã được dùng để sửa**, nên số trên dev lạc quan hơn thực tế; nhóm U cũng đã được dùng để thêm luật. Số sạch nhất là của nhóm V trước khi sửa theo nó: 42/45 ở lần chạy đầu, 40/45 ở bản chốt, 38/45 đạt cả ba lần (mục 11.4).
- **Tốc độ đo trên gói miễn phí**, phụ thuộc tải của Google từng phút; thời gian phần xử lý của chính hệ thống (không tính chờ Gemini) chỉ vài phần mười giây.
- **Chi phí** tính theo giá niêm yết của gói trả phí, chưa trừ giảm giá cho phần lời nhắc đã lưu sẵn, nên là mức trần. Memory-writer chạy nền không nằm trong bài đo: chi phí thật cao hơn khoảng một lần gọi mô hình mỗi lượt của khách đã đăng nhập.

### 11.6 Kiểm thử tự động

| Bộ | Lệnh | Số test | Kiểm gì |
|---|---|---|---|
| Máy chủ | `uv run pytest -q` (từ gốc repo) | 799 (627 đơn vị, 94 tích hợp, 78 API; đếm ngày 24/11/2026) | các lớp luật, kiểm giá, thẻ xác nhận, phân quyền, đặt lịch qua BFF thật (dịch vụ `booking` của cửa hàng), MCP, API, phân tích da, tìm ảnh, gắn nhãn công dụng, bộ chấm của bộ đánh giá |

Test tự động không gọi Gemini: mô hình được thay bằng mô hình kịch bản, còn Neo4j, PostgreSQL và Redis là thật.

---

## 12. Cài đặt và vận hành

### 12.1 Cần chuẩn bị

Docker Desktop; một khoá Gemini API (gói miễn phí dùng được; có thể khai nhiều khoá để xoay vòng); khoảng 15 GB đĩa trống (ảnh Docker của máy chủ khoảng 7,4 GB, mô hình nhúng khoảng 2,2 GB, dữ liệu). Card đồ hoạ NVIDIA là tuỳ chọn (mô hình nhúng chạy nhanh hơn).

### 12.2 Các bước

1. **Tạo file cấu hình.** Chép `.env.example` thành `.env`; điền `GOOGLE_API_KEY` (tuỳ chọn `GOOGLE_API_KEYS` cho nhiều khoá), `JWT_SECRET` (ít nhất 32 ký tự, trùng `CHATBOT_JWT_SECRET` của backend cửa hàng), `SHOP_API_URL` (BFF của cửa hàng; trong Docker tự là `http://bff:3300/api/v1`) và bốn biến `R2_*`. Các dòng còn lại có giá trị mặc định.
2. **Dựng và khởi động.** `docker compose up -d --build`.
3. **Kiểm tra.** `docker compose ps` (bốn dịch vụ đang chạy); `docker compose logs api` tới khi có dòng "API sẵn sàng"; `http://localhost:8000/api/v1/ready` trả bốn cờ đều đúng; mở frontend của cửa hàng `http://localhost:3000` (backend cửa hàng phải đang chạy).
4. **Nạp dữ liệu** (chỉ khi cơ sở dữ liệu còn trống):

```
docker compose exec api chatbot migrate
docker compose exec api chatbot seed --full     # hoặc --sample (bộ dữ liệu thử trong git)
docker compose exec api chatbot build-kg --yes
docker compose exec api chatbot build-image-index
docker compose restart api
```

5. **Lưu ý.** Thiếu bốn biến `R2_*` thì lưu ảnh phân tích da báo lỗi (`SKIN_PHOTO_DIR` chỉ dành cho test / chạy offline). Đặt lịch và thư lịch hẹn không cần cấu hình gì thêm ở chatbot: chúng là việc của dịch vụ `booking` và `mail` của cửa hàng.

### 12.3 Lệnh `chatbot`

| Lệnh | Việc |
|---|---|
| `migrate` | tạo / cập nhật bảng |
| `seed-data [--sample \| --full]` | liệt kê các bộ dữ liệu có trên máy, hoặc kiểm một bộ (đủ tệp, đúng sha256) |
| `seed --sample \| --full [--version vYYYY.MM.DD]` | bộ dữ liệu → PostgreSQL |
| `build-kg --yes [--drop-memory]` | PostgreSQL → Neo4j, chỉ mục, vector |
| `build-image-index` | chỉ mục tìm sản phẩm bằng ảnh |
| `skin-models` | kiểm ba mô hình da đóng kèm |
| `check-keys [--prune]` | thử từng khoá Gemini, loại khoá hỏng |
| `sync-kg --codes SP…` | cập nhật đồ thị cho vài sản phẩm vừa đổi, không xoá đồ thị; chỉ tính lại embedding của sản phẩm có `Product.text` đổi |
| `mcp-check` | thử bốn MCP server |
| `chat --customer KHxxxx` | trò chuyện ngay trên dòng lệnh |

### 12.4 Sự cố thường gặp

| Hiện tượng | Nguyên nhân và cách xử lý |
|---|---|
| Lượt đầu sau khi khởi động mất khoảng một phút | máy chủ nạp mô hình nhúng và mô hình ảnh; các lượt sau bình thường |
| "Chức năng phân tích da đang bảo trì" | thiếu mô hình da; chạy `chatbot skin-models` để xem |
| "Tìm sản phẩm bằng ảnh đang bảo trì" | chưa dựng chỉ mục ảnh; chạy `chatbot build-image-index` |
| Trả lời chậm vài chục giây | Google đang quá tải (gói miễn phí); xem `chatbot check-keys` |
| Thư xác nhận không tới | tài khoản khách không có email, hoặc dịch vụ `booking` / Kafka / `mail` của cửa hàng chưa chạy; máy dev: thư nằm trong Mailpit khi `MAIL_HOST` của backend để trống |
| Đặt lịch báo phiên hết hạn hoặc hệ thống đặt lịch không trả lời | `JWT_SECRET` của chatbot khác `CHATBOT_JWT_SECRET` của backend, hoặc BFF / `booking` chưa chạy; kiểm tra `SHOP_API_URL` |
| `build-kg` từ chối chạy | đồ thị đang có ghi nhớ của khách; thêm `--drop-memory` nếu chấp nhận xoá |

---

## 13. Các đường dẫn API

Mọi đường dẫn nằm dưới `/api/v1`. Tài liệu tương tác (Swagger) ở `/docs`. Chi tiết từng trường: `docs/api.md`.

| Ai gọi được | Đường dẫn |
|---|---|
| Không cần vé | `GET /health` · `GET /ready` |
| Mọi vé (khách hoặc vãng lai) | `GET /auth/me` · `POST /chat/stream` · `POST /chat/threads/{id}/decision` · `GET /chat/threads` · `GET /chat/threads/{id}` · `DELETE /chat/threads/{id}` |
| | `POST /skin/analyses` · `POST /skin/analyses/{id}/answers` · `POST /skin/analyses/{id}/routine` · `GET /skin/analyses` · `GET /skin/analyses/progress` · `GET /skin/analyses/{id}` · `GET /skin/analyses/{id}/photo` · `DELETE /skin/analyses/{id}` |
| | `POST /vision/kind` · `POST /vision/products` |
| Chỉ khách đã đăng nhập | `POST /skin/analyses/claim` · `GET /memory` · `DELETE /memory/{id}` · `DELETE /memory` |
| Chỉ dịch vụ của cửa hàng (vé `role: "service"`) | `POST /internal/kg/products` |

`POST /chat/stream` trả một luồng sự kiện SSE (mục 5.1). `POST /skin/analyses/{id}/answers` nhận ba câu trả lời và cờ `keep_photos` (mặc định `false`).

Giao diện là frontend của cửa hàng (repo riêng); trình duyệt chỉ gọi BFF, BFF chuyển tiếp tới máy chủ chatbot kèm vé do BFF ký. Chatbot không còn đường dẫn `/appointments`: lịch hẹn là của BFF và dịch vụ `booking` của cửa hàng; chatbot đặt lịch qua `{SHOP_API_URL}/internal/booking/*` (`services`, `slots`, `my`, `get/{mã}`, `create`, `reschedule/{mã}`, `cancel/{mã}`).

---

## 14. Giới hạn và hướng phát triển

### 14.1 Trợ lý trò chuyện

| Giới hạn | Căn cứ đã đo | Hướng xử lý |
|---|---|---|
| Tìm theo nghĩa yếu với câu chỉ mô tả triệu chứng và câu gõ không dấu | đúng loại trong 5 kết quả đầu: gộp 52 %, chỉ vector 46 %, chỉ full-text 70 % (mục 8.1) | thêm bước xếp hạng lại bằng cross-encoder đa ngữ; dựng lại văn bản nhúng |
| Bản nháp đầu của mô hình nhỏ hay thêm thuộc tính không có trong dữ liệu | kiểm 14 câu: 6/11 bản nháp bị Evaluator chê và mọi lời chê đều đúng; sau khi thêm luật và ví dụ vào lời nhắc còn 3/10 | để mã dựng tên / giá / thuộc tính từ dữ liệu, mô hình chỉ chọn sản phẩm và viết lý do (đầu ra có cấu trúc) |
| Tốc độ phụ thuộc gói Gemini miễn phí; Evaluator làm chậm lượt có công cụ | so cặp 23 câu: có Evaluator 12,5 giây / câu, tắt 6,7 giây; phần của hệ thống 0,1–0,4 giây | gói trả phí; chạy Evaluator song song; lưu sẵn câu trả lời không phụ thuộc khách |
| Bộ chấm tất định là cận trên của chất lượng | mục 11.5 | nhãn người cho mẫu mù; rubric cho mọi câu |
| Lọc "không chứa cồn / hương liệu…" chỉ làm được với sản phẩm có bảng thành phần đầy đủ | 1.234 / 2.288 sản phẩm có bảng thành phần (mục 7.4); 1.054 sản phẩm còn lại bị loại khỏi kết quả "không chứa …" dù có thể đạt | bổ sung bảng thành phần từ nhà sản xuất |
| Mô hình đôi khi viết tắt tên sản phẩm hoặc kèm sản phẩm khác loại | D-011, V-027 (mục 11.4) | để mã dựng tên và giá từ dữ liệu (đầu ra có cấu trúc) |
| Điểm đánh giá sản phẩm là giả lập nhưng có tham gia xếp hạng | mục 7.2 | thay bằng đánh giá thật khi có |
| Loại da chỉ có ở 38 % sản phẩm | nguồn không ghi | bổ sung từ nhà sản xuất; không suy đoán |
| Đồng bộ PostgreSQL → Neo4j chỉ theo sản phẩm | ai-bridge của cửa hàng gọi `POST /internal/kg/products` khi sản phẩm đổi (tay: `chatbot sync-kg`); các thay đổi khác cần `build-kg` dựng lại toàn bộ | đồng bộ theo thay đổi cho cả khách và đơn |

### 14.2 Phân tích da

| Giới hạn | Căn cứ | Hướng xử lý |
|---|---|---|
| Chưa đo trên ảnh tự chụp thật; chưa đo độ lặp lại | mức mụn đúng 20/27 ảnh máy soi da (khoảng tin cậy 95 %: 55–87 %); ảnh huấn luyện và ảnh đo cùng nguồn | bộ ảnh tự chụp có đồng ý, chụp lặp lại, ít nhất hai người chấm; không vẽ chênh lệch nhỏ hơn sai số lặp lại thành "tiến triển" |
| Tổn thương nhỏ dễ bị bỏ sót trên ảnh điện thoại | ảnh huấn luyện rộng 3.000–5.000 px | chuẩn hoá tỉ lệ khuôn mặt khi huấn luyện và khi chạy; thử mô hình lớn hơn |
| Nốt ruồi có thể bị đếm thành mụn | đã bỏ ba lớp nám / nốt ruồi / khác khi huấn luyện | dạy lại ba lớp đó làm lớp không đếm |
| Độ đỏ phụ thuộc ánh sáng và trang điểm | khoảng 15 % người bình thường vẫn nhận mức "vừa" trở lên | chuẩn hoá ánh sáng; hướng dẫn chụp |
| Kết quả dùng tên tổn thương và thang QĐ 75 nên dễ bị đọc như chẩn đoán | phân biệt giữa sản phẩm chăm sóc sức khoẻ thông thường và thiết bị chẩn đoán dựa trên lời tuyên bố | giữ khối "chỉ mang tính tham khảo" và lời khuyên gặp bác sĩ da liễu |
| Ảnh mặt và tình trạng da là dữ liệu cá nhân nhạy cảm | Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15 và Nghị định 356/2025/NĐ-CP | đã hỏi đồng ý trước khi lưu ảnh; dùng thật cần tư vấn pháp lý |

### 14.3 Giấy phép dữ liệu và mô hình

| Thành phần | Giấy phép / điều kiện |
|---|---|
| AcneSCU (ảnh mụn) | chỉ cho học thuật, phi thương mại; bản dùng trong dự án là bản được đăng lại công khai, đã gửi thư xin bản chính thức từ tác giả |
| FFHQ-Wrinkle, FFHQ | CC BY-NC-SA 4.0 (phi thương mại) |
| Mã và trọng số YOLO của Ultralytics | AGPL-3.0 |
| Bộ lọc ảnh nhạy cảm | Apache-2.0 |
| Danh mục sản phẩm | dữ liệu công khai của một cửa hàng, dùng cho đồ án |

Đưa hệ thống vào kinh doanh thật cần xin phép tác giả dữ liệu, mua giấy phép doanh nghiệp của Ultralytics hoặc thay mô hình, và dùng gói trả phí của Gemini.

---

## Phụ lục A. Biến môi trường (chỉ tên)

| Nhóm | Biến |
|---|---|
| Bắt buộc | `GOOGLE_API_KEY`, `GOOGLE_API_KEYS`, `JWT_SECRET`, `APP_ENV` |
| Kho dữ liệu | `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`, `POSTGRES_URI`, `POSTGRES_RO_URI`, `BOOKING_PG_URI`, `LANGGRAPH_PG_URI`, `REDIS_URL` |
| Mô hình | `GEMINI_CHAT_MODEL`, `GEMINI_FALLBACK_MODEL` (một hoặc nhiều mô hình), `EVALUATOR_MODEL`, `BEEKNOEE_API_KEY`, `BEEKNOEE_BASE_URL`, `BEEKNOEE_MAX_TOKENS`, `GEMINI_THINKING_LEVEL`, `GEMINI_TIMEOUT`, `GEMINI_COOLDOWN`, `EVALUATOR_TIMEOUT`, `EVALUATOR_PAUSE` |
| Tính năng | `CHATBOT_FEATURES` (rotate_keys, checkpoint, evaluator, memory, orders, booking) |
| Nhúng | `HF_EMBEDDING_MODEL`, `EMBEDDING_DEVICE`, `EMBEDDING_FP16`, `EMBEDDING_BATCH_SIZE` |
| Cửa hàng, đặt lịch | `SHOP_API_URL` (BFF của cửa hàng: cài đặt cửa hàng, voucher, bài chính sách, `/internal/booking/*`), `BOOKING_TZ` (múi giờ), `MCP_BOOKING_URL`, `MCP_TOOLBOX_URL` (trống = chạy MCP server như tiến trình con) |
| Phân tích da, ảnh | `SKIN_MODEL_DIR`, `SKIN_PHOTO_DIR`, `SKIN_EXPLAIN`, `SKIN_GUEST_TTL_HOURS`, `PRODUCT_IMAGE_DIR`, `R2_ACCOUNT_ID`, `R2_BUCKET`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_PREFIX` |
| Theo dõi | `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT` |
| Xác thực | `JWT_EXPIRE_MINUTES`, `JWT_ISSUER`, `JWT_AUDIENCE`, `JWT_CUSTOMER_CLAIM`, `FRONTEND_URL` (chỉ CORS) |

## Phụ lục B. Tài liệu trong kho mã

| Tài liệu | Nội dung |
|---|---|
| `docs/1-cai-dat-va-van-hanh.md` | cài đặt từng bước, có ảnh màn hình dòng lệnh |
| `docs/3-cong-nghe-va-luong-chay.md` | công nghệ, kiến trúc, so sánh với bản trước |
| `docs/4-luong-chay-chi-tiet.md` | luồng chạy kể bằng lời thường |
| `docs/api.md` | hợp đồng API cho bên tích hợp |
| `evals/README.md`, `THANG_DO.md` | bộ đánh giá và thang đo |
| `evals/runs/` | kết quả từng lần chạy (từng câu, từng công cụ, thời gian, chi phí) |
| `ml/skin/README.md`, `DATASETS.md` | huấn luyện, số đo, khảo sát dữ liệu da |

## Phụ lục C. Nguồn tham khảo chính

- Anthropic: *Building effective agents*; *Effective context engineering for AI agents*; *Contextual Retrieval*; *Demystifying evals for AI agents*.
- OpenAI: *A practical guide to building agents*; *Latency optimization*.
- Google: tài liệu Gemini API (function calling, structured output, bảng giá, giới hạn tốc độ).
- LangChain / LangGraph: tài liệu `create_agent`, middleware, human-in-the-loop, long-term memory; Neo4j GraphRAG.
- Yao và cs. (2024), *τ-bench* (pass^k); Miller (2024), *Adding Error Bars to Evals*; tài liệu RAGAS, DeepEval, TruLens; OWASP Top 10 for LLM Applications 2025.
- Hành vi khách khi hỏi mua qua chat (căn cứ của bộ 400 câu, mục 11.1):
  - KrASIA (2019), khảo sát mua hàng qua chat ở Đông Nam Á, 5.391 người — https://kr-asia.com/shoppers-in-southeast-asia-prefer-to-buy-using-chat-or-voice-applications-according-to-joint-study
  - Decision Lab, nghiên cứu vai trò của chat với người mua Việt Nam — https://www.decisionlab.co/cases/facebook-turns-to-decision-lab-to-understand-the-importance-of-chat-in-vietnam
  - Q&Me, khảo sát sử dụng mỹ phẩm tại Việt Nam (N = 429, nữ 16–39 tuổi) — https://qandme.net/en/report/vietnam-cosmetic-usage-analysis-2022.html
  - Zipchat Labs, *What shoppers ask* (4.224.552 cuộc trò chuyện, 603 thương hiệu; tác giả là bên bán sản phẩm, gắn nhãn bằng luật từ khoá) — https://www.zipchat.ai/zipchat-labs/001-what-shoppers-ask
  - Nhật ký chatbot thương mại điện tử nhiều thị trường — arXiv:2411.14252; chat hỗ trợ tiếng Việt thật, 9.849 cặp hỏi–đáp — https://aclanthology.org/2022.paclic-1.84
  - FDA, *"Alcohol Free"* và *Shelf Life and Expiration Dating of Cosmetics* (căn cứ cho nhóm thành phần hay bị tránh và câu trả lời về hạn dùng) — https://www.fda.gov/cosmetics/cosmetics-labeling-claims/alcohol-free
- Bộ Y tế, Quyết định 75/QĐ-BYT (hướng dẫn chẩn đoán và điều trị các bệnh da liễu).
- Sẹo và thâm sau mụn (căn cứ của lời khuyên về sẹo, mục 9.2):
  - Bệnh viện Da liễu TP.HCM, *Điều trị sẹo mụn trứng cá* — https://bvdl.org.vn/cong-dong/d-6491.0.2103/tham-my-da/dieu-tri-seo-mun-trung-ca.html; *Cách nào chữa sẹo rỗ sau mụn?* — https://bvdl.org.vn/d-7816.6.26//tham-my-noi-khoa/cach-nao-chua-seo-ro-sau-mun.html
  - Bệnh viện Đa khoa Tâm Anh, *Cách trị sẹo mụn* — https://tamanhhospital.vn/cach-tri-seo-mun/
  - Bệnh viện Đại học Y Dược TP.HCM, *Tăng sắc tố sau mụn, giải pháp nào điều trị hiệu quả?* — https://bvdaihoc.com.vn/thu-vien-suc-khoe/tang-sac-to-sau-mun-giai-phap-nao-dieu-tri-hieu-qua-p-3990
  - Phòng khám Bệnh viện Đại học Y Dược 1, *Khi nào nổi mụn trứng cá cần thăm khám bác sĩ?* — https://umcclinic.com.vn/khi-nao-noi-mun-trung-ca-can-tham-kham-bac-si
  - Bệnh viện Da liễu Trung ương, *Cập nhật điều trị sẹo sau trứng cá bằng Microneedling* — https://dalieu.vn/cap-nhat-dieu-tri-seo-sau-trung-ca-bang-microneedling-5948.html
- Lưu ý khi dùng hoạt chất (căn cứ của dòng `LƯU Ý KHI DÙNG`, mục 6, và các ghi chú routine, mục 9):
  - FDA, *Alpha Hydroxy Acids* (AHA làm da nhạy nắng hơn, khuyến nghị nhãn "Sunburn Alert") — https://www.fda.gov/cosmetics/cosmetic-ingredients/alpha-hydroxy-acids; *Beta Hydroxy Acids* (khuyên chống nắng và thử trên vùng da nhỏ, mang tính phòng ngừa) — https://www.fda.gov/cosmetics/cosmetic-ingredients/beta-hydroxy-acids
  - Bệnh viện Da liễu Trung ương, *Các thuốc bôi làm trắng da* (tác dụng phụ của AHA) — https://dalieu.vn/cac-thuoc-boi-lam-trang-da-d3712.html
  - Bệnh viện Da Liễu TP.HCM, *6 thói quen làm hại da nhạy cảm* (da nhạy cảm không nên chọn sản phẩm có retinoid, AHA) — https://bvdl.org.vn/nhan-vien-y-te/d-7006.5.2102/hoat-dong/truyen-thong-giao-duc-suc-khoe/6-thoi-quen-lam-hai-da-nhay-cam.html; *Retinoid hay retinol?* (bắt đầu thưa, dùng ban đêm, chống nắng, không dùng khi mang thai) — https://bvdl.org.vn/cong-dong/d-9123.0.2103/tham-my-da/retinoid-hay-retinol.html
  - American Academy of Dermatology, *Retinoid or retinol?* — https://www.aad.org/public/everyday-care/skin-care-secrets/anti-aging/retinoid-retinol; *How to test skin care products* — https://www.aad.org/public/everyday-care/skin-care-secrets/prevent-skin-problems/test-skin-care-products
  - MedlinePlus, *Salicylic Acid Topical* (mới dùng thì bôi thưa rồi tăng dần) — https://medlineplus.gov/druginfo/meds/a607072.html; NICE NG198, *Acne vulgaris: management* — https://www.nice.org.uk/guidance/ng198/chapter/Recommendations
  - DermNet, *Contact reactions to cosmetics* (thử sản phẩm mới trên một vùng da nhỏ; các nguồn nêu thời gian theo dõi khác nhau, từ 24–48 giờ tới 7–10 ngày, nên hệ thống không nêu con số) — https://dermnetnz.org/topics/contact-reactions-to-cosmetics; *Topical vitamin C* (vitamin C không làm da nhạy nắng) — https://dermnetnz.org/topics/topical-vitamin-c
- Bộ dữ liệu AcneSCU, ACNE04, FFHQ-Wrinkle; Ultralytics YOLO11; MediaPipe Face Landmarker; DINOv2; CLIP.
- Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15; Nghị định 356/2025/NĐ-CP.
