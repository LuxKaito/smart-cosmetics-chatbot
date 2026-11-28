# Cài đặt và vận hành — Chatbot LuxBerry Beauty

> Hướng dẫn từng bước: chuẩn bị, khởi động bằng Docker, nạp dữ liệu, kiểm tra hệ thống đang chạy đúng, kết nối Google và xử lý sự cố.
> Khung đỏ đánh số trong ảnh ứng với các bước trong phần chữ ngay bên dưới ảnh. Mọi lệnh chạy trên PowerShell, từ thư mục gốc của repo.
> Cách dùng giao diện xem tài liệu 2; công nghệ và luồng chạy xem tài liệu 3.

---

## 1. Cần chuẩn bị

| Thứ cần có | Dùng để | Kiểm tra |
|---|---|---|
| Docker Desktop, đang chạy | chạy năm service của chatbot | `docker --version` |
| File `.env` ở gốc repo | khoá Gemini, khoá ký JWT, chế độ chạy | bước 1 bên dưới |
| GPU NVIDIA (không bắt buộc) | chạy model embedding nhanh hơn | `docker run --rm --gpus all ubuntu nvidia-smi` |
| Ổ đĩa trống khoảng 15 GB | image backend (~7,4 GB), model embedding (~2,2 GB), dữ liệu | |

Máy không có GPU NVIDIA: mở `docker-compose.yml`, xoá dòng `gpus: all` của service `api`. Model embedding sẽ chạy bằng CPU, chỉ chậm hơn.

---

## 2. Bước 1 — Tạo file cấu hình `.env`

```powershell
Copy-Item .env.example .env
```

Mở `.env` và điền ba chỗ đánh dấu:

![File .env](images/huong-dan/term-01-env.png)

