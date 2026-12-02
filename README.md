# LuxBerry Beauty — Chatbot tư vấn mỹ phẩm

Chatbot tư vấn sản phẩm cá nhân hoá trên knowledge graph, tra đơn hàng, đặt lịch tư vấn tại cửa hàng và **soi da cùng AI**
(chụp ảnh -> bản đồ vùng da, dấu hiệu mụn, loại da -> routine sáng / tối từ sản phẩm còn hàng -> hành trình da qua các lần soi).
Backend FastAPI + LangChain / LangGraph (Gemini), dữ liệu trên Neo4j và PostgreSQL. Khách chat trong frontend của cửa hàng
qua BFF; chatbot không có giao diện riêng. Toàn bộ chạy trong Docker.

## Chạy nhanh

```powershell
Copy-Item .env.example .env        # rồi điền GOOGLE_API_KEY, JWT_SECRET (trùng CHATBOT_JWT_SECRET của cửa hàng, ít nhất 32 ký tự)
docker compose up -d --build       # lần đầu mất 15–40 phút (PyTorch + model embedding); các lần sau dưới một phút
docker compose logs -f api         # chờ dòng "API sẵn sàng"
```

Khách chat trong frontend của cửa hàng (http://localhost:3000, tài khoản cửa hàng thật); chatbot chạy phía sau BFF. Swagger của backend: http://localhost:8000/docs.

Tên, địa chỉ, hotline, phí giao hàng, ngưỡng miễn phí giao hàng, phương thức thanh toán, giờ nhận lịch và dịch vụ tư vấn của cửa
hàng do admin sửa ở trang **Cài đặt** của cửa hàng; chatbot đọc qua BFF (`GET {SHOP_API_URL}/shop`, công khai, mặc định
`http://bff:3300/api/v1`, giữ 5 phút). Voucher đang chạy đọc ở `GET {SHOP_API_URL}/vouchers`, chính sách đổi trả là bài loại `POLICY`
(`GET {SHOP_API_URL}/content/posts/chinh-sach-doi-tra`); tool `get_shop_policies` trả lời từ các nguồn này. Chưa đọc được thì chatbot
nói "chưa có thông tin" và tạm không nhận đặt lịch.

**Lịch hẹn tư vấn** do dịch vụ `booking` của backend cửa hàng giữ (database `booking_db`, xếp chỗ theo ghế / chuyên viên). Chatbot
không còn bảng lịch hẹn, hàng đợi thư hay Google Calendar: năm tool đặt lịch đi qua MCP server đặt lịch, server này gọi BFF
`{SHOP_API_URL}/internal/booking/*` bằng chính token khách của lượt chat. Thư xác nhận / đổi / huỷ / nhắc trước 1 ngày do cửa hàng
gửi (outbox của `booking` → Kafka `appointment-notification` → dịch vụ `mail`).

| Service | Việc | Cổng trên máy |
|---|---|---|
| `api` | FastAPI + agent, kèm hai MCP server của agent (đơn hàng, đặt lịch); dùng GPU NVIDIA nếu có | 8000 |
| `neo4j`, `postgres`, `redis` | ba kho dữ liệu | 7474 / 7687, 5433, 6379 |

Máy không có GPU NVIDIA: xoá dòng `gpus: all` của service `api` trong `docker-compose.yml`.

Volume trống thì dựng dữ liệu bằng ba lệnh `docker compose exec api chatbot migrate`, `... chatbot seed --sample`
(hoặc `--full`), `... chatbot build-kg --yes`.

`chatbot seed` phải ghi rõ nạp bộ dữ liệu nào (cùng định dạng và cùng mã với backend):

| Lệnh | Bộ dữ liệu | Có trong git |
|---|---|---|
| `chatbot seed --sample` | Bộ dữ liệu thử `sample-data/`: 30 sản phẩm, 12 khách, 24 đơn tự soạn, khớp bộ thử của backend | Có |
| `chatbot seed --full` | Bộ đầy đủ, phiên bản mới nhất trong `Smart-Cosmetics-Backend/data/seed-data/` (docker compose gắn vào container ở `/seed-data`, chỉ đọc; đổi chỗ bằng `SEED_DATA_HOST_DIR`). `--version vYYYY.MM.DD` chọn phiên bản cũ hơn | Không |

Máy không có bộ đầy đủ thì `--full` báo lỗi, không tự chuyển sang bộ thử. Bộ đầy đủ do backend xuất từ database
(`npx nx run catalog:seed-data-export -- --version vYYYY.MM.DD`), máy mới thì chép thư mục phiên bản từ máy đang có sang.
Bộ thử do backend sinh (`npx nx run catalog:sample-data`), không sửa tay. Tệp crawl gốc để trong `data/` (gitignore), không
đưa lên git. Rating, số đánh giá và số hỏi đáp là **số giả lập**.

Phân tích da: các model ONNX tự huấn luyện đi kèm mã nguồn (`models/skin/`), không cần tải (`chatbot skin-models` chỉ
kiểm tra). Ảnh phân tích da mà khách đồng ý lưu nằm trong bucket Cloudflare R2 riêng tư `luxberry`, thư mục `chatbot/skin-photos/`
(`R2_PREFIX`); bốn biến `R2_*` là bắt buộc (xem `.env.example`). `SKIN_PHOTO_DIR` chỉ dành cho bộ test hoặc chạy offline; thiếu cả
hai thì lưu ảnh báo lỗi.
Tìm sản phẩm bằng ảnh trong chat cần chỉ mục ảnh: `docker compose exec api chatbot build-image-index` (tải ~7.000 ảnh sản phẩm
vào volume, vài phút; chạy lại khi đổi dữ liệu sản phẩm). Model DINOv2 / CLIP tự tải vào volume `/models` ở lần dùng đầu.
Camera chỉ mở được trên `https://` hoặc `localhost`.
`build-kg` xoá sạch đồ thị Neo4j đích rồi nạp lại; nếu đồ thị đang có trí nhớ dài hạn của khách, lệnh từ chối chạy trừ khi thêm `--drop-memory`.

## Tài liệu

| File | Nội dung |
|---|---|
| [1. Cài đặt và vận hành](docs/1-cai-dat-va-van-hanh.pdf) | từng bước: `.env`, Docker, nạp dữ liệu, kiểm tra, đặt lịch qua cửa hàng, MCP trong IDE, sự cố |
| [3. Công nghệ và luồng chạy](docs/3-cong-nghe-va-luong-chay.pdf) | công nghệ, cấu trúc thư mục, kiến trúc agent, luồng chạy chi tiết, kiểm thử, chi phí, so sánh với bản trước |
| [4. Hệ thống chạy như thế nào](docs/4-luong-chay-chi-tiet.pdf) | bản ngắn, đọc 15 phút: một tin nhắn đi qua những đâu, 20 công cụ lấy dữ liệu ở đâu, MCP, Phân tích da và cách huấn luyện hai mô hình; có ảnh chụp từ hệ thống đang chạy |
| [docs/api.md](docs/api.md) | đường dẫn HTTP, sự kiện stream, hợp đồng tích hợp với backend CRM (NestJS) |
| [evals/README.md](evals/README.md) | bộ đánh giá 200 câu theo ý định của khách: chất lượng, đúng dữ liệu, tốc độ, chi phí; kết quả ở `evals/runs/` |

## Cấu trúc

```
docker-compose.yml     bốn service: neo4j · postgres · redis · api
pyproject.toml         dự án Python (uv); Dockerfile, alembic.ini, uv.lock cùng nằm ở gốc repo
src/chatbot/           mã nguồn: api · chat · agent · evaluator · memory · knowledge · booking (client BFF) · mcp · mcp_servers · skin · vision · seeding · db
mcp-toolbox/           các câu SQL cố định của tool đơn hàng (tools.yaml)
models/skin/           ba model ONNX của Phân tích da (Git LFS)
tests/                 test tự động (không gọi Gemini)
evals/                 đo chất lượng (có gọi Gemini)
data/                  tệp crawl gốc trên máy (không đưa lên git)
ml/                    mã huấn luyện model ảnh (không chạy trong sản phẩm)
var/                   dữ liệu cục bộ: chỉ mục ảnh, model tuỳ chọn (không đưa lên git)
docs/                  tài liệu PDF (nguồn .md); `uv run docs/build.py` dựng lại ảnh sơ đồ và PDF
```

## Lập trình và kiểm tra

Chạy backend ngoài Docker khi đang sửa mã (cần `uv`; chi tiết ở tài liệu 1, mục 7). Ngoài Docker đặt
`SHOP_API_URL=http://localhost:3300/api/v1` trong `.env` để đọc cài đặt cửa hàng từ BFF đang chạy trên máy:

```powershell
docker compose up -d neo4j postgres redis
uv sync;  uv run fastapi dev        # http://localhost:8000 (mọi lệnh chạy từ gốc repo)
```

```powershell
uv run pytest -q                 # test tự động
uv run ruff check src tests      # lint
uv run chatbot mcp-check         # bốn MCP server
```

Bộ test ghi và xoá dữ liệu thật (hội thoại, phân tích da, trí nhớ của khách thử KH0001–KH0015), nên nó từ chối chạy nếu `.env`
trỏ tới database không nằm trên máy này (`localhost` / `127.0.0.1`). Test đặt lịch đặt rồi huỷ lịch thật của khách KH0010–KH0015 ở
dịch vụ `booking` của cửa hàng qua BFF (`SHOP_API_URL`), nên cần BFF đang chạy và `JWT_*` trùng `CHATBOT_JWT_*` của backend.
