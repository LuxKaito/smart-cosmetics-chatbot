# Chuyển dữ liệu sang Lâm Thảo + chỉnh chatbot — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Thay catalog Hasaki bằng catalog Lâm Thảo (`data/LamThao_Data.json`) đã làm sạch + bổ sung dữ liệu có cơ sở, sinh lại đơn hàng cho khớp, rồi chỉnh chatbot và bộ đo để trả lời đúng trên dữ liệu mới.

**Architecture:** Một bước "chuẩn bị dữ liệu" thuần Python (không DB) biến JSON Lâm Thảo thành `data/seed/products.xlsx` đúng schema hiện tại (+ vài cột mới), và ánh xạ lại các dòng hàng của `orders.json` sang sản phẩm Lâm Thảo cùng loại (giữ nguyên khung đơn, mã khách, mã đơn để test/eval không vỡ). Sau đó `seed` → `build-kg` như cũ; graph thêm thuộc tính tồn kho/bán chạy, tách loại da; tool gợi ý bỏ hàng hết.

**Tech Stack:** Python 3.13, pandas, psycopg 3, Alembic, Neo4j 5.26 + langchain-neo4j, LangChain/LangGraph agent (Gemini), pytest, uv.

**Spec:** các quyết định đã chốt trong hội thoại 2026-11-11 (xem mục "Quyết định" bên dưới).

## Global Constraints

- Không `git commit` (người dùng không yêu cầu); không thêm service mới; config tối giản.
- Giữ nguyên mã khách `KHxxxx`, mã đơn `DHxxxxxx`, ngày/trạng thái/kênh/thanh toán của 1.429 đơn → test dùng `KH0169`, `KH0164`, `KH0018` (khách chưa mua) vẫn đúng.
- `product_id` mới dạng `SP000001` cấp theo thứ tự sau làm sạch; cột `product_id` gốc của Lâm Thảo đổi tên `source_product_id` (không vào DB).
- Mọi giá trị "bổ sung" phải **suy ra từ chính dữ liệu nguồn** (tên, mô tả, thành phần, thương hiệu) hoặc là **chỉ số giả lập có seed cố định** (rating / review_count / qa_count) — ghi rõ trong docs là giả lập.
- Từ vựng `category` / `category_group` giữ đúng bộ của Hasaki (69 loại / 5 ngành) vì routine, prompt, docstring tool khớp chính xác chuỗi.
- Tất định: `random.Random(42)`; chạy lại ra đúng cùng file.
- Lưu bản Hasaki ở `data/seed_hasaki/` trước khi ghi đè.

## Quyết định

