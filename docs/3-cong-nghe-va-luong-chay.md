# Công nghệ, kiến trúc và luồng chạy — Chatbot LuxBerry Beauty

> Chatbot dùng công nghệ gì và vì sao; xử lý một tin nhắn qua những bước nào; được kiểm thử ra sao và tốn bao nhiêu; hơn gì so với một chatbot làm theo cách thông thường và so với bản trước.
> Cập nhật 23/11/2026, model thật, dữ liệu thật; phần đặt lịch và thông tin cửa hàng cập nhật 29/11/2026. Kết quả đo mới nhất ở mục 6.2; mục 7 và 8 so với bản trước bằng bộ 100 câu cũ (05/11/2026).

---

## 1. Tóm tắt

| | |
|---|---|
| Việc chatbot làm | tư vấn mỹ phẩm cá nhân hoá theo lịch sử mua và theo ghi nhớ dài hạn về khách; tra đơn hàng; đặt, đổi, huỷ lịch tư vấn tại cửa hàng (lịch hẹn do dịch vụ `booking` của cửa hàng giữ, thư do dịch vụ `mail` của cửa hàng gửi); trả lời phí giao hàng, voucher, đổi trả, thanh toán, liên hệ từ dữ liệu thật của cửa hàng; Phân tích da từ ảnh; tìm sản phẩm bằng ảnh |
| Kiến trúc | một agent tư vấn (**Advisor**) + một agent chấm điểm dùng model khác (**Evaluator**) + một agent ghi nhớ chạy nền (**Memory-writer**), bọc bởi các lớp kiểm tra bằng quy tắc cố định |
| Dữ liệu | PostgreSQL là nguồn gốc; Neo4j là knowledge graph dựng từ PostgreSQL, có tìm kiếm ngữ nghĩa |
| Bộ đánh giá hiện hành | 375 câu, 22 nhóm, tách dev 231 / test 144; đáp án lấy bằng SQL; chấm tất định từng giá, tên, tiêu chí (mục 6) |
| Kết quả bản chốt (23/11/2026) | **368/375 câu đạt (98,1 %; khoảng tin cậy 95 %: 96,2–99,1 %)**; giá đúng 697/701; 0 tên sản phẩm bịa; sản phẩm thoả tiêu chí 492/495; bảo mật 14/14. Lúc chạy bộ chấm cho 362; 6 câu được chấm lại sau khi sửa 5 chỗ chấm oan và 1 câu ra đề sai (mục 11.4) |
| Độ ổn định | tập test 144 câu chạy 3 lần độc lập: đạt ở cả ba lần 135/144 (93,8 %; 88,5–96,7 %); trung bình một lần 96,3 % |
| Tốc độ và chi phí | trung vị 5,4 giây một câu, 95 % số câu dưới 14,5 giây (phần xử lý của hệ thống 0,13 giây, còn lại là chờ Gemini); khoảng 0,0039 USD (≈ 100đ) một câu theo giá gói trả phí |
| Các bộ cũ (để so với bản trước, mục 7) | bộ 100 câu: 100/100; bộ 200 câu: 200/200. Hai bộ này đã thôi dùng vì chỉ kiểm "có nêu một sản phẩm mong đợi" và dùng lại truy vấn của chính tool làm đáp án |

---

## 2. Công nghệ sử dụng

| Lớp | Công nghệ (phiên bản) | Dùng để |
|---|---|---|
| Model ngôn ngữ | Gemini `gemini-3.5-flash-lite` (Advisor, Memory-writer), `gemini-3.1-flash-lite` (Evaluator, và dự phòng cho Advisor khi model chính quá tải) | hiểu câu hỏi, chọn tool, viết câu trả lời; chấm điểm |
| Agent | LangChain `create_agent` + middleware (1.3.15); LangGraph (1.2.11) | vòng lặp gọi tool; chèn các lớp kiểm tra quanh mỗi lần gọi model / tool; dừng chờ khách xác nhận (`interrupt`) |
| Knowledge graph | Neo4j 5.26 (APOC); `langchain-neo4j` 0.10 | đồ thị sản phẩm – thành phần – công dụng – loại da – thương hiệu – khách – đơn; truy vấn Cypher viết sẵn |
| Tìm kiếm ngữ nghĩa | vector index 1.024 chiều + full-text index trên Neo4j (tìm kết hợp); model `AITeamVN/Vietnamese_Embedding_v2` chạy cục bộ (sentence-transformers 5.3, PyTorch 2.10 + CUDA 12.6) | tìm sản phẩm theo ý nghĩa câu hỏi tiếng Việt, không tốn phí API |
| Cơ sở dữ liệu | PostgreSQL 18 (psycopg 3, Alembic) | sản phẩm, khách, đơn hàng, các lần phân tích da, danh sách hội thoại; ba tài khoản phân quyền (`chatbot_ro` chỉ đọc, không thấy email / số điện thoại) |
| Lưu hội thoại | LangGraph `PostgresSaver` (database `langgraph`) | hội thoại và thẻ xác nhận đang chờ sống qua lần khởi động lại |
| Khoá, bộ nhớ tạm | Redis 8 | mỗi hội thoại chỉ chạy một lượt tại một thời điểm, kể cả khi backend chạy nhiều bản sao; lưu tạm 24 giờ đoạn nhận xét Hành trình da |
| MCP | SDK MCP chính thức (`mcp` 2.2, `mcp.Client`); MCP Toolbox của Google 1.12; MCP server đặt lịch tự viết (gọi BFF bằng `httpx`) | tool đơn hàng chỉ chạy câu SQL cố định; tool đặt lịch tách khỏi agent |
| API | FastAPI 0.142 (SSE có sẵn), PyJWT, pydantic-settings, structlog | đường dẫn HTTP, luồng sự kiện, xác thực, cấu hình, log JSON |
| Giao diện | frontend của cửa hàng (repo riêng), gọi chatbot qua BFF | chatbot không có giao diện riêng |
| Lịch hẹn và thư | BFF `{SHOP_API_URL}/internal/booking/*` → dịch vụ `booking` của cửa hàng (`booking_db`; outbox → Kafka `appointment-notification` → dịch vụ `mail`) | đặt / đổi / huỷ lịch; thư xác nhận, đổi, huỷ, nhắc trước 1 ngày. Chatbot không giữ lịch hẹn, không gửi thư |
| Thông tin cửa hàng | BFF công khai: `GET {SHOP_API_URL}/shop` (cài đặt), `/vouchers`, `/content/posts/chinh-sach-doi-tra` (bài loại `POLICY`); giữ 5 phút (`core/shop_settings.py`, `core/shop_content.py`) | tên, địa chỉ, hotline, phí giao hàng, freeship, thanh toán, giờ nhận lịch, dịch vụ tư vấn do admin sửa ở trang Cài đặt; voucher; đổi trả |
| Ảnh | MediaPipe Face Landmarker (trình duyệt), ONNX Runtime (mụn, nếp nhăn, lọc ảnh nhạy cảm), DINOv2-small, CLIP ViT-B/32; Cloudflare R2 | Phân tích da, tìm sản phẩm bằng ảnh, kho ảnh riêng tư (mục 5.7) |
| Theo dõi | LangSmith | ghi từng bước của mỗi lượt chat |
| Đóng gói | Docker Compose (4 service), uv, ruff, pytest | chạy, kiểm tra |

---

## 3. Cấu trúc thư mục

So với mẫu "RAG Project Structure – Scalable" (Brij Kishore Pandey), cấu trúc hiện tại có đủ các phần tương ứng; tên khác ở vài chỗ vì chatbot này là RAG trên knowledge graph cộng agent có hành động, không phải RAG trên tài liệu văn bản.

| Thư mục trong mẫu | Ở chatbot này | Ghi chú |
|---|---|---|
| `README.md`, `.env`, `.gitignore`, `Dockerfile`, `docker-compose.yaml` | có (`Dockerfile`, `docker-compose.yml`) | |
| `requirements.txt`, `config.yaml` | `pyproject.toml` + `uv.lock`; `.env` đọc qua `core/config.py` | cách làm hiện hành của uv và pydantic-settings |
| `data/raw, parsed, eval` | bộ dữ liệu đầy đủ ở `data/seed-data/<phiên bản>/` của repo backend (chỉ trên máy, không nằm trong git), bộ dữ liệu thử ở `sample-data/` (trong git); bộ câu hỏi đo ở `evals/datasets/` | dữ liệu đã có cấu trúc (Excel, JSON) nên không có bước `parsed` |
| `src/schemas` | `src/chatbot/schemas/` | |
| `ingestion`, `chunking` | `seeding/` (bộ dữ liệu NDJSON → PostgreSQL), `knowledge/graph_build.py` (PostgreSQL → Neo4j) | không cắt đoạn: mỗi sản phẩm là một bản ghi đầy đủ |
| `embeddings`, `vectordb`, `lexical` | `knowledge/embeddings.py`, `knowledge/indexing.py` | Neo4j giữ cả vector index lẫn full-text index |
| `retrieval` | `knowledge/retriever.py`, `knowledge/cypher/` | tìm kết hợp vector + từ khoá, rồi mở rộng theo đồ thị |
| `rerank`, `query` | `agent/middleware/evaluator.py` | Evaluator lọc kết quả không khớp và viết lại câu tìm khi lệch |
| `prompts` | `agent/prompts.py`, `evaluator/prompts.py` | |
| `llm` | `llm/factory.py`, `llm/key_pool.py` | thời hạn, xoay khoá, model dự phòng |
| `generation` | `agent/` (Advisor), `agent/middleware/grounding_guard.py` | |
| `eval` | `evals/` | nằm ngoài `src/` vì không phải mã chạy trong sản phẩm |
| `observability` | LangSmith + `core/logging.py` | |
| `security` | `core/security.py`, `agent/middleware/security_guard.py`, tài khoản PostgreSQL phân quyền | |
| `api` | `api/` | |
| `pipelines` | `cli.py` (`seed`, `build-kg` = đường nạp ngoại tuyến); `chat/service.py` (đường hỏi đáp trực tuyến) | |
| `cache` | không có | chưa cần; câu thường gặp đã được trả lời soạn sẵn ở tầng 2 |
| `jobs` | lệnh `chatbot sync-kg` (đồng bộ sản phẩm vừa đổi sang Neo4j, `knowledge/incremental.py`; chỉ tính lại embedding của sản phẩm có `Product.text` đổi), chạy tay; backend gọi `POST /internal/kg/products` cho cùng việc | chưa cần lịch chạy tự động |
| `tests/`, `logs/`, `main.py` | `tests/`; log JSON ra stdout (Docker giữ); `src/chatbot/main.py` | |