1. **`GOOGLE_API_KEY`** — khoá Gemini lấy ở https://aistudio.google.com/apikey. Có nhiều khoá thì điền thêm `GOOGLE_API_KEYS=khoá1,khoá2,…`: chatbot tự chuyển sang khoá khác khi một khoá hết hạn mức.
2. **`JWT_SECRET`** — chuỗi ngẫu nhiên dài ít nhất 32 ký tự, dùng để ký phiên đăng nhập. Thiếu thì backend không khởi động. Tạo bằng `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
3. **`APP_ENV=dev`** — mở trang chọn khách thử (đăng nhập không mật khẩu). Không có dòng này thì backend chạy ở chế độ production và chỉ nhận token do backend CRM cấp.

Các dòng còn lại đã có giá trị mặc định cho máy dev, không cần sửa. Đổi mật khẩu cơ sở dữ liệu thì đọc mục "Docker" cuối file `.env.example`.

---

## 3. Bước 2 — Dựng và khởi động

```powershell
docker compose up -d --build
```

![Kết quả docker compose up](images/huong-dan/term-02-compose-up.png)

Lần đầu, Docker dựng hai image `api` (backend) và `web` (giao diện) trước: mất 15–40 phút tuỳ mạng vì image backend có PyTorch và thư viện CUDA. Ảnh trên chụp lúc image đã có sẵn, nên chỉ còn phần khởi động:

1. Ba kho dữ liệu chạy trước và phải "Healthy".
2. Sau đó `api` mới khởi động, cuối cùng là `web`.

Những lần sau, lệnh này chỉ mất chưa tới một phút.

---

## 4. Bước 3 — Kiểm tra hệ thống đã chạy

### 4.1 Trạng thái các container

```powershell
docker compose ps
```

![Trạng thái các container](images/huong-dan/term-03-compose-ps.png)

1. Ba kho dữ liệu phải ở trạng thái `Up … (healthy)`.
2. `api` và `web` ở trạng thái `Up`.

Cột `PORTS`: mọi cổng chỉ mở trên `127.0.0.1`, tức chỉ máy này truy cập được. Lệnh `docker compose ps` không kèm `--format` cũng cho cùng kết quả, chỉ thêm vài cột.

![Năm service trong Docker](images/kien-truc-docker.png)

| Service | Việc | Địa chỉ trên máy |
|---|---|---|
| `web` | giao diện thử cũ, chỉ chạy với `--profile standalone` | http://localhost:3000 |
| `api` | backend FastAPI + agent; hai MCP server của agent chạy bên trong | http://localhost:8000/docs |
| `neo4j` | knowledge graph + trí nhớ dài hạn | http://localhost:7474 |
| `postgres` | sản phẩm, khách, đơn hàng, lịch hẹn, hội thoại | `127.0.0.1:5433` |
| `redis` | khoá "mỗi hội thoại chỉ chạy một lượt" | `127.0.0.1:6379` |

### 4.2 Backend đã sẵn sàng

```powershell
docker compose logs api
curl.exe http://localhost:8000/api/v1/ready
```

![Backend sẵn sàng](images/huong-dan/term-04-api-ready.png)

1. Dòng `API sẵn sàng` xuất hiện khi backend đã nạp xong model embedding, các model ảnh và gọi thử MCP server đặt lịch (MCP Toolbox cho đơn hàng được khởi động ở lần gọi tool đơn hàng đầu tiên). Lần khởi động đầu tiên có thể mất vài phút. Ảnh chụp từ bản cũ: dòng `[booking]` nay ghi "thư chỉ gửi tới email khách đã xác minh".
2. `/api/v1/ready` trả bốn mục `true`: PostgreSQL, Neo4j, Redis và nơi lưu hội thoại. Mục nào `false` là kho đó chưa sẵn sàng.

Xong bước này thì chat trong frontend_v2 của cửa hàng (http://localhost:3000, đăng nhập tài khoản cửa hàng). Giao diện thử cũ (tài liệu 2) chỉ chạy khi bật `--profile standalone`.

---

## 5. Bước 4 — Nạp dữ liệu (chỉ khi cơ sở dữ liệu còn trống)

Cần khi chạy trên máy mới, sau `docker compose down -v`, hoặc khi Docker Desktop bị reset. Dữ liệu gốc nằm ở `data/seed/`.

```powershell
docker compose exec api chatbot migrate
docker compose exec api chatbot seed
docker compose exec api chatbot build-kg --yes
docker compose restart api
```

![Nạp dữ liệu](images/huong-dan/term-05-nap-du-lieu.png)

1. `migrate` tạo bảng PostgreSQL, ba tài khoản cơ sở dữ liệu (`chatbot_ro`, `booking_rw`, `app_rw`), database `langgraph` và bảng lưu hội thoại.
2. `seed` nạp 2.288 sản phẩm (catalog Lâm Thảo) cùng 5.188 phân loại, 400 khách hàng, 1.429 đơn hàng từ Excel và JSON vào PostgreSQL. Sản phẩm, phân loại và dòng hàng được xoá rồi nạp lại mỗi lần chạy; khách và đơn được ghi đè theo mã. (Ảnh chụp từ bản dữ liệu cũ nên ghi 6.463 sản phẩm.)

`data/seed/` đã được chuẩn bị sẵn. Chỉ khi đổi file nguồn `data/LamThao_Data.json` mới cần chạy lại bước chuẩn bị, trên máy (image Docker chỉ chứa `data/seed/`), rồi `docker compose up -d --build api` để image nhận file mới trước khi `seed`:

```powershell
cd backend; uv run chatbot prepare-data                 # thêm --fetch-images để hỏi web ảnh của biến thể còn thiếu (có cache)
```

Lệnh này làm sạch catalog, bổ sung dữ liệu suy ra từ chính văn bản nguồn (loại sản phẩm, loại da nêu trong tên, xuất xứ theo thương hiệu khi nguồn ghi cùng một xuất xứ cho từ hai sản phẩm của thương hiệu đó, hoạt chất và các nhóm thành phần hay bị tránh trong bảng thành phần, nhãn công dụng chuẩn — 34 nhãn — kèm mô tả công dụng đầy đủ của nguồn, dung tích) và ánh xạ các dòng hàng của 1.429 đơn mẫu sang sản phẩm Lâm Thảo cùng loại. Khung đơn hàng và khách gốc lấy từ `data/seed_hasaki/`. Lưu ý: lệnh ghi lại cả `data/seed/customers.json` từ dữ liệu gốc; nếu đã sửa tay file này thì sao lưu trước. **Rating, số đánh giá, số hỏi đáp là số giả lập** (nguồn Lâm Thảo không có), sinh tất định từ lượng bán thật.
**Hệ đang chạy đã có ghi nhớ của khách hoặc kết quả phân tích da** thì không dựng lại đồ thị (`build-kg` xoá sạch đồ thị). Khi chỉ đổi nhãn công dụng, mô tả công dụng, nhóm thành phần hay xuất xứ của sản phẩm, áp thay đổi tại chỗ:

```powershell
cd backend
Copy-Item ..\data\seed\customers.json ..\data\customers.keep.json     # prepare-data ghi đè file này
uv run chatbot prepare-data
Move-Item ..\data\customers.keep.json ..\data\seed\customers.json -Force
uv run python ..\data\apply_catalog_changes.py                          # PostgreSQL + Neo4j + Product.text + nhúng lại, có kiểm chứng
```

Dừng container `api` trước khi chạy và dựng lại sau đó (`docker compose up -d --build api`), vì API dùng cùng bộ quy tắc gắn nhãn.

3. `build-kg` dựng knowledge graph trên Neo4j từ PostgreSQL, tính embedding cho từng sản phẩm và tạo chỉ mục tìm kiếm (khoảng 10–20 phút trên GPU). Dòng `Kiểm chứng … khớp PostgreSQL 100%` là dấu hiệu đã xong.

Ảnh trên chụp khi bảng đã có sẵn, nên `migrate` chỉ báo "đã ở phiên bản mới nhất". Chạy lại cả ba lệnh đều an toàn: `seed` không nhân đôi dữ liệu (thay catalog, ghi đè khách và đơn theo mã).

Chức năng **Phân tích da** dùng ba model ONNX đã đóng kèm mã nguồn ở `backend/models/skin/` (mụn 11 MB, nếp nhăn 98 MB, lọc ảnh nhạy cảm 89 MB — không phải tải) và bảng `skin_analyses` (do `migrate` tạo). Lệnh sau chỉ kiểm các file model và in đường dẫn, kích thước:

```powershell
docker compose exec api chatbot skin-models
```

Chức năng **Tìm sản phẩm từ ảnh** (trong khung chat) cần dựng chỉ mục ảnh một lần; chưa dựng thì báo "đang bảo trì":

```powershell
docker compose exec api chatbot build-image-index
```

Ảnh phân tích da mà khách đồng ý lưu nằm ở Cloudflare R2: bucket `luxberry` (dùng chung với media của cửa hàng ở thư mục `shop/`), thư mục `chatbot/skin-photos/` (`R2_PREFIX`). Bốn biến `R2_*` là bắt buộc; thiếu thì lưu ảnh báo lỗi. `SKIN_PHOTO_DIR` chỉ dùng cho bộ test hoặc khi cố ý chạy offline.

Phân tích da dùng camera của chính máy đang mở trang (điện thoại hoặc webcam máy tính). Trình duyệt chỉ cho mở camera trên
địa chỉ `https://` hoặc `localhost`: muốn thử trên điện thoại thì mở trang qua một địa chỉ `https://` (ví dụ đường hầm
Cloudflare). Trang Phân tích da chỉ dùng camera; ảnh có sẵn thì gửi trong khung chat (nút chọn ảnh cạnh ô nhập).