| Vấn đề | Cách xử lý |
|---|---|
| Thiếu `category` | Ưu tiên: (1) bảng `level_4 → category` cho các mục chỉ rõ loại sản phẩm; (2) đa số phiếu Hasaki theo `(level_2, level_3, level_4)`; (3) luật từ khoá trên tên cho "Chưa phân loại"; (4) `level_4`/`level_3` viết thường. In bảng kiểm tra. |
| Thiếu `category_group` | Đa số phiếu Hasaki theo `(l2,l3,l4)`; fallback theo `level_2` (Nước Hoa → Chăm Sóc Cơ Thể, Đồ Dùng Phòng Tắm → Chăm Sóc Cá Nhân). |
| `skin_type` gộp nhiều giá trị | Chuẩn hoá thành danh sách 5 giá trị chuẩn, nối `", "`; `graph_build` tách theo dấu phẩy. Sản phẩm chăm sóc da "Đang cập nhật" → suy từ cụm rõ ràng trong tên/mô tả ("da dầu", "da khô", "da nhạy cảm", "da mụn", "mọi loại da"). |
| `origin` "Đang cập nhật" | Lấy xuất xứ phổ biến nhất của cùng thương hiệu trong Lâm Thảo, rồi trong Hasaki; không có thì để trống. |
| `benefits` là đoạn văn | Nhãn công dụng chuẩn (từ khoá: dưỡng ẩm, kiềm dầu, giảm mụn, làm sáng, mờ thâm, chống nắng, phục hồi, làm dịu, chống lão hoá, se khít lỗ chân lông, làm sạch, tẩy tế bào chết, ngăn rụng tóc, giảm gàu, lưu hương, khử mùi, lâu trôi, che phủ…) + tối đa 3 gạch đầu dòng ngắn (≤120 ký tự) từ dòng "⇒/•/-/✓". Nối bằng `"; "`. |
| `main_ingredients` trống 55% | Trích hoạt chất đã biết từ `full_ingredients` + mô tả theo danh sách INCI→tên chuẩn (Niacinamide, Hyaluronic Acid, Salicylic Acid (BHA), Retinol, Vitamin C, Ceramide, Centella Asiatica, Panthenol (B5), AHA, Tranexamic Acid, Arbutin, Peptide, Zinc, Tea Tree, Allantoin, Squalane, Collagen, Azelaic Acid, Bakuchiol, Kojic Acid, Glutathione, Snail Mucin, Vitamin E, Zinc Oxide, Titanium Dioxide…), tối đa 6. |
| `volume` trống 35% | Regex trên tên rồi `specs` (`\d+(?:[.,]\d+)?\s?(ml|g|gr|l|miếng|viên|pcs)`). |
| rating / review / qa trống 100% | `review_count = round(sold * U(0.03,0.10))`; `rating = None` nếu `review_count == 0`, ngược lại `clip(N(4.55 + 0.1·log10(1+sold), 0.22), 3.8, 5.0)` làm tròn 1 số; `qa_count = round(review_count · U(0.1,0.4))`. Seed 42. |
| Tồn kho | `stock_quantity = max(total_inventory, 0)`, `is_active = available`. Graph: `Product.in_stock`. Tool gợi ý chỉ trả hàng còn hàng; tra chi tiết vẫn trả kèm "hết hàng". |
| Bán chạy thật | Cột mới `sold_count`; graph `Product.sold_count`; `sort_by="buyers"` dùng `buyers` rồi `sold_count` làm phụ. |
| Biến thể / link | Cột mới `variant_names`, `product_url`; vào graph + text embedding (khách hỏi "có màu nào"). |
| Làm sạch dòng | Bỏ dòng không tên / không giá / không category; bỏ `level_1 != "Sức Khỏe - Làm Đẹp"`; trùng tên giữ dòng đầu; `sold_count < 0 → 0`. |
| Đơn hàng | Giữ khung 1.429 đơn; ánh xạ **toàn cục** mỗi sản phẩm Hasaki cũ → 1 sản phẩm Lâm Thảo **cùng `category`** (fallback cùng `category_group`), ưu tiên thương hiệu đã ánh xạ cho thương hiệu cũ, trọng số `(sold+1)^0.5`, chỉ sản phẩm có giá. Gộp dòng trùng trong 1 đơn. Tính lại giá, giảm giá theo voucher, phí ship, tổng; tính lại `total_spent`, `order_count`, `last_order_date`, `membership_tier` (ngưỡng 2tr/6tr/15tr). Voucher `HASAKI5/10` → `LUXBERRY5/10`. |
| Dữ liệu cũ trong DB | `seed` xoá sản phẩm không còn trong file (sau khi thay `order_items`) — không TRUNCATE (giữ lịch hẹn). |

## Sửa sau review (ghi đè các dòng tương ứng ở trên)