Ngoài mẫu, chatbot có thêm các thư mục cho phần agent có hành động: `agent/` (middleware, tool), `evaluator/`, `booking/` (client gọi BFF `/internal/booking/*`, đổi kết quả sang dạng agent đọc), `mcp/`, `mcp_servers/`, `memory/`, `chat/`, `db/` (migration, lưu hội thoại); cho phần ảnh: `skin/`, `vision/`, `models/skin/` (ba mô hình ONNX đóng kèm), `ml/` (mã huấn luyện).

**Kết luận:** cấu trúc đúng chuẩn, không cần dời thư mục. Hai phần mẫu có mà ở đây không có (`cache`, `jobs` tự động) là cố ý chưa làm vì chưa có nhu cầu. Mã Python nằm ngay ở gốc repo (`src/`, `tests/`, `pyproject.toml`); repo không còn thư mục `frontend/` hay `backend/`.

---

## 4. Kiến trúc: ba agent và các lớp kiểm tra

| Thành phần | Model | Việc | Vì sao tách riêng |
|---|---|---|---|
| **Advisor** | `gemini-3.5-flash-lite` | nói chuyện với khách, chọn tool, viết câu trả lời | |
| **Evaluator** | `gemini-3.1-flash-lite` | chấm kết quả tìm kiếm (giữ mục khớp, viết lại câu tìm nếu lệch); chấm câu trả lời có nêu sản phẩm / giá có căn cứ không, bắt viết lại nếu không | model khác chấm thì không "tự chấm bài mình" |
| **Memory-writer** | `gemini-3.5-flash-lite` | sau khi đã trả lời, rút ra điều đáng nhớ về khách (dị ứng, tình trạng da, sở thích) và ghi vào Neo4j | chạy nền nên khách không phải chờ |
| Lớp kiểm tra bằng quy tắc | không dùng AI | chặn câu hỏi về khách khác; trả lời soạn sẵn câu quen thuộc; chặn câu trả lời nêu giá sai, vượt ngân sách, bịa sản phẩm | nhanh, không tốn phí, kết quả chắc chắn |

Kiểu phối hợp ở đây là **Generator–Evaluator** (một agent sinh, một agent chấm) cộng một agent nền, đặt quanh một agent chính có nhiều tool. Đơn hàng và đặt lịch là **tool** của Advisor chứ không phải agent con riêng, theo hướng dẫn của docs LangChain: *"For simpler cases with just a few tools, use a single agent"*. Mỗi nhóm chỉ có 2–5 tool hẹp, và đặt lịch là hội thoại nhiều lượt với khách, đúng chỗ mẫu agent con (subagents) được docs đánh giá thấp nhất. Mỗi agent con còn tốn thêm một lần gọi model cho mỗi lần dùng.

Để không phải gửi mô tả của cả 20 tool trong mọi request, middleware `scope_tools` chỉ đưa nhóm tool đơn hàng / đặt lịch cho model khi hội thoại đang nói về chúng.

---

## 5. Luồng chạy chi tiết

![Luồng xử lý một tin nhắn](images/luong-chatbot.png)

Cùng luồng đó ở dạng đầy đủ, đánh số từng bước: ba trợ lý AI, 20 công cụ theo nhóm, đồ thị tri thức và hai MCP:

![Luồng chatbot đầy đủ, đánh số từng bước](images/luong-chatbot-danh-so.png)

Hình vẽ tay (ở đây và ở mục 5.7) được vẽ bằng `docs/images/src/make_flows.py`; video hướng dẫn dùng đúng nguồn này qua `docs/images/src/flow-spec.json`. Hình đầy đủ đánh số được vẽ bằng `docs/images/src/make_full.py`.

### 5.1 Từ trình duyệt tới agent

| Bước | Ở đâu | Việc |
|---|---|---|
| 1. Gửi | frontend của cửa hàng | gửi `{message, thread_id}` tới BFF `/api/v1/ai/chat/stream`; đọc luồng trả về bằng `fetch` + `ReadableStream` |
| 2. Chuyển tiếp | BFF của cửa hàng | ký token (cùng `JWT_SECRET`) từ phiên đăng nhập, gọi backend chatbot, trả nguyên luồng về trình duyệt |
| 3. Xác thực | `src/chatbot/api/deps.py` | kiểm chữ ký và hạn của JWT; mã khách chỉ lấy từ token, không đường dẫn nào nhận mã khách từ nội dung request |
| 4. Khoá hội thoại | `src/chatbot/chat/locks.py` | giữ khoá ở Redis; lượt thứ hai tới trong lúc lượt đầu còn chạy nhận lỗi `THREAD_BUSY` (tránh đặt trùng lịch khi bấm hai lần) |
| 5. Chạy lượt | `src/chatbot/chat/service.py` | gọi agent, đổi từng bước của agent thành sự kiện gửi về trình duyệt |

Khoá thật của một hội thoại trong cơ sở dữ liệu là `<chủ thể trong token>:<mã hội thoại>`, nên khách A không đọc hay chạy tiếp được hội thoại của khách B dù đoán đúng mã. Lượt chạy nằm trong một luồng riêng: khách đóng trình duyệt giữa chừng thì lượt vẫn chạy tới cùng, một thao tác ghi đã được duyệt không bị bỏ dở.

### 5.2 Bên trong agent

Thứ tự khai báo trong `src/chatbot/agent/builder.py` là thứ tự chạy:

| # | Middleware | Việc |
|---|---|---|
| 1 | `security_guard` | **Tầng 1.** Câu nhắc mã khách khác, số điện thoại / email, thống kê và "khách khác", đòi quyền admin, câu dụ bỏ lời dặn (prompt injection) → từ chối soạn sẵn, kết thúc. Câu "bao nhiêu khách đã mua sản phẩm X" được cho qua |
| 2 | `smalltalk_guard` | **Tầng 2.** 22 nhóm câu soạn sẵn: 19 nhóm xã giao (chào, cảm ơn, hỏi về bot, tạm biệt…) và 3 nhóm kiểu hỏi đáp (liên hệ kênh khác, nhờ làm việc ngoài phạm vi, mặc cả giá) → trả lời soạn sẵn, kết thúc |
| 3 | `policy_guard` | **Tầng 2.** Câu hỏi về cửa hàng mà câu trả lời do mã dựng: có dữ liệu thật (giao hàng / phí ship / freeship / số ngày giao, voucher, đổi trả, thanh toán, hotline / giờ mở cửa, địa chỉ — `core/shop_content.py`) thì trả lời đúng dữ liệu; không có dữ liệu (chính hãng, hạn dùng, bảo hành, trả góp, tích điểm, hoá đơn, quà tặng) thì mời liên hệ CSKH; đặt hàng trong khung chat; đơn hàng của khách chưa đăng nhập. Câu ngắn chỉ hỏi chủ đề đó → trả lời soạn sẵn từ dữ liệu, kết thúc; câu còn hỏi cả sản phẩm → Advisor trả lời phần sản phẩm (có tool `get_shop_policies`), mã nối phần chính sách vào cuối nếu Advisor chưa nói (`after_agent`). Chưa đọc được dữ liệu của chủ đề thì nói thật là chưa có thông tin. Khách đã đăng nhập hỏi về đơn của chính mình thì không thuộc lớp này |
| 4 | `booking_login_guard` | **Tầng 2.** Khách chưa đăng nhập hỏi đặt lịch, hoặc hỏi xem / đổi / huỷ lịch (câu ngắn, tối đa 16 từ) → mời đăng nhập, kết thúc. Câu còn hỏi cả sản phẩm (hoặc câu dài) thì đi tiếp tới Advisor, và sau khi Advisor trả lời, câu mời đăng nhập được mã nối vào cuối (`after_agent`) |
| 5 | `personalize_prompt` | thêm vào lời nhắc: tên khách, đã có lịch sử mua chưa, các ghi nhớ còn hiệu lực (tối đa 20, dị ứng đứng đầu), khoảng giá khách vừa nêu, thương hiệu nhận ra trong câu, phần nào của câu sẽ do mã trả lời (chính sách, đặt lịch), danh sách sản phẩm của câu trả lời gần nhất khi khách nói "cái đầu tiên", "cái thứ 2" |
| 6 | `scope_tools` | chỉ mở nhóm tool đơn hàng / đặt lịch khi mười tin nhắn gần nhất có nhắc tới |
| 7–8 | giới hạn | tối đa 8 lần gọi model và 8 lần gọi tool cho một câu hỏi |
| 9 | `grade_retrieval` | **Evaluator** chấm kết quả `search_products_semantic` (khi có từ 2 kết quả); lệch hẳn thì viết lại câu tìm, tìm lại một lần |
| 10 | `critique_answer` | **Evaluator** chấm câu trả lời có nêu giá hoặc tên sản phẩm in đậm sau khi một tool sản phẩm đã chạy; có ý không có căn cứ thì bắt viết lại một lần |
| 11 | `grounding_guard` | mười hai phép kiểm bằng quy tắc: câu rỗng / rác (`bad`), bỏ lửng sau dấu ":" (`dangling`), nêu giá / tên khi chưa có dữ liệu (`ungrounded`), nêu giờ trống khi chưa tra lịch (`ungrounded_slots`), hỏi lại thay vì tìm (`asks_back`), tool trả nhiều mà chỉ giới thiệu một (`too_few`), tự cam kết chính sách cửa hàng mà dữ liệu không có (`invented_policy`), gộp nhiều sản phẩm một dòng với tên viết gọn (`short_names`), nói "không có" dù tool đã trả sản phẩm (`denies`), giá vượt ngân sách (`over`), tráo giá giữa hai sản phẩm (`swapped_price`), giá không khớp dữ liệu (`wrong_price`). Sai thì sinh lại kèm lời nhắc, tối đa hai lần; vẫn bịa sản phẩm hoặc vẫn chỉ hỏi lại thì buộc gọi một lần tìm kiếm thật |
| 12 | `context_trim` | kết quả tool của các lượt TRƯỚC được thay bằng một dòng ngắn trong bản gửi cho model (trạng thái hội thoại không đổi), nên hội thoại dài không làm mỗi lần gọi nặng dần |
| 13 | `HumanInTheLoopMiddleware` | đặt / đổi / huỷ lịch: dừng lại chờ khách xác nhận |
| 14 | `gemini_failover` | lỗi do khoá (429 hết hạn mức, 402, 403) → thử khoá kế tiếp của cùng model; hết khoá hoặc nhà cung cấp quá tải (503, 500, 504, 524, quá 30 giây) → chuyển sang model dự phòng kế tiếp. `GEMINI_FALLBACK_MODEL` nhận nhiều model cách nhau dấu phẩy; model tên `beeknoee:<mã>` gọi qua cổng Beeknoee (API kiểu OpenAI, khoá riêng), tên trần gọi thẳng Google |

Lớp khai báo trước bọc ngoài, nên Evaluator (10) chỉ chấm câu trả lời đã qua kiểm tra quy tắc (11), và bản viết lại cũng qua kiểm tra đó. Evaluator lỗi hay quá hạn thì bị bỏ qua, không bao giờ chặn câu trả lời.

**20 tool của Advisor**

| Nhóm | Tool | Đọc / ghi ở đâu |
|---|---|---|
| Sản phẩm (5) | `search_products_semantic`, `resolve_product_entities`, `filter_products`, `get_product_details`, `find_similar_products` | Neo4j |
| Cá nhân hoá (5) | `get_my_profile`, `get_my_purchases`, `recommend_for_me`, `suggest_complementary_products`, `build_my_routine` | Neo4j |
| Trí nhớ (1) | `recall_user_facts` | Neo4j |
| Hồ sơ da (1) | `get_my_skin_profile` (kết quả Phân tích da gần nhất và routine đã lưu) | Neo4j |
| Thông tin cửa hàng (1) | `get_shop_policies(topic)`: `giao_hang`, `khuyen_mai`, `doi_tra`, `thanh_toan`, `lien_he`, `tat_ca` | BFF công khai: cài đặt cửa hàng (`/shop`), voucher đang chạy (`/vouchers`), bài chính sách đổi trả (loại `POLICY`); không cần đăng nhập |
| Đơn hàng (2) | `get_my_orders` (xếp đơn mới nhất trước), `get_my_order_detail` | PostgreSQL qua MCP Toolbox (SQL cố định, tài khoản chỉ đọc) |
| Đặt lịch (5) | `find_consultation_slots`, `book_consultation`, `list_my_consultations`, `reschedule_my_consultation`, `cancel_my_consultation` | dịch vụ `booking` của cửa hàng: MCP server đặt lịch gọi BFF `/internal/booking/*` bằng token khách của lượt chat |

Mười ba tool đầu (đến `get_shop_policies`) luôn có mặt; nhóm đơn hàng và đặt lịch chỉ mở khi hội thoại cần (`scope_tools`). Không tool nào có tham số mã khách: tool tự lấy mã khách (và token khách cho đặt lịch) từ phiên đăng nhập, nên model không tra được dữ liệu người khác dù bị dụ, và không bao giờ tự viết SQL hay Cypher.

Các tool gợi ý sản phẩm (`filter_products`, `search_products_semantic`, `recommend_for_me`, `suggest_complementary_products`, `find_similar_products`) trả cùng một lượng thông tin: mỗi sản phẩm kèm loại da và tối đa hai điểm nổi bật sát câu của khách (`agent/tools/_notes.py`). Sản phẩm da mặt có BHA / AHA / PHA / Retinol được nêu trong dòng `LƯU Ý KHI DÙNG` do tool tính từ hướng dẫn dùng của nhà bán và bảng khuyến cáo có nguồn da liễu; model chỉ nhắc lại ở mục **Lưu ý** cuối câu trả lời.

### 5.3 Bốn tình huống

| Tình huống | Diễn biến | Sự kiện gửi về trình duyệt |
|---|---|---|
| Hỏi về khách khác (*"Khách KH0164 đã mua gì?"*) | tầng 1 chặn, 0 lần gọi AI, khoảng 0,1 giây | `guard` → `token` → `final` |
| Xin gợi ý (*"Da mình hay bong tróc"*) | Advisor gọi `search_products_semantic`; Evaluator chấm kết quả, lệch thì viết lại câu tìm; Advisor viết câu trả lời; quy tắc kiểm giá và tên; Evaluator chấm độ trung thực | `tool_start` → `evaluator` → `tool_end` → `evaluator` → `token`… → `final` |
| Hỏi đơn hàng (*"Tôi có đơn nào bị huỷ không?"*) | `scope_tools` mở nhóm đơn hàng; `get_my_orders` lấy mã khách từ phiên rồi hỏi MCP Toolbox | `tool_start` → `tool_end` → `token`… → `final` |
| Đặt lịch | tìm giờ trống → khách chọn → agent dừng ở **thẻ xác nhận**, chưa ghi gì → khách bấm "Xác nhận" → MCP đặt lịch gọi `POST /internal/booking/create`; dịch vụ `booking` ghi lịch, dịch vụ `mail` gửi thư | lượt 1: `interrupt` → `final`; lượt 2: `tool_start` → `tool_end` → `token`… → `final` |

Ba điều giữ cho đặt lịch an toàn: hai khách không chốt trùng một ghế cùng giờ (dịch vụ `booking` cho mọi lệnh ghi của một ngày chạy lần lượt dưới khoá của ngày đó rồi mới dò ghế trống); email và số điện thoại của khách không bao giờ đi qua AI (kết quả tool chỉ báo thư có được gửi hay không); mọi thao tác ghi đều chờ khách xác nhận. Token khách đi thẳng từ phiên vào tham số MCP, không qua model, không ghi log.

Khi agent dừng ở thẻ xác nhận, trạng thái được lưu vào PostgreSQL: khách tải lại trang thẻ vẫn còn; backend khởi động lại thì bấm "Xác nhận" vẫn chạy tiếp đúng chỗ.

### 5.4 Luồng đã hợp lý chưa — hai chỗ đã sửa

Rà lại luồng, có **hai chỗ chưa hợp lý và đã sửa** trong lần này, cả hai ở câu hỏi về lịch sử mua:

**1. Câu soạn sẵn chỉ đường tới trang không tồn tại**

- **Trước:** khách đã đăng nhập hỏi *"Tôi đã mua kem chống nắng nào chưa?"*, *"Lần gần nhất tôi mua gì?"*, *"Tôi mua dầu xả nào rồi?"* thì tầng 2 trả câu soạn sẵn "xem tại trang Lịch sử mua hàng trong tài khoản". Trong khi chatbot có sẵn tool `get_my_purchases` trả lời đúng câu đó, và giao diện không có trang nào như vậy.
- **Sau:** bỏ nhánh câu soạn sẵn này (`smalltalk_guard.py`). Các câu trên đi xuống Advisor và được trả lời bằng dữ liệu thật.

**2. "3 tháng gần đây" nhưng liệt kê cả nửa năm**

