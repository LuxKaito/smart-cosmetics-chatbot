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

Tên, địa chỉ, hotline, giờ nhận lịch tư vấn của cửa hàng do admin sửa ở trang **Cài đặt** của cửa hàng; chatbot đọc qua BFF
(`GET {SHOP_API_URL}/shop`, mặc định `http://bff:3300/api/v1`, giữ 5 phút). Chưa đọc được thì chatbot nói "chưa có thông tin" và
tạm không nhận đặt lịch. Thư lịch hẹn (đặt / đổi / huỷ) do dịch vụ `mail` của cửa hàng gửi: chatbot ghi `notification_outbox`
cùng transaction với lịch hẹn, ai-bridge phát Kafka `appointment-notification`. Chatbot chỉ còn đồng bộ Google Calendar của shop.

| Service | Việc | Cổng trên máy |
|---|---|---|
| `api` | FastAPI + agent, kèm hai MCP server của agent (đơn hàng, đặt lịch); dùng GPU NVIDIA nếu có | 8000 |
| `neo4j`, `postgres`, `redis` | ba kho dữ liệu | 7474 / 7687, 5433, 6379 |

Máy không có GPU NVIDIA: xoá dòng `gpus: all` của service `api` trong `docker-compose.yml`.

Volume trống thì dựng dữ liệu bằng ba lệnh `docker compose exec api chatbot migrate`, `... chatbot seed`, `... chatbot build-kg --yes`.

Dữ liệu sản phẩm là catalog **Lâm Thảo** (`data/LamThao_Data.json`, 2.288 sản phẩm sau làm sạch) đã chuẩn bị sẵn ở `data/seed/` bằng
`uv run chatbot prepare-data` (làm sạch, bổ sung dữ liệu suy ra từ văn bản nguồn, ánh xạ đơn hàng mẫu). Rating, số đánh giá và số hỏi đáp
là **số giả lập** vì nguồn không có; tồn kho, lượng đã bán, biến thể (màu / dung tích) là dữ liệu thật của cửa hàng.
Bản Hasaki cũ giữ ở `data/seed_hasaki/`.

Phân tích da: các model ONNX tự huấn luyện đi kèm mã nguồn (`models/skin/`), không cần tải (`chatbot skin-models` chỉ
kiểm tra). Ảnh phân tích da lưu trong bucket Cloudflare R2 riêng tư khi `.env` có đủ `R2_*` (xem `.env.example`); không có R2 thì
lưu ở `SKIN_PHOTO_DIR` — chỉ nên dùng khi chạy ngoài Docker, vì container không gắn thư mục ảnh.
Tìm sản phẩm bằng ảnh trong chat cần chỉ mục ảnh: `docker compose exec api chatbot build-image-index` (tải ~7.000 ảnh sản phẩm
vào volume, vài phút; chạy lại khi đổi dữ liệu sản phẩm). Model DINOv2 / CLIP tự tải vào volume `/models` ở lần dùng đầu.
Camera chỉ mở được trên `https://` hoặc `localhost`.
`build-kg` xoá sạch đồ thị Neo4j đích rồi nạp lại; nếu đồ thị đang có trí nhớ dài hạn của khách, lệnh từ chối chạy trừ khi thêm `--drop-memory`.

## Tài liệu

| File | Nội dung |
|---|---|
| [1. Cài đặt và vận hành](docs/1-cai-dat-va-van-hanh.pdf) | từng bước: `.env`, Docker, nạp dữ liệu, kiểm tra, kết nối Google, MCP trong IDE, sự cố |
| [3. Công nghệ và luồng chạy](docs/3-cong-nghe-va-luong-chay.pdf) | công nghệ, cấu trúc thư mục, kiến trúc agent, luồng chạy chi tiết, kiểm thử, chi phí, so sánh với bản trước |
| [4. Hệ thống chạy như thế nào](docs/4-luong-chay-chi-tiet.pdf) | bản ngắn, đọc 15 phút: một tin nhắn đi qua những đâu, 19 công cụ lấy dữ liệu ở đâu, MCP, Phân tích da và cách huấn luyện hai mô hình; có ảnh chụp từ hệ thống đang chạy |
| [docs/api.md](docs/api.md) | đường dẫn HTTP, sự kiện stream, hợp đồng tích hợp với backend CRM (NestJS) |
| [evals/README.md](evals/README.md) | bộ đánh giá 200 câu theo ý định của khách: chất lượng, đúng dữ liệu, tốc độ, chi phí; kết quả ở `evals/runs/` |

## Cấu trúc

```
docker-compose.yml     bốn service: neo4j · postgres · redis · api
pyproject.toml         dự án Python (uv); Dockerfile, alembic.ini, uv.lock cùng nằm ở gốc repo
src/chatbot/           mã nguồn: api · chat · agent · evaluator · memory · knowledge · booking · mcp · seeding · db
mcp-toolbox/           các câu SQL cố định của tool đơn hàng (tools.yaml)
models/skin/           ba model ONNX của Phân tích da (Git LFS)
tests/                 test tự động (không gọi Gemini)
evals/                 đo chất lượng (có gọi Gemini)
data/seed/             dữ liệu gốc
ml/                    mã huấn luyện model ảnh (không chạy trong sản phẩm)
secrets/, var/         token Google và dữ liệu cục bộ (không đưa lên git)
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

Bộ test của backend tạo và xoá lịch hẹn thật của các khách thử KH0001–KH0015, nên nó từ chối chạy nếu `.env` trỏ tới
database không nằm trên máy này (`localhost` / `127.0.0.1`).