1. **Nguồn gốc cố định:** `prepare-data` luôn đọc products/orders/customers cũ từ `data/seed_hasaki/` (sao lưu một lần), không bao giờ đọc lại `data/seed/` → chạy lại nhiều lần vẫn ra cùng kết quả.
2. **Seed:** trong 1 transaction: `DELETE order_items` → `DELETE products` → insert products → upsert customers/orders → insert order_items. (Trùng tên Hasaki–Lâm Thảo đã đo: 0, nhưng vẫn làm vậy cho chắc; lịch hẹn chỉ tham chiếu customers nên không mất.)
3. **`is_active` = còn kinh doanh**, giữ `TRUE`. Còn hàng suy ra từ `stock_quantity > 0` → graph `Product.in_stock`.
4. **Round-trip xlsx:** cấp `SP` bằng `read_products()` trên chính file vừa ghi; assert mọi dòng hàng trỏ đúng id + tên. Cắt ô > 32.000 ký tự, bỏ ký tự điều khiển, chuỗi bắt đầu bằng `=` thêm khoảng trắng đầu.
5. **Tiền:** đã đo trên `orders.json` hiện tại: `discount = round(subtotal × rate, -2)` với rate theo mã (HASAKI5 0,05 · HASAKI10 0,10 · VIP15 0,15), `shipping_fee = 0` nếu `Cửa hàng` hoặc `subtotal ≥ 300.000`, ngược lại 25.000; `total = subtotal − discount + shipping_fee`. Test tái tạo đúng file cũ trước khi áp lên dữ liệu mới. Mã đổi thành `LUXBERRY5/LUXBERRY10/VIP15`.
6. **Fan-in:** mỗi sản phẩm đích nhận tối đa `ceil(#cũ cùng loại / #mới cùng loại) + 1` sản phẩm nguồn; loại quá ít hàng thì tràn sang cùng ngành. In phân bố fan-in + top người mua.
7. **Ngày:** dời toàn bộ `order_date`, `last_order_date`, `joined_at` thêm +82 ngày để đơn mới nhất là 2026-11-10 (đơn "Đang giao" phải gần hiện tại).
8. **Hoạt chất:** chỉ trích từ `full_ingredients` + `main_ingredients` (ranh giới từ), chuẩn hoá cả `main_ingredients` sẵn có về tên chuẩn để node Ingredient dùng chung. Loại da suy luận bỏ câu phủ định ("không dành cho", "trừ"). Kiểm mẫu ~30 dòng mỗi trường.
9. **Retriever:** lấy dư (k×2) trước khi lọc `in_stock`.
10. Không thêm tool trong plan A (test khẳng định đúng 11 tool). `pg_dump` trước Task 6. Eval chạy theo lát để giữ quota; Cypher inline của eval phải cùng thứ tự sắp xếp với template.

## File Structure

| File | Trách nhiệm |
|---|---|
| Create `backend/src/chatbot/seeding/lamthao.py` | Làm sạch + bổ sung catalog Lâm Thảo → DataFrame đúng cột seed |
| Create `backend/src/chatbot/seeding/enrich.py` | Hàm thuần: tách loại da, trích hoạt chất, nhãn công dụng, dung tích, chỉ số giả lập |
| Create `backend/src/chatbot/seeding/category_map.py` | Bảng `level_4 → category`, luật từ khoá tên, ánh xạ ngành |
| Create `backend/src/chatbot/seeding/remap_orders.py` | Ánh xạ dòng hàng cũ → sản phẩm mới, tính lại tiền và hạng khách |
| Modify `backend/src/chatbot/cli.py` | Lệnh `chatbot prepare-data` |
| Create `backend/src/chatbot/db/migrations/versions/0004_product_store_fields.py` | Thêm `sold_count`, `variant_names`, `product_url` |
| Modify `backend/src/chatbot/seeding/postgres_loader.py` | Thêm cột, xoá sản phẩm thừa |
| Modify `backend/src/chatbot/knowledge/graph_build.py` | Tách loại da; `in_stock`, `sold_count`, `variant_names`, `product_url` |
| Modify `backend/src/chatbot/knowledge/indexing.py` | Text embedding có biến thể / tình trạng hàng |
| Modify `backend/src/chatbot/knowledge/cypher/products.py`, `personal.py`, `retriever.py` | Lọc `in_stock`, sắp xếp phụ `sold_count`, trả `in_stock` / `variants` |
| Modify `backend/src/chatbot/agent/tools/*.py`, `prompts.py` | Docstring / quy tắc: hết hàng, biến thể, dữ liệu giả lập |
| Modify `backend/mcp-toolbox/tools.yaml` | (kiểm tra) cột mới nếu cần |
| Tests `backend/tests/unit/test_lamthao.py`, `test_remap_orders.py`; sửa `test_seeding.py`, `test_build_kg.py` | |
| Modify `backend/evals/datasets/questions_100.py` | Persona + sản phẩm mốc theo dữ liệu mới |
| Docs `README.md`, `docs/3-cong-nghe-va-luong-chay.md` | Nguồn dữ liệu + trường giả lập |

## Tasks