`build-kg` xoá sạch đồ thị Neo4j rồi nạp lại (các lần phân tích da đã hoàn tất được nạp lại từ PostgreSQL ngay sau đó). Nếu đồ thị đang có trí nhớ dài hạn của khách (node `Episode` / `UserFact`), lệnh từ chối chạy và in số node sẽ mất; chỉ khi thêm `--drop-memory` nó mới xoá.

---

## 6. Lệnh thường dùng

| Lệnh | Việc |
|---|---|
| `docker compose ps` | xem trạng thái |
| `docker compose logs -f api` | xem log backend (Ctrl+C để thôi xem) |
| `docker compose restart api` | khởi động lại backend |
| `docker compose up -d` | tạo lại container sau khi sửa `.env` |
| `docker compose up -d --build` | dựng lại image sau khi sửa mã |
| `docker compose down` | dừng tất cả; dữ liệu còn nguyên trong volume |
| `docker compose down -v` | dừng và **xoá sạch** dữ liệu và model đã tải |
| `docker compose exec api chatbot chat --customer KH0169` | chat ngay trong terminal |

---

## 7. Chạy trực tiếp trên máy để lập trình

Khi đang sửa mã, chạy backend và giao diện ngoài Docker thì thấy thay đổi ngay. Ba kho dữ liệu vẫn chạy trong Docker. Cần thêm `uv`, Node.js 22.6 trở lên, và file chạy MCP Toolbox `backend/mcp-toolbox/toolbox.exe`:

```powershell
curl.exe -L -o backend/mcp-toolbox/toolbox.exe https://storage.googleapis.com/mcp-toolbox-for-databases/v1.12.0/windows/amd64/toolbox.exe
```