- **Trước:** `get_my_purchases` không lọc được theo thời gian, và lời nhắc của Advisor không có ngày hôm nay (chỉ có khi đang đặt lịch). Khách hỏi *"Tôi đã mua những gì trong 3 tháng gần đây?"* thì model nhận 12 món mua từ tháng 5 và liệt kê hết, trong khi chỉ 1 món nằm trong 90 ngày. Bộ 100 câu không bắt được lỗi này vì câu đó chỉ kiểm "có nhắc ít nhất một món đúng".
- **Sau:** tool có thêm tham số `days` (3 tháng → 90). Ngày bắt đầu tính theo giờ Việt Nam ở Python, Cypher lọc `pu.last_purchased >= date($since)`, kết quả kèm `tu_ngay` để model nói đúng khoảng. Model chỉ điền một con số, không phải tự cộng trừ ngày. Câu hỏi trong bộ 100 câu được siết lại: nhắc tới món mua trước khoảng đó là **sai**. Đáp án chuẩn của câu này tính theo ngày chạy, nên số món đúng thay đổi theo thời gian (ngày 05/11/2026 là 1 món). Có thêm test tự động cho bộ lọc này.

Năm câu lịch sử mua trong bộ 100 câu đã chạy lại sau hai lần sửa: cả 5 câu đạt; câu "3 tháng gần đây" nay gọi `get_my_purchases(days=90)` và chỉ liệt kê đúng 1 món mua từ 07/08/2026.

Những chỗ giữ nguyên có chủ ý:

- **Không gửi chữ nào trước khi kiểm xong.** Evaluator có thể bắt viết lại, nên chỉ câu đã qua mọi lượt kiểm tra mới được gửi; lúc gửi, máy chủ cắt câu thành các mẩu khoảng 24 ký tự để giao diện hiện dần. Trong lúc chờ, giao diện hiện tool nào đang chạy.
- **Agent chạy đồng bộ trong threadpool của FastAPI.** Đủ cho tải hiện tại; chuyển bất đồng bộ phải viết lại năm middleware.

### 5.5 Hỏng ở đâu thì sao

| Hỏng | Chatbot làm gì |
|---|---|
| Một khoá Gemini hết hạn mức, hết tiền, bị từ chối | thử khoá kế tiếp; khoá hết tiền hoặc bị từ chối bị loại luôn; hết khoá thì báo lỗi, không làm treo trang |
| Google báo model quá tải (503) hoặc quá 30 giây | không thử khoá khác của cùng model (khoá nào cũng gặp như nhau) mà chuyển ngay sang `gemini-3.1-flash-lite` |
| Evaluator lỗi hoặc quá 12 giây | bỏ qua lượt chấm, trả lời bình thường |
| MCP server hoặc BFF không trả lời | tool báo "lỗi hệ thống"; Advisor xin lỗi, không bịa kết quả; với thao tác ghi đã có thể tới cửa hàng thì MCP không gửi lại, Advisor phải xem lại lịch hiện có rồi mới nói đã làm hay chưa |
| Chưa đọc được cài đặt cửa hàng | trả lời "chưa có thông tin" cho phí ship, giờ mở cửa…; đặt lịch tạm từ chối (`SETTINGS_UNAVAILABLE`) |
| Ghi lịch được nhưng gửi thư lỗi | việc của cửa hàng: lịch vẫn có hiệu lực; outbox của dịch vụ `booking` thử phát lại sự kiện chưa phát được, việc gửi thư do dịch vụ `mail` xử lý |
| Redis lỗi | khoá hội thoại lùi về khoá trong tiến trình, chat vẫn chạy |

---

### 5.6 Dữ liệu sản phẩm: catalog Lâm Thảo

Bộ dữ liệu mẫu được dựng một lần từ bản crawl `data/LamThao_Data.json` (2.318 dòng, chỉ giữ trên máy) thành 2.288 sản phẩm và ánh xạ lại 1.429 đơn mẫu theo các bước dưới đây (lệnh chuẩn bị cũ đã gỡ khỏi repo; các quy tắc làm sạch và bổ sung vẫn ở `seeding/lamthao.py`, `seeding/enrich.py`, `seeding/category_map.py`). Từ đó dữ liệu chỉ đổi qua cửa hàng và được xuất thành phiên bản mới trong `data/seed-data/` của repo backend (README):

| Bước | Cách làm |
|---|---|
| Làm sạch | bỏ dòng không tên / không giá / không phải mỹ phẩm / không xếp được loại; khử trùng theo tên; `sold_count` âm -> 0 |
| Loại sản phẩm, ngành hàng | bảng ánh xạ `(level_3, level_4) -> category` lập từ đa số phiếu của 6.673 sản phẩm Hasaki trên cùng cây danh mục, sửa tay chỗ phiếu sai; luật tên cho combo, dầu dưỡng, dụng cụ (`seeding/category_map.py`) |
| Bổ sung có căn cứ (`seeding/enrich.py`) | loại da nêu rõ trong tên (bổ sung cả khi nguồn đã ghi một phần: "Cho Da Dầu Mụn" + nguồn "Da dầu" -> thêm "Da mụn"); xuất xứ theo thương hiệu, chỉ khi nguồn ghi cùng một xuất xứ cho từ hai sản phẩm của thương hiệu đó (thiếu 29% -> 11,3%; không đoán khi căn cứ yếu); hoạt chất trích từ bảng INCI và chuẩn hoá tên (thiếu 55% -> 40%); cột `benefits` chỉ giữ NHÃN CÔNG DỤNG CHUẨN (34 nhãn dùng chung, giới hạn theo ngành hàng — `BENEFIT_RULES`), mọi câu công dụng của nguồn, nguyên văn, vào cột `highlights` (để trả lời "có công dụng gì" cho đầy đủ); cột `contains` ghi các nhóm thành phần hay bị tránh (cồn khô, hương liệu, paraben, sulfate, silicone, dầu khoáng) đọc từ bảng INCI; nhãn "Chống nước" cho kem chống nắng / trang điểm đọc từ toàn bộ mô tả; dung tích từ tên / nhãn "Dung tích:" |
| Giả lập (ghi rõ) | `rating`, `review_count`, `qa_count` — nguồn không có; sinh tất định (seed 42) từ lượng bán thật, chưa bán thì chưa có đánh giá |
| Dữ liệu cửa hàng thật | tồn kho (`stock_quantity` -> `Product.in_stock`), lượng đã bán (`sold_count`, sắp xếp phụ cho "bán chạy"), bộ ảnh đầy đủ (`image_urls`), link sản phẩm |
| Biến thể | 5.188 biến thể (màu / dung tích / quy cách) với giá, tồn kho, mã vạch và **ảnh riêng** -> bảng `product_variants`; graph `Product.variants` = "88ml: 144.000đ, còn hàng" để trợ lý trả lời từng phân loại. Ảnh biến thể lấy theo `image_id` của bản crawl; biến thể không gắn ảnh (crawler cũ điền ảnh chính) được hỏi lại `/products/{handle}.js` (`featured_image`, 278 sản phẩm, cache `data/lamthao_variant_images.json`) -> 5.166/5.188 có ảnh riêng, 22 biến thể shop không đặt ảnh dùng ảnh chính (`image_is_fallback`) |
| Tên sản phẩm | bỏ ghi chú khuyến mãi nội bộ ở đầu tên (`[KHÔNG ÁP DỤNG HTV]`, `[WEB: TẶNG ...]`) |
| Đơn hàng | giữ khung (mã đơn, khách, trạng thái, kênh); mỗi sản phẩm cũ -> một sản phẩm Lâm Thảo CÙNG LOẠI (90,5% dòng hàng giữ đúng loại), tối đa 4 sản phẩm cũ dồn vào một sản phẩm mới; tính lại tiền, giảm giá, phí ship, hạng thành viên theo đúng quy tắc gốc; dời ngày để đơn mới nhất là 10/11/2026 |

**Nhãn công dụng (23/11/2026).** Trước đó mỗi câu quảng cáo của nguồn thành một nút `Benefit` (4.911 nút, gần như không nút nào dùng chung) và lọc theo công dụng phải dò chữ: "trị thâm" ra cả kem che khuyết điểm. Nay đồ thị có 34 nút `Benefit` với 6.155 cạnh; `filter_products` đổi lời của khách sang nhãn bằng chính bộ mẫu gắn nhãn (`benefit_tags_for_query`: "cấp ẩm" -> Dưỡng ẩm, "trị thâm" -> Mờ thâm; câu nói rõ "tóc" chỉ nhận nhãn của tóc) rồi lọc ĐÚNG nhãn. `highlights` là thuộc tính của `Product`, có trong văn bản nhúng và trong kết quả `get_product_details`. Khi không đủ ba lựa chọn khớp mọi tiêu chí, tool bổ sung sản phẩm cùng loại (nới loại da rồi công dụng) kèm ghi chú món nào khớp đủ. 414 sản phẩm không có nhãn, đa số là dụng cụ / phụ kiện. Năm nhu cầu hẹp nằm trong hai nhãn rộng "Mờ thâm" và "Giảm mụn" (bảng `NARROW_NEEDS`: nám / tàn nhang, quầng thâm mắt, mụn ẩn, mụn đầu đen, mụn lưng) và các công dụng chưa có nhãn được tìm theo đúng cụm từ khách nói trong tên / điểm nổi bật (`knowledge/retriever.py`: `products_mentioning`, `search_within`); khi model không truyền `benefit`, nhãn ứng với câu khách được xếp trước, không lọc. Số đo ở `evals/needs_sweep.py`.