### Task 1: Hàm bổ sung thuần (`enrich.py`) — TDD
**Files:** Create `backend/src/chatbot/seeding/enrich.py`; Test `backend/tests/unit/test_lamthao.py`
**Produces:** `split_skin_types(text) -> list[str]`, `infer_skin_types(text) -> list[str]`, `extract_actives(*texts, limit=6) -> list[str]`, `benefit_tags(text) -> list[str]`, `benefit_bullets(text, limit=3) -> list[str]`, `extract_volume(*texts) -> str|None`, `synth_reviews(sold, rng) -> (rating|None, review_count, qa_count)`.
- [ ] Test: `split_skin_types("Da thường/Mọi loại da, Da nhạy cảm, Da thường/Mọi loại da") == ["Da thường/Mọi loại da", "Da nhạy cảm"]`; `"Đang cập nhật" -> []`.
- [ ] Test: `infer_skin_types("Gel rửa mặt cho da dầu mụn") == ["Da dầu/Hỗn hợp dầu", "Da mụn"]`; câu không nêu → `[]`.
- [ ] Test: `extract_actives("Aqua, Niacinamide, Sodium Hyaluronate, Salicylic Acid")` chứa `"Niacinamide"`, `"Hyaluronic Acid"`, `"Salicylic Acid (BHA)"`, đúng thứ tự xuất hiện.
- [ ] Test: `benefit_tags("giúp kiềm dầu, giảm mụn và dưỡng ẩm")` ⊇ `{"Kiềm dầu", "Giảm mụn", "Dưỡng ẩm"}`; `benefit_bullets("A\n⇒ Ý một\n⇒ Ý hai")` = `["Ý một", "Ý hai"]`.
- [ ] Test: `extract_volume("Son Kem 3.5g")=="3.5g"`, `extract_volume(None, "Dung tích: 200ml")=="200ml"`.
- [ ] Test: `synth_reviews(0, Random(1))[0] is None`; với sold=5000: 3.8 ≤ rating ≤ 5, review_count > 0; tất định với cùng seed.
- [ ] Chạy fail → viết code → chạy pass: `cd backend; uv run pytest tests/unit/test_lamthao.py -q`.

### Task 2: Ánh xạ danh mục (`category_map.py`) + làm sạch catalog (`lamthao.py`) — TDD
**Files:** Create `category_map.py`, `lamthao.py`; Test thêm vào `test_lamthao.py`
**Consumes:** Task 1. **Produces:** `build_products(lamthao_json: Path, hasaki_xlsx: Path) -> pd.DataFrame` (cột = 23 cột Hasaki + `stock_quantity`, `is_active`, `sold_count`, `variant_names`, `product_url`; chưa có `product_id`), `map_category(l2,l3,l4,name, votes) -> (category, group)`.
- [ ] Test trên DataFrame nhỏ dựng tay: dòng không giá bị bỏ; trùng tên giữ dòng đầu; `level_1` khác bị bỏ; `source_product_id` không xuất hiện; `skin_type` chuẩn hoá; `origin` "Đang cập nhật" lấy theo thương hiệu; `sold_count=-5 → 0`; `is_active` theo `available`.
- [ ] Test `map_category`: `("Chăm Sóc Da Mặt","Làm Sạch Da","Tẩy Tế Bào Chết Da Mặt", ...) -> ("Tẩy tế bào chết da mặt","Chăm Sóc Da Mặt")`; `("Chăm Sóc Da Mặt","Chống Nắng Da Mặt","Chưa phân loại", ...) -> ("Kem chống nắng", ...)`; `("Nước Hoa","Nước Hoa Nữ","Chưa phân loại", ...)` → group `"Chăm Sóc Cơ Thể"`.
- [ ] Viết code; chạy trên dữ liệu thật in báo cáo: số dòng, phân bố category, % thiếu từng cột trước/sau, 14 loại routine đều > 0 (trừ "Dầu dưỡng da" nếu nguồn không có — ghi chú).

### Task 3: Ánh xạ đơn hàng (`remap_orders.py`) — TDD
**Files:** Create `remap_orders.py`; Test `backend/tests/unit/test_remap_orders.py`
**Consumes:** products DataFrame mới có `product_id`; Hasaki products cũ (qua `read_products(hasaki_xlsx)`); `orders.json`, `customers.json` cũ.
**Produces:** `remap(orders, customers, old_products, new_products, seed=42) -> (orders, customers)`.
- [ ] Test (dữ liệu nhỏ): mọi `product_id` mới tồn tại trong catalog mới; cùng sản phẩm cũ → cùng sản phẩm mới ở mọi đơn; category giữ nguyên khi catalog mới có; dòng trùng được gộp; `subtotal = Σ line_total`, `total = subtotal - discount + shipping_fee`; khách 0 đơn vẫn 0; `membership_tier` đúng ngưỡng; giữ `order_id/customer_id/order_date/status`.
- [ ] Viết code; chạy pass.