```powershell
docker compose up -d neo4j postgres redis      # chỉ ba kho dữ liệu
docker compose stop api web                    # nếu đang chạy: nhường cổng 8000 và 3000
cd backend; uv sync; uv run fastapi dev        # http://localhost:8000
```

Cửa sổ PowerShell thứ hai:

```powershell
cd frontend; npm install; npm run dev          # http://localhost:3000
```

---

## 8. Kiểm tra tự động

Chạy trên máy thật, khi ba kho dữ liệu đang chạy.

```powershell
cd backend
uv run pytest -q                  # test tự động, không gọi Gemini
uv run ruff check src tests evals # kiểm tra cú pháp và quy ước
uv run chatbot mcp-check          # bắt tay và gọi thử bốn MCP server
uv run chatbot check-keys         # thử từng khoá Gemini (thêm --prune để bỏ khoá hỏng)
cd ../frontend
npm run lint; npm test            # kiểm tra giao diện (18 test)
```

![Kết quả kiểm tra](images/huong-dan/term-06-kiem-tra.png)

1. `pytest`: mọi test phải đạt (`passed`); ngày 24/11/2026 là 799 test (ảnh chụp từ bản cũ ghi 436). Bộ test tạo rồi xoá lịch hẹn thật của các khách thử KH0001–KH0015, nên nó từ chối chạy nếu `.env` trỏ tới cơ sở dữ liệu không nằm trên máy này.
2. `mcp-check`: bốn dòng ✅ cho bốn MCP server.

Các bài đo chất lượng có gọi Gemini (tốn hạn mức) nằm ở `backend/evals/`; cách chạy và chi phí xem tài liệu 3, mục 6.

---

## 9. Kết nối Google để gửi thư xác nhận

Thư xác nhận lịch hẹn được gửi bằng Gmail API từ hộp thư của shop, và mỗi lịch hẹn được ghi lên Google Calendar của shop. Chưa kết nối thì đặt lịch vẫn chạy, lịch hẹn vẫn lưu vào PostgreSQL, chỉ thư được ghi ra file thay vì gửi đi.

Chatbot **không dùng mật khẩu Gmail**. Thay vào đó là hai file JSON trong `backend/secrets/google/`:

| File | Là gì | Lấy ở đâu |
|---|---|---|
| `client_secret.json` | danh tính của ứng dụng với Google | tải ở bước 6 dưới đây, dùng mãi |
| `token.json` | sự đồng ý của tài khoản shop cho ứng dụng **chỉ gửi thư** và ghi lịch | sinh ra ở bước 7 sau khi đăng nhập |

Các bước, làm một lần:

1. Vào https://console.cloud.google.com bằng tài khoản Gmail của shop, tạo một project.
2. **APIs & Services → Library**: bật **Google Calendar API** và **Gmail API**.
3. **Google Auth Platform → Get started**: điền tên ứng dụng, email hỗ trợ; Audience chọn **External**.
4. **Google Auth Platform → Audience**: giữ **Testing**; ở **Test users** thêm tài khoản shop.
5. **Google Auth Platform → Data Access**: thêm năm quyền `calendar.app.created`, `calendar.freebusy`, `gmail.send`, `userinfo.email`, `openid`.
6. **Google Auth Platform → Clients → Create client → Desktop app**: tải file JSON về, lưu thành `backend/secrets/google/client_secret.json`.
7. Chạy trên máy thật (lệnh mở trình duyệt để đăng nhập nên không chạy trong container được), rồi khởi động lại backend:

```powershell
cd backend
uv run chatbot google-auth --test-email
docker compose restart api
```

Ở chế độ Testing, `token.json` hết hạn sau 7 ngày: khi thư ngừng gửi, chạy lại bước 7. Lịch hẹn chưa gửi được thư thì gửi bù bằng `docker compose exec api chatbot notify-retry`.