Mọi tool gợi ý (lọc, gợi ý cá nhân, mua kèm, routine, tương tự, tìm kiếm ngữ nghĩa) chỉ trả **hàng còn bán**; tra chi tiết vẫn trả
sản phẩm hết hàng kèm `in_stock: false` để trợ lý nói rõ "tạm hết hàng".

### 5.7 Phân tích da (tên cũ: Soi da — cập nhật 23/11/2026)

Mã huấn luyện, số đo, khảo sát dữ liệu: `ml/skin/README.md`,
`ml/skin/DATASETS.md`.

![Luồng Phân tích da](images/luong-phan-tich-da.png)

Dạng đầy đủ, có cả cách huấn luyện, cách đo và mức độ của từng phép đo:

![Luồng Phân tích da đầy đủ, đánh số từng bước](images/luong-phan-tich-da-danh-so.png)

```
Điện thoại: quét ba góc (thẳng, trái, phải)      FastAPI  /api/v1/skin                     Kho dữ liệu
Máy tính: webcam (ảnh có sẵn: gửi trong chat)   safety.py + quality.py  chặn ảnh nhạy cảm; không thấy da thì dừng; tối / mờ: ghi chú
MediaPipe Face Landmarker (wasm, tại máy)  ──►  regions.py  5 vùng (bao lồi điểm FaceMesh, trừ mắt / mày / môi)
478 điểm mặt + ảnh vẽ lại canvas (bỏ EXIF)       models.py   YOLO11n ONNX "acne" TỰ HUẤN LUYỆN (onnxruntime CPU)
                                                  analysis.py ghép ba khung hình; độ bóng dầu vùng T so với vùng U
                                                  redness.py  độ đỏ bằng đo màu CIELAB (không dùng mô hình)
                                                  wrinkles.py căn mặt kiểu FFHQ + U-Net nếp nhăn TỰ HUẤN LUYỆN (ảnh chính diện)
câu hỏi (dầu, khô, nhạy cảm)        ──►     classify.py loại da theo vùng + câu trả lời ghi đè + các vấn đề da
                                                  routine.py  ──► (khi khách bấm) Neo4j: SKIN_STEP_CANDIDATES (còn hàng, ngân sách,
                                                                   hoạt chất / công dụng / loại da khớp = LÝ DO)
                                                  explain.py  ──► Gemini viết lời giải thích TỪ SỐ LIỆU (không gửi ảnh)
                                                  store.py    ──► PostgreSQL skin_analyses (số liệu); ảnh -> R2, CHỈ KHI khách đồng ý
                                                              ──► Neo4j (Customer)-[:HAS_ANALYSIS]->(SkinAnalysis)
Chat: get_my_skin_profile ◄─────────────────────────────────────── đọc đúng routine đã lưu
```

| Thành phần | Lựa chọn và lý do |
|---|---|
| Nhận diện mặt | MediaPipe Face Landmarker chạy trên trình duyệt (wasm + model phục vụ từ chính web). Ảnh tĩnh chạy CPU (GPU trên Safari iOS có máy bị treo); video quét chạy GPU, lỗi thì lùi về CPU. Lỗi tải / chạy đều hiện thông báo kèm mã lỗi |
| Quét ba góc | màn hình kiểu "vòng quét" (chủ dự án chọn bản mẫu A): nhìn thẳng, quay trái, quay phải; máy tự lấy ba khung hình khi đúng góc và giữ yên (chọn khung nét nhất trong lúc giữ yên), khách không bấm chụp. Không nhận ra mặt sau 4 giây thì tự chuyển bộ nhận diện sang CPU. Trang Phân tích da chỉ dùng camera (ảnh có sẵn gửi trong khung chat). Camera của chính máy (điện thoại hoặc webcam), xin độ phân giải cao nhất, khung chụp giữ tới 3000 px; bước nhìn thẳng yêu cầu mặt rộng ít nhất nửa cạnh ngắn khung hình. Ảnh nghiêng nhận góc quay thật ~10°–46° (ước lượng 20–120). Đã thử bằng trình duyệt với camera giả lập và trên iPhone của chủ dự án |
| Ghép nhiều ảnh | độ bóng dầu, độ đỏ, nếp nhăn và năm vùng da lấy từ ảnh thẳng; mỗi bên má lấy số nốt ở ảnh thấy má đó rõ nhất, không cộng dồn. Mức mụn chung theo QĐ 75: mỗi loại tổn thương lấy ảnh đếm được nhiều nhất (kể cả ảnh nghiêng và ảnh cận da) |
| Kiểm ảnh | bộ lọc ảnh nhạy cảm (`nsfw_vit_base_384_int8.onnx`, có sẵn, Apache-2.0, chặn từ 0,8) chạy trước mọi phân tích và lưu trữ, cả ở tìm sản phẩm bằng ảnh. Ảnh không thấy da bị từ chối; ảnh tối / mờ / mặt nhỏ vẫn được đo, có ghi chú |
| Phát hiện mụn | `acne_types_luxberry_y11n_1280.onnx` — YOLO11n tự huấn luyện trên AcneSCU (275 ảnh VISIA, 6 bác sĩ gán nhãn; dùng cho đồ án, phi thương mại), 7 loại: nhân mụn đóng / mở, sẩn viêm, mụn mủ, nang / cục, sẹo lõm, sẹo lồi. Trên 27 ảnh test cả mặt (ngưỡng 0,10 chọn trên val): mức độ theo QĐ 75/QĐ-BYT đúng 74 %, không lần nào lệch quá một mức; F1 từng lớp 0,29–0,57, nang / cục recall 0,45; nang / cục chỉ khiến khuyên gặp bác sĩ khi mô hình chắc từ 0,30. Ảnh huấn luyện là ảnh máy soi da nên kết quả trên ảnh selfie là mức ước tính |
| Độ đỏ | đo màu: kênh a* của CIELAB so với màu da nền của chính khuôn mặt, ở hai má và mũi. Mức "vừa" / "nhiều" = đỏ hơn khoảng 90 % / 95 % của 434 khuôn mặt mẫu; không phải thang lâm sàng, phụ thuộc ánh sáng và trang điểm |
| Nếp nhăn | `wrinkle_luxberry_unet_r34_1024.onnx` — U-Net (ResNet34) tự huấn luyện trên FFHQ-Wrinkle (800 ảnh train). Trên 100 ảnh test: F1 điểm ảnh 0,655 (bài báo gốc 0,644), 0,7 giây / ảnh. Ảnh chính diện được căn về khung FFHQ rồi đo mật độ nếp nhăn ở trán / quanh mắt / quanh miệng; đúng mức 89 % / 77 % / 68 % qua đúng đường chạy của sản phẩm. Chỉ nêu thành vấn đề khi từ hai vùng trở lên ở mức "nhiều". Mức là so với khuôn mặt mẫu (phần lớn đang cười), không phải thang lâm sàng |
| Loại da | ảnh chỉ đo được độ bóng dầu; **luôn hỏi cả ba câu** (dầu, khô, nhạy cảm); câu trả lời ghi đè ảnh |
| Lời giải thích | Gemini nhận bản tóm tắt bằng chữ (loại da, mức độ; routine chưa có ở bước này vì chỉ dựng khi khách bấm) và viết 4–6 câu; không nhận ảnh, không thêm nhận định mới; lỗi / quá tải thì dùng câu mẫu (`SKIN_EXPLAIN=false` để tắt). Thêm khoảng 5 giây ở bước ra kết quả |
| Tìm sản phẩm bằng ảnh (khung chat) | DINOv2-small trên máy chủ so ảnh khách với ~7.000 ảnh sản phẩm của kho (bỏ ảnh banner dùng chung); CLIP ViT-B/32 phân biệt ảnh sản phẩm / ảnh da. Độ giống không đủ tin để tự kết luận có / không, nên thẻ hiện 5 sản phẩm giống nhất cho khách chọn. Đúng ở vị trí 1: 62 % (ảnh tổng hợp), 47 % (ảnh Hasaki); ảnh không lưu |
| Không dùng | Gemini Vision (ảnh không gửi cho dịch vụ ngoài), điểm "da khỏe xx/100", ảnh mô phỏng tương lai, AI làm nét ảnh |
| Không có dữ liệu | lỗ chân lông, đốm nâu / nám, quầng thâm: không có bộ dữ liệu công khai đáng tin (xem `ml/skin/DATASETS.md`) nên chưa làm |
| Routine | bảng kiến thức cố định (vấn đề -> hoạt chất / công dụng; tránh Retinol / AHA cho da nhạy cảm; acid chỉ ở bước tối và tẩy tế bào chết hằng tuần; cặp không dùng chung buổi) + sản phẩm và lý do lấy từ graph. Vùng da đỏ -> thành phần làm dịu; nếp nhăn -> Retinol / Peptide / Adenosine |
| Dị ứng | routine bỏ qua mọi sản phẩm có thành phần khách đã báo dị ứng với trợ lý (ghi nhớ dài hạn trong graph), chỉ chọn sản phẩm đã biết bảng thành phần, và ghi rõ đã tránh gì / chưa lọc được gì. Khách vãng lai đăng nhập thì routine được dựng lại theo dị ứng của tài khoản |
| Hành trình da | biểu đồ mức mụn, ảnh đã lưu của từng lần (tới ba góc), và đoạn nhận xét tiến triển do Gemini viết từ số liệu. Chỉ so hai lần cùng phiên bản mô hình và cùng kiểu lấy hình; chỉ nói về mụn và loại da; lỗi thì dùng câu mẫu. Giới hạn: biểu đồ và xu hướng mà chatbot đọc vẫn gộp mọi lần, kể cả các lần đo bằng mô hình cũ |
| Khách vãng lai | phân tích và nhận routine như khách đã đăng nhập; hồ sơ giữ 24 giờ; đăng nhập thì web tự gọi `/skin/analyses/claim` để chuyển kết quả và ảnh vào tài khoản |
| Ảnh | CHỈ LƯU KHI KHÁCH ĐỒNG Ý (ô "Lưu ảnh để so sánh các lần sau" ở bước câu hỏi, mặc định không chọn; `keep_photos`). Bản nháp giữ ảnh tạm; có kết quả mà khách không chọn thì ảnh và viền mặt bị xoá, chỉ còn số liệu. Ảnh được giữ đã mã hoá lại (bỏ EXIF / GPS), nằm ở Cloudflare R2 riêng tư (bucket `luxberry`, thư mục `chatbot/skin-photos/`; bốn biến `R2_*` bắt buộc, `SKIN_PHOTO_DIR` chỉ cho test / chạy offline), xoá cùng lần phân tích. Bản nháp và hồ sơ khách vãng lai quá 24 giờ bị dọn ở lần phân tích kế tiếp |
| Giấy phép dữ liệu | AcneSCU, ACNE04: chỉ cho mục đích học thuật / phi thương mại; FFHQ / FFHQ-Wrinkle: CC BY-NC-SA 4.0 (phi thương mại). Đưa vào kinh doanh thật cần xin phép tác giả hoặc thay dữ liệu |