### Task 4: Lệnh `prepare-data` + migration + loader
**Files:** Modify `cli.py`, `postgres_loader.py`, `seeding/products.py`; Create migration `0004_product_store_fields.py`; Modify `test_seeding.py`.
- [ ] `chatbot prepare-data [--source data/LamThao_Data.json]`: sao lưu `data/seed/*` sang `data/seed_hasaki/` nếu chưa có; ghi `products.xlsx`, `orders.json`, `customers.json`; in báo cáo.
- [ ] `clean_products` bỏ cột `product_id` có sẵn trước khi chèn (phòng nguồn có cột này).
- [ ] Migration thêm `sold_count INTEGER NOT NULL DEFAULT 0`, `variant_names TEXT`, `product_url TEXT`; `PRODUCT_COLS` thêm 5 cột (`stock_quantity`, `is_active`, `sold_count`, `variant_names`, `product_url`).
- [ ] `seed`: sau khi thay `order_items`, `DELETE FROM products WHERE product_id <> ALL(%s)`.
- [ ] Test unit cập nhật; `uv run pytest tests/unit -q` pass.

### Task 5: Graph + truy vấn + tool
**Files:** `graph_build.py`, `indexing.py`, `cypher/products.py`, `cypher/personal.py`, `retriever.py`, `agent/tools/*.py`, `prompts.py`, `test_build_kg.py`.
- [ ] Test: `product_to_graph_document` với `skin_type="Da dầu/Hỗn hợp dầu, Da mụn"` sinh 2 cạnh `SUITABLE_FOR`; có `in_stock`, `sold_count`.
- [ ] Code: tách loại da; thêm thuộc tính; `PRODUCT_FIELDS` thêm cột.
- [ ] Cypher gợi ý (FILTER, RECOMMEND_FOR_ME, COMPLEMENTARY, ROUTINE_FOR_ME, SIMILAR, retriever) thêm `AND coalesce(p.in_stock, true)`; `buyers` hoà thì `coalesce(p.sold_count,0) DESC`. Chi tiết sản phẩm trả `in_stock`, `variant_names`, `product_url`.
- [ ] Prompt: không chốt mua hàng hết hàng; nêu màu/biến thể khi khách hỏi; rating là đánh giá trên cửa hàng.
- [ ] `uv run pytest tests/unit -q` pass.

### Task 6: Nạp dữ liệu thật + test tích hợp
- [ ] `docker compose up -d neo4j postgres redis`; `uv run chatbot migrate`; `uv run chatbot prepare-data`; `uv run chatbot seed`; `uv run chatbot build-kg --yes --drop-memory`.
- [ ] Kiểm tra số liệu graph (Product, Category, SkinType = 5, BOUGHT_TOGETHER > 0, RoutineStep gắn ≥ 12 category).
- [ ] `uv run pytest -q` (toàn bộ, gồm integration/api) — sửa đến khi pass.

### Task 7: Bộ đo 100 câu theo dữ liệu mới + chạy chatbot thật
- [ ] Chọn lại persona theo hồ sơ mới (P_SKIN mua nhiều đồ da mặt, P_HAIR đồ tóc, P_MIX hỗn hợp có dầu gội & dầu xả, P_SUN có kem chống nắng, P_ROUT/P_ROUT2 có ≥2 bước routine, P_NEW không đơn) bằng truy vấn; thay các tên Hasaki cứng (Milaganics, CeraVe, La Roche-Posay, Bioderma, vitamin C…) bằng sản phẩm Lâm Thảo tương đương truy từ graph.
- [ ] `uv run python -m evals.run_100 --gt-only` (đáp án chuẩn đủ, không câu nào rỗng ngoài dự kiến).
- [ ] Chạy thật `uv run python -m evals.run_100` (nền) + `run_chitchat --llm`; đọc báo cáo, đối chiếu từng câu sai với dữ liệu, sửa prompt/tool/eval; chạy lại các câu sai (`--redo`).
- [ ] Hỏi tay thêm các luồng nghiệp vụ: tư vấn theo loại da + ngân sách, hỏi màu son, sản phẩm hết hàng, tra đơn, đặt lịch.

### Task 8: Docs
- [ ] README + `docs/3-cong-nghe-va-luong-chay.md`: nguồn Lâm Thảo, quy tắc làm sạch/bổ sung, trường giả lập, lệnh `prepare-data`.