**Ai nhận được thư.** Chỉ khách đã tự thêm và xác minh email ở trang **Tài khoản** (bấm tên khách ở góc phải): hệ thống gửi một mã 6 số tới email đó, khách nhập đúng mã thì email mới được dùng. Email có sẵn trong dữ liệu mẫu (400 khách, tên miền thật) không bao giờ nhận thư. Khách chưa xác minh vẫn đặt lịch được, chỉ là không có thư (`email_status = skipped`, `notify-retry` không gửi lại). Để hộp thư cửa hàng không bị dùng gửi thư hàng loạt: mã hết hạn sau 10 phút, sai 5 lần phải xin mã mới, mỗi khách đợi 60 giây giữa hai lần gửi và tối đa `BOOKING_VERIFY_PER_CUSTOMER_DAY` thư mã một ngày, cả cửa hàng tối đa `BOOKING_VERIFY_GLOBAL_DAY` thư mã một ngày. Hai biến cũ `BOOKING_EMAIL_OVERRIDE`, `BOOKING_EMAIL_ALLOWLIST` không còn tác dụng.

Muốn khỏi đăng nhập lại Google mỗi 7 ngày: **Google Auth Platform → Audience**, chuyển ứng dụng sang **In production** (Google có thể hiện cảnh báo "ứng dụng chưa được xác minh"; vì chỉ tài khoản cửa hàng đăng nhập nên vẫn bấm tiếp được).

---

## 10. MCP server trong IDE

`.mcp.json` ở gốc repo đăng ký bốn MCP server để trợ lý lập trình trong IDE xem dữ liệu:

| Server | Dùng để |
|---|---|
| `neo4j` | xem knowledge graph bằng Cypher (chỉ đọc) |
| `redis` | xem khoá trong Redis |
| `postgres` | sáu câu SQL cố định qua MCP Toolbox (tài khoản chỉ đọc) |
| `booking` | năm tool đặt lịch |

`postgres` và `booking` cũng là hai MCP server mà agent của chatbot dùng; trong Docker chúng chạy bên trong container `api`. Mở IDE ở gốc repo để đường dẫn trong `.mcp.json` đúng. Bảng màu node cho Neo4j Browser nằm ở `docs/neo4j-style.grass` (cách nạp: tài liệu 2, mục 10).

---

## 11. Sự cố thường gặp

| Hiện tượng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| Trang web báo lỗi kết nối ngay sau lần khởi động đầu | `api` đang nạp model embedding | `docker compose logs -f api`, chờ dòng "API sẵn sàng" |
| `api` thoát ngay, log có `JWT_SECRET chưa được đặt` | thiếu hoặc quá ngắn | điền `JWT_SECRET` trong `.env`, rồi `docker compose up -d` |
| `could not select device driver "nvidia"` | máy không có GPU NVIDIA hoặc driver cũ | xoá dòng `gpus: all` của service `api` |
| `port is already allocated` ở cổng 3000, 8000, 5433… | chương trình hoặc container khác đang giữ cổng | `docker ps` xem container nào giữ cổng, dừng nó rồi chạy lại |
| Chatbot trả lời "không tìm thấy sản phẩm" cho mọi câu, `/ready` vẫn 200 | cơ sở dữ liệu trống (máy mới, `down -v`, Docker Desktop bị reset) | làm lại bước 4 |
| Câu hỏi đơn hàng trả lời "hệ thống đang lỗi" | mật khẩu `POSTGRES_RO_PASSWORD` không khớp tài khoản `chatbot_ro`, hoặc chưa chạy `migrate` | `docker compose logs api`; chạy `chatbot migrate` |
| Đặt lịch xong nhưng không có thư | khách chưa xác minh email ở trang Tài khoản; hoặc chưa kết nối Google, hoặc `token.json` hết hạn sau 7 ngày (log có `invalid_grant`) | xác minh email ở trang Tài khoản; hoặc làm lại mục 9 bước 7, rồi `chatbot notify-retry` |
| Gemini báo lỗi 402 / 403 với một khoá | khoá hết tiền trả trước hoặc project bị từ chối | kiểm tra khoá trong AI Studio; chatbot tự bỏ qua khoá lỗi và dùng khoá khác |
| `/api/v1/ready` trả 503 | một kho dữ liệu chưa sẵn sàng; thân trả về ghi rõ kho nào `false` | `docker compose ps`, khởi động lại kho đó |
| "Chức năng phân tích da đang bảo trì" | thiếu file model trong `backend/models/skin/` | `chatbot skin-models` để xem file nào thiếu |
| "Tìm sản phẩm bằng ảnh đang bảo trì" | chưa dựng chỉ mục ảnh | `chatbot build-image-index` |
| Ảnh phân tích da đã lưu biến mất sau khi dựng lại container | chưa cấu hình R2 nên ảnh nằm trong container | điền bốn biến `R2_*` trong `.env` |