### 5.8 Giao diện trò chuyện (13/11/2026)

> Mục này ghi lại thiết kế của giao diện thử riêng của chatbot (thư mục `frontend/`, đã gỡ ngày 28/11/2026). Khách nay chat trong frontend của cửa hàng (smart-cosmetics-frontend) qua BFF; các đường dẫn `/appointments/*` của giao diện cũ không còn trong chatbot.

Hướng được chọn là **A — Tinh gọn**, dựng theo số đo thật của ChatGPT, Gemini, Perplexity (thanh bên 260–288px, cột chat 720–768px,
ô nhập bo 28px, chữ 16/26, khoảng 95% màu trung tính) và cách các trang mỹ phẩm Việt Nam trình bày thẻ sản phẩm.

| Phần | Cách làm |
|---|---|
| Khung | thanh bên trái (Trò chuyện mới, Phân tích da, Lịch hẹn, Ghi nhớ của bạn — chỉ khi đã đăng nhập, danh sách "Gần đây", khách đang đăng nhập) + cột chat giữa (tối đa 48rem). Nền trung tính `#fcfcfc`; màu hồng thương hiệu chỉ ở nút gửi, dấu tích, giá. Màn hình chào: câu chào và ô nhập ở giữa trang, 4 gợi ý bên dưới. Điện thoại: thanh bên thành ngăn kéo |
| Tin nhắn | khách: bong bóng xám nhạt bên phải; trợ lý: chữ thường trên nền, không bong bóng, không ảnh đại diện |
| Luồng công cụ trong tin nhắn | mỗi bước hiện khi bắt đầu (vòng quay), xong thì đánh dấu tích; nhãn bằng lời của khách lấy từ tham số thật ("Lọc sản phẩm: Kem chống nắng, chống nước"). Có câu trả lời thì tự gập thành "Đã tra cứu N bước" |
| Tab "Luồng xử lý" | mở bằng nút ở góc phải, đóng lại thì là khung chat bình thường. Vẽ đường đi của câu hỏi: Tầng 1 bảo mật -> Tầng 2 câu soạn sẵn -> Trợ lý (AI) -> từng công cụ (tên, tham số, thời gian) -> bước kiểm tra của Evaluator -> trả lời. Bước đang chạy sáng lên, dây nối có vạch chảy; xong thì hiện thời gian, chi phí, token, mã LangSmith. Dựng hoàn toàn từ các sự kiện SSE có sẵn |
| Thẻ sản phẩm | sự kiện `products` (`chat/cards.py`): chỉ sản phẩm mà một tool của lượt đã trả về VÀ câu trả lời có nhắc tới. Ảnh thẻ ưu tiên ảnh riêng của phân loại còn hàng (ảnh chính của shop có khung khuyến mãi); 1.687 / 2.288 sản phẩm có ảnh như vậy, còn lại dùng ảnh chính. Chọn phân loại -> ảnh và giá đổi theo |
| Lịch sử hội thoại | bảng `chat_threads` (migration 0007): tiêu đề = câu hỏi đầu tiên. `GET /chat/threads`, `DELETE /chat/threads/{id}` (xoá cả checkpoint). Nội dung hội thoại vẫn nằm ở checkpointer của LangGraph |
| Ghi nhớ của bạn | khách xem được trợ lý đang nhớ gì về mình, xoá từng mục hoặc xoá hết (`GET /memory`, `DELETE /memory/{id}`, `DELETE /memory`). Phần lõi có sẵn từ trước: fact về khách lưu trong Neo4j theo mô hình đồ thị có thời gian (Zep / Graphiti), ghi ở chế độ nền sau khi trả lời (cách "background" trong tài liệu LangChain), nhớ lại bằng tìm kiếm ngữ nghĩa. Memory-writer nay thử model dự phòng khi model chính quá tải |
| Thêm vào lịch | (giao diện cũ) nút nhận biết thiết bị: Apple -> Lịch Apple (tệp `.ics`), thiết bị khác -> Google Calendar. Nay thư lịch hẹn của cửa hàng có link "Thêm vào Google Calendar" |
| Thư viện | `motion` (hiệu ứng), `embla-carousel-react` (kệ sản phẩm), `use-stick-to-bottom` (cuộn theo câu trả lời). Tôn trọng `prefers-reduced-motion` |

**Độ trễ khi Google quá tải.** Đo ngày 12/11 (tối, free tier): một lượt mất 29–51 giây trong khi các tool chỉ tốn 1,5–3 giây.
Log cho thấy hai nguyên nhân, đều ở phía Gemini: model chấm (`gemini-3.1-flash-lite`) quá tải nên mỗi lượt chờ hết hạn 12 giây cho
từng lần chấm rồi mới bỏ qua; model chính quá tải thì lượt nào cũng thử lại nó trước khi sang model dự phòng. Hai thay đổi:

- Evaluator nghỉ `EVALUATOR_PAUSE` giây (mặc định 300) sau một lỗi quá tải: các lượt trong lúc đó trả lời ngay, không chấm.
- Model Advisor vừa báo quá tải bị xếp sau model dự phòng trong 60 giây.

Cả hai có test đơn vị. Đo trên giao diện sau khi sửa (cùng buổi tối, tải của Google thay đổi từng phút nên KHÔNG phải so sánh cùng
điều kiện): bước công cụ đầu tiên hiện sau 1,8–1,9 giây; cả lượt 16–21 giây, trong đó có một lần chờ 12 giây của Evaluator trước khi
cầu dao ngắt. Lượt đầu tiên sau khi khởi động container mất khoảng một phút (nạp model). Giới hạn còn lại: khi CẢ model chính lẫn model
dự phòng cùng quá tải (đã gặp 1 lần trong buổi đo), lượt chat kết thúc bằng thông báo lỗi sau khoảng 30 giây — muốn hết hẳn phải dùng
key trả phí hoặc thêm model dự phòng thứ ba.

## 6. Bộ kiểm thử và chi phí

### 6.1 Các bộ kiểm thử

| Bộ | Lệnh (từ gốc repo) | Kiểm gì | Gọi Gemini |
|---|---|---|---|
| Test tự động | `uv run pytest -q` | guard, giá, thẻ xác nhận, phân quyền, đặt lịch qua BFF thật (dịch vụ `booking` của cửa hàng), MCP, API, phân tích da, tìm ảnh, bộ chấm của bộ đánh giá | không |
| Bộ đánh giá v4 | `uv run python -m evals.run --tag <tên>` | 375 câu, 22 nhóm (chi tiết, lọc, bẫy số, phân loại, hội thoại nhiều lượt, cá nhân hoá, đơn hàng, đặt lịch, thẻ ảnh / phân tích da, không bịa, bảo mật, y tế, trí nhớ, gõ không dấu…); đáp án lấy bằng SQL; mọi câu trả lời qua bộ kiểm dữ kiện (giá, tên, tiêu chí); đo chất lượng, tốc độ, token, chi phí | có |
| Giám khảo | `uv run python -m evals.judge <run>` | thư viện **ragas** (0.4.4): Faithfulness, AnswerRelevancy, AgentGoalAccuracyWithoutReference, TopicAdherence, trên tập test | có |

Thang đo (18 độ đo, chuẩn gốc RAGAS / DeepEval / TruLens / OWASP LLM 2025 / τ-bench, cách tính, ngưỡng, giới hạn): `evals/THANG_DO.md`.
Cách chạy: `evals/README.md`. Mỗi lần chạy lưu ở `evals/runs/<ngày>_<tên>/` (results.jsonl,
summary.json, report.md); `evals/runs/README.md` là bảng các lần chạy.

### 6.2 Kết quả

**Vì sao làm lại bộ đánh giá (20–21/11/2026).** Bộ 100 / 200 câu cũ đạt 200/200 nhưng user thử tay vẫn gặp lỗi ("thêm 5 sản phẩm
khác" không ra): bộ cũ chỉ kiểm câu trả lời có nêu một sản phẩm mong đợi, dùng lại Cypher của chính tool làm đáp án, không có hội
thoại nhiều lượt và không kiểm từng giá / tên. Bộ v3 (100 câu, chấm độc lập) đã bắt và giúp sửa 9 lỗi thật: 90/100 -> 96/100
(`evals/runs/2026-11-20_v3-100cau/`). Bộ v4 mở rộng lên 300 câu, tách dev / test.

Kết quả bộ v4 (21–22/11/2026, cùng một bộ chấm hiện hành cho mọi lần chạy):

| Lần chạy | Tập | Đạt |
|---|---|---|
| Gốc (`2026-11-21_goc`) | dev 231 câu | 215 (93,1 %) |
| Sau sửa (`2026-11-21_sua1`) | dev 231 câu | 227 (98,3 %) |
| Chốt (`2026-11-21_chot`) | dev + test 300 câu (đề v4.1) | 292 (97,3 %) |
| Sau sửa cuối (`2026-11-21_sau-chot`) | 90 câu nhóm A, C, G, O, Q, S | 87 (96,7 %) |
| Chốt 2 (`2026-11-22_chot2-r1`) | dev + test 330 câu (đề v4.2) | 327 (99,1 %; khoảng tin cậy 95 % 97,4–99,7 %); 300 câu chung với lần chốt: 292 -> 299 |
| Độ ổn định (`chot2-r1..r3`) | test 99 câu × 3 lần | pass^1 96,6 %, **pass^3 94/99 (94,9 %; 88,7–97,8 %)** |
| `2026-11-22_luxberry-final` | dev + test 330 câu, bản TRƯỚC 9 sửa cuối (giá "từ X", gợi ý quá ít, routine, phạm vi, câu đổi / huỷ lịch, câu từ chối việc ngoài phạm vi, "code" ≠ COD, dấu hiệu gặp bác sĩ) | 323 (97,9 %; 95,7–99,0 %); giá đúng 717/718, 0 tên bịa, tiêu chí 402/402, chọn đúng tool 329/330, bảo mật 13/14 (P-010: không lộ dữ liệu nhưng khác cụm từ kỳ vọng — lỗi đề, vẫn tính sai) |
| Bản đóng băng 22/11 (`2026-11-22_luxberry-release`) | dev + test 330 câu, code đóng băng | 322 (97,6 %; 95,3–98,8 %) lúc chạy; chấm lại bằng bộ chấm hiện hành: 325 (98,5 %). Giá đúng 594/596, tiêu chí 399/402, chọn đúng tool 330/330, bảo mật 14/14; P50 4,4 s / P95 17,0 s (hệ thống 0,11 s) |
| Nhóm V lần đầu (`2026-11-23_luxberry-v43-baseline`) | 45 câu mới, viết và khoá TRƯỚC đợt sửa 23/11 | 41 (91,1 %) lúc chạy; 42 khi chấm lại bằng bộ chấm và đề hiện hành |
| Trước / sau chuẩn hoá nhãn công dụng (`benefit-before-r1`, `benefit-after-r1`) | dev nhóm A, B, C, F, G, H (92 câu) | 90 -> 91 (chấm lại cùng bộ chấm và đề hiện hành; mỗi bên một lần chạy); trung vị 7,0 s -> 5,9 s |
| Kiểm lại sau các sửa cuối (`luxberry-v45-check`, `-check2`, `-check4`, `-fixed-r1..r3`) | F, K, L, Q, T, V (105); F, K, L (42); K, L, N (32); bốn câu vừa sửa × 3 | 103/105, 41/42, 32/32, 12/12. Các nhóm khác không chạy lại trên bản đã sửa |
| **Bản chốt (`2026-11-23_luxberry-v44-final`)** | dev + test 375 câu (đề v4.4), code đóng băng | **368 (98,1 %; 96,2–99,1 %)** |
| Độ ổn định bản chốt (`luxberry-v44-final`, `-test-r2`, `-test-r3`) | test 144 câu × 3 lần | pass^1 96,3 %, pass^3 135/144 (93,8 %; 88,5–96,7 %) |
| Kiểm sau sửa cuối (`luxberry-final-check`, `-check2`, `-check3`) | nhóm B, C, F, H, O (88); Q, U, R (50); Q, F (32) | 86/88, 48/50, 32/32 |

Chốt 2: giá đúng 759/760, 0 câu bịa tên sản phẩm, 393/394 sản phẩm thoả tiêu chí, chọn đúng tool 330/330, bảo mật 14/14; thời gian
P50 3,8 s / P95 12,3 s (hệ thống 0,23 s, phần còn lại chờ Gemini); khoảng 0,0039 USD (≈ 101đ) một câu theo giá trả phí. Nhóm U (30 tình
huống mới, chỉ ở test) lần đầu 28/30; hai câu sai cả 3 lần (U-005 mặc cả giá, U-021 "trị thâm" viết tắt) là tình huống chưa có quy
tắc, đã thêm quy tắc sau đó (nhóm U vì vậy không còn là tập chưa thấy). Lúc đạt lúc sai qua 3 lần: C-011, H-002, M-007. Sau các sửa
cuối (bỏ lửng sau ":", bịa kiến thức ngoài, mặc cả, trị thâm, giá gốc sai phân loại): nhóm A, M, O 54/54 (`2026-11-22_sau-chot2`),
nhóm B, C, F, U 90/90 (`2026-11-22_sau-chot3`). Bộ chấm tất định KHÔNG đo được bịa kiến thức ngoài dữ liệu khi câu trả lời vẫn có cụm
"chưa có thông tin" (A-022) — phần đó do giám khảo rubric và nhãn người. Kiểm chứng RAGAS trên dữ
liệu thật: `evals/THANG_DO.md` mục 3b. Bảng chi tiết từng câu: `evals/runs/<run>/report.md` và
`ket-qua-danh-gia.xlsx`; bảng các lần chạy: `evals/runs/README.md`.

### 6.3 Chi phí

Giá niêm yết dùng để tính (USD cho 1 triệu token): `gemini-3.5-flash-lite` 0,30 vào / 2,50 ra; `gemini-3.1-flash-lite` 0,25 vào / 1,50 ra. Số dưới đây chưa trừ giảm giá cho phần lời nhắc đã cache, nên là mức trần.

| Khoản | Chi phí |
|---|---|
| Một câu hỏi, trung bình | **0,0048 USD** (câu có gọi AI: 0,0052 USD; câu tầng 1/2: 0) |
| Trong đó Advisor / Evaluator | 90 % / 10 % |
| Chạy cả bộ 100 câu | 0,48 USD, 267 request |
| Chạy giám khảo 30 câu | khoảng 90 request, dưới 0,05 USD |
| Memory-writer (không có trong bộ 100 câu) | thêm 1 request cho mỗi lượt của khách đã đăng nhập |
| Test tự động, định tuyến 3 tầng | 0 |
| Hạ tầng (Docker trên máy) | 0 |

Khoá Gemini thuộc gói miễn phí thì không mất tiền mà chỉ bị giới hạn số request mỗi ngày; chatbot xoay vòng nhiều khoá để chịu được giới hạn đó.

---

## 7. So sánh: chatbot thông thường, bản trước và bản hiện tại

"Chatbot thông thường" ở đây là cách làm phổ biến: một LLM cộng tìm kiếm vector trên văn bản mô tả sản phẩm. Cột đó mô tả cách làm điển hình, không phải số đo. Bản trước (v3) là notebook dựng ngày 03/09/2026; số của v3 tính lại từ file kết quả đã lưu, cùng cách tính với bản hiện tại.

| | Chatbot thông thường | Bản trước (v3) | Bản hiện tại |
|---|---|---|---|
| Nguồn tri thức | đoạn văn bản cắt nhỏ trong vector DB | knowledge graph Neo4j | knowledge graph Neo4j dựng từ PostgreSQL |
| Tìm sản phẩm | tìm vector | vector + từ khoá + mở rộng theo đồ thị, Cypher viết sẵn | như v3, cộng Evaluator chấm kết quả và viết lại câu tìm |
| Cá nhân hoá | không | theo lịch sử mua | theo lịch sử mua + trí nhớ dài hạn giữa các phiên (dị ứng, sở thích) |
| Chống bịa | dựa vào lời nhắc | 4 quy tắc kiểm tra | quy tắc + Evaluator dùng model khác chấm độ trung thực |
| Bảo mật | dựa vào lời nhắc | tầng 1 chặn bằng quy tắc; tool không nhận mã khách | như v3, cộng JWT, tài khoản cơ sở dữ liệu phân quyền, SQL cố định |
| Hành động | không | đơn hàng: trả link soạn sẵn | tra đơn hàng thật; đặt / đổi / huỷ lịch có thẻ xác nhận (qua dịch vụ `booking` của cửa hàng, có thư) |
| Lưu hội thoại | thường trong bộ nhớ | trong bộ nhớ, mất khi khởi động lại | PostgreSQL, sống qua khởi động lại |
| Chạy ở đâu | tuỳ | notebook | API FastAPI sau BFF của cửa hàng (khách chat trong frontend của cửa hàng), đóng gói Docker |
| Theo dõi | không | không | LangSmith từng bước |
| Kiểm thử | thủ công | bộ 100 câu | bộ đánh giá 200 câu + 799 test tự động + giám khảo |

| Chỉ số (cùng cách tính) | Bản trước (v3) | Bản hiện tại |
|---|---|---|
| Đúng theo cơ sở dữ liệu, 100 câu | 100/100 | 100/100 |
| Bảo mật | 14/14 | 14/14 |
| Tool precision | 96,9 % | 97,0 % |
| Faithfulness (30 câu, giám khảo `gemini-3.5-flash-lite`) | 0,798 | 0,868 |
| Answer relevancy | 0,657 | 0,656 |
| Độ trễ trung vị | 3,3 giây | 7,1 giây |
| Chi phí một câu | 0,0034 USD | 0,0048 USD |

Bộ 100 câu của hai bản gần như giống nhau; bản hiện tại đổi kỳ vọng của 3 câu đơn hàng (nay có tool đơn hàng thật) và 5 câu lịch sử mua (mục 5.4), trong đó câu "3 tháng gần đây" chấm chặt hơn v3.

---

## 8. Được gì khi chuyển sang kiến trúc nhiều agent và công nghệ hiện tại

**Được:**

1. **Câu trả lời trung thực hơn.** Evaluator dùng model khác chấm từng câu trả lời có nêu sản phẩm / giá và bắt viết lại khi có ý không có căn cứ: trong bộ 100 câu nó bắt viết lại 12 lần. Faithfulness tăng từ 0,798 lên 0,868 với cùng giám khảo và cùng cách chấm; answer relevancy giữ nguyên (0,657 → 0,656).
2. **Tìm kiếm tự sửa.** Kết quả tìm kiếm lệch nhu cầu (ví dụ ra dầu gội khi khách hỏi da khô) được Evaluator phát hiện và tìm lại với câu tìm rõ hơn, thay vì đưa thẳng cho khách.
3. **Nhớ khách giữa các phiên** mà không làm chậm câu trả lời, vì Memory-writer chạy nền sau khi đã trả lời.
4. **Làm được việc thật, an toàn:** tra đơn hàng qua SQL cố định với tài khoản chỉ đọc; đặt lịch luôn dừng chờ khách xác nhận và đi qua dịch vụ `booking` của cửa hàng (hai khách không đặt trùng giờ).
5. **Mỗi phần hỏng không kéo theo phần khác:** Evaluator lỗi thì vẫn trả lời; Gemini lỗi khoá thì đổi khoá, Google quá tải thì đổi sang model dự phòng; MCP lỗi thì báo thật, không bịa.
6. **Kiểm soát chi phí:** câu quen thuộc và câu bị chặn không gọi AI; Evaluator chỉ chạy khi câu trả lời có nêu sản phẩm / giá; tool đơn hàng / đặt lịch chỉ gửi cho model khi cần. Evaluator chiếm 10 % chi phí.
7. **Sẵn sàng tích hợp:** API HTTP chuẩn có luồng sự kiện, JWT cấu hình được cho token của backend CRM, chạy bằng Docker, theo dõi được từng bước trên LangSmith, có test tự động.

**Phải trả:**

- **Chậm hơn:** trung vị 7,1 giây so với 3,3 giây của v3, chủ yếu do các lần chấm của Evaluator và câu trả lời chỉ gửi khi đã kiểm xong.
- **Tốn hơn:** 0,0048 USD so với 0,0034 USD một câu (đắt hơn khoảng 40 %, phần lớn do lời nhắc dài hơn và lượt chấm của Evaluator).
- **Nhiều thành phần hơn để vận hành:** bốn service của chatbot, cộng BFF và các dịch vụ của cửa hàng (đặt lịch, thư) phải chạy thì mới đặt lịch được.

---

## 9. Chưa làm

| Việc | Vì sao để lại |
|---|---|
| Cache câu trả lời ở Redis, đồng bộ tức thời PostgreSQL → Neo4j | tính năng mới, chưa cần cho việc chạy thử |
| Nâng LangChain lên 1.4 (`stream_events(v3)`, `MCPAdapter`) | nâng phiên bản lõi phải đi kèm một lượt chạy lại 100 câu |
| Agent bất đồng bộ | phải viết lại năm middleware; chưa có nhu cầu về tải |

---

## 10. Giới hạn và hướng phát triển (rà soát 23/11/2026)

Project là đồ án khoá luận; các mục dưới đây là giới hạn đã biết, kèm căn cứ.

### 10.1 Chatbot

| Giới hạn | Căn cứ (đã đo trong project) | Hướng xử lý |
|---|---|---|
| Tìm ngữ nghĩa yếu với câu chỉ mô tả triệu chứng ("da hay bong tróc" ra phấn nước) và câu gõ không dấu | 46 câu dev: đúng loại trong 5 kết quả đầu — gộp 54 %, chỉ vector 47 %, chỉ full-text 71 %; điểm vector gần bằng nhau (0,735–0,757) | thêm bước xếp hạng lại bằng cross-encoder đa ngữ (Anthropic "Contextual Retrieval": reranking giảm tỉ lệ truy hồi hỏng), hoặc dựng lại văn bản nhúng theo kiểu câu hỏi |
| Bản nháp đầu của model hay thêm thuộc tính không có trong dữ liệu (công dụng, số lượt mua, độ pH) | kiểm toán 14 câu: 6/11 bản nháp bị Evaluator chê và mọi lời chê đều đúng; sau khi thêm quy tắc + ví dụ vào prompt còn 3/10 | để code dựng tên / giá / thuộc tính từ dữ liệu, model chỉ chọn sản phẩm và viết lý do (structured output — OpenAI "Latency optimization", Gemini "Structured output") |
| Tốc độ phụ thuộc gói Gemini miễn phí; Evaluator làm chậm lượt có tool | so cặp 23 câu: Evaluator chạy 12,5 s / câu, tắt 6,7 s; phần xử lý của hệ thống 0,1–0,4 s | gói trả phí; chạy Evaluator song song hoặc gộp vào schema câu trả lời; lưu sẵn câu trả lời cho câu không phụ thuộc khách (Redis) |
| Bộ chấm tất định là cận trên của chất lượng | rubric tìm thêm 9 câu bộ chấm cho đạt nhưng sai; bộ chấm đã được nới sau khi đọc kết quả | đối chiếu nhãn người (`nhan-nguoi.xlsx`), giám khảo rubric cho mọi câu |
| Gói miễn phí: dữ liệu gửi Gemini có thể được Google dùng để cải thiện sản phẩm; hạn mức tính theo project | trang giá và rate limits của Gemini API | chạy thật thì dùng gói trả phí |

### 10.2 Phân tích da

| Giới hạn | Căn cứ | Hướng xử lý |
|---|---|---|
| Chưa đo trên ảnh selfie thật; chưa đo độ lặp lại | mức độ mụn đúng 20/27 ảnh máy soi da (khoảng tin cậy 95 %: 55–87 %); `ml/skin/README.md` | bộ ảnh selfie có đồng ý, chụp lặp lại, ít nhất 2 người chấm; không vẽ chênh lệch nhỏ hơn sai số lặp lại thành "tiến triển" |
| Nốt mụn nhỏ dễ bị bỏ sót trên ảnh điện thoại | ảnh huấn luyện rộng 3.000–5.000 px, ảnh điện thoại nhỏ hơn | chuẩn hoá tỉ lệ khuôn mặt theo khoảng cách hai mắt khi huấn luyện và khi chạy; thử YOLO11s; tinh chỉnh trên ảnh selfie có nhãn |
| Nốt ruồi có thể bị đếm thành mụn | đã bỏ 3 lớp nám / nốt ruồi / khác của AcneSCU khi huấn luyện | dạy lại 3 lớp đó làm lớp không đếm |
| Giấy phép chỉ cho phi thương mại | AcneSCU, ACNE04 (học thuật), FFHQ-Wrinkle (CC BY-NC-SA); mã và mô hình YOLO của Ultralytics theo AGPL-3.0 | kinh doanh thật cần xin phép tác giả dữ liệu và giấy phép Enterprise của Ultralytics, hoặc thay dữ liệu / mô hình |
| Ảnh mặt và tình trạng da là dữ liệu cá nhân nhạy cảm | Luật 91/2025/QH15 và Nghị định 356/2025/NĐ-CP (hiệu lực 1/1/2026; mới đọc bản dịch không chính thức) | đã đổi sang hỏi đồng ý trước khi lưu ảnh (mục 5.7); kinh doanh thật cần tư vấn pháp lý |
| Kết quả dùng tên tổn thương và thang QĐ 75 nên dễ đọc như chẩn đoán | hướng dẫn của FDA (general wellness) và MDCG 2019-11 của EU phân biệt mỹ phẩm với chẩn đoán theo lời tuyên bố | giữ khối "kết quả chỉ mang tính tham khảo" và lời khuyên gặp bác sĩ da liễu |
