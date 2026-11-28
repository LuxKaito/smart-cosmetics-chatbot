# Cải thiện sau rà soát chatbot + phân tích da (23/11/2026)

## Vì sao

Rà soát ngày 23/11 (số đo từ `2026-11-22_luxberry-release` + tài liệu chính thức của Anthropic, OpenAI, Google Gemini, LangChain,
Neo4j, Ultralytics, MediaPipe) cho thấy chatbot còn các lỗi đo được và phân tích da chưa có bước hỏi đồng ý lưu ảnh. User giao tự
quyết và sửa; project là đồ án khoá luận, không thu bộ ảnh selfie.

## Nguyên tắc

- Mỗi việc ghi căn cứ: ĐÃ ĐO (mã câu trong bộ đánh giá) hoặc TÀI LIỆU (đường dẫn). Việc "tài liệu" phải có phép đo trước / sau; không
  cải thiện thì bỏ, không giữ code thừa.
- Không thêm bộ chặn regex mới (4 bộ chặn thêm ngày 22/11 đều phải sửa bắt nhầm; Anthropic: "hardcoding complex, brittle logic").
  Sửa ở tool / tham số / cấu hình gọi model trước.
- Viết bộ câu hỏi MỚI và khoá lại TRƯỚC khi sửa hành vi (bước 2); chỉ chạy nó ở bước cuối. Sửa chatbot chỉ dựa trên lỗi ở dev.
- Đóng băng code trong lúc một lần đo đang chạy; đo xong mới sửa tiếp. Sửa bộ chấm thì chấm lại mọi lần chạy và so từng câu.

## Các bước

### 1. Việc đang dở + lỗi tool đã đo
- U-021: model tự đặt `category_group="Chăm Sóc Da Mặt"` làm quy tắc "trị -> serum / kem dưỡng" không chạy -> quy tắc áp cả khi ngành
  hàng là chăm sóc da mặt (chỉ bỏ qua khi model nêu LOẠI cụ thể hoặc ngành hàng khác). Căn cứ: ĐÃ ĐO; Anthropic "Building effective
  agents" (poka-yoke tham số tool).
- E-002: "5 sản phẩm khác" — `filter_products` nới công dụng xong chỉ còn 1 dòng rồi dừng (các bước nới sau chỉ chạy khi 0 dòng) ->
  khi khách xin THÊM (`exclude_shown`) mà kết quả ít hơn `limit`, bổ sung bằng bước nới kế tiếp (giữ loại sản phẩm), có ghi chú.
- Bộ chấm: "24K Gold" không phải giá; tên in đậm "Chọn X nếu:" không phải tên sản phẩm; tên in đậm chung của hơn 3 sản phẩm anh em
  ("Sữa Tắm Nước Hoa Tesori D'Oriente") là nhắc cả dòng, không gán cho 2 sản phẩm trùng phần đầu tên.

### 2. Bộ câu hỏi mới, khoá trước khi sửa tiếp (đề v4.3, nhóm V, ~40 câu, chỉ ở test)
- Viết theo tình huống khách thật chưa có trong đề: mô tả triệu chứng không nêu loại sản phẩm, xin thêm / xin khác nhiều lượt, hỏi
  giá theo dung tích, so sánh, câu lẫn hai ý, tiếng lóng. Đáp án lấy từ PostgreSQL như các nhóm khác. Không xem kết quả nhóm V để sửa.

### 3. Tìm ngữ nghĩa trả nhầm loại (ĐÃ ĐO: F-001 "da bong tróc" -> phấn nước; U-023; F-013)
- `search_products_semantic` thêm tham số ngành hàng (enum 5 ngành có thật) và lọc trong truy vấn; khi model không truyền, code suy
  ngành hàng từ câu khách (da / mụn / thâm -> Chăm Sóc Da Mặt; tóc / gàu -> Chăm Sóc Tóc...). Căn cứ: LangChain "retrieval
  optimization" (lọc metadata là cách chắc nhất để giới hạn phạm vi tìm); Neo4j GraphRAG (lọc trong Cypher của mình vì retriever
  hybrid không nhận filter).
- Đo: tỉ lệ kết quả đúng ngành hàng trên các câu nhóm F + U của dev trước / sau (không gọi model). Reranker cross-encoder CHỈ làm nếu
  sau bước lọc vẫn còn sai loại (thêm model ~570 MB, chưa kiểm tiếng Việt).

### 4. Model hỏi lại thay vì tìm + rút đầu vào (ĐÃ ĐO: F-001, F-003; ~8.000 token vào mỗi lần gọi; 251/303 câu 2 lần gọi)
- Lượt tìm sản phẩm (khách nêu loại / nhu cầu, không phải câu trống): lần gọi model ĐẦU của lượt ép phải gọi tool
  (`request.override(tool_choice=...)`, Gemini function calling mode ANY). Căn cứ: Gemini docs function calling; `ModelRequest.tool_choice`
  có trong langchain 1.3.15 (đã grep). Thử trên 20 câu dev trước; không ổn định thì bỏ.
- Chỉ gửi nhóm tool hợp ý định (đặt lịch / đơn hàng / sản phẩm) — `scope_tools.py` đã có cơ chế, mở rộng nó thay vì thêm middleware.
- Evaluator: đo có / không có trên dev khi hạn mức ổn (lần đo 22/11 nó tạm dừng 238 lần nên chưa có số). Chưa đổi gì trước khi đo.

### 5. Phân tích da
- Lưu ảnh: ô chọn "Lưu ảnh để theo dõi tiến triển" KHÔNG chọn sẵn; không chọn thì chỉ lưu số liệu; ghi thời hạn lưu; nút xoá đã có.
  Căn cứ: quyết định của user 23/11; NĐ 356/2025 (dữ liệu nhạy cảm phải báo rõ, không đồng ý mặc định). API nhận cờ `store_photos`.
- Mức độ mụn: khi ba góc cho mức khác nhau thì hiện khoảng ("nhẹ – vừa"). Không huấn luyện lại mô hình (không có ảnh selfie kiểm chứng).

### 6. Đo lại + tài liệu
- Chạy cả đề (kể cả nhóm V) 1 lần; tập test 3 lần -> pass^3 của bản mới; rubric trên các câu có kỳ vọng dạng chữ.
- Tài liệu: sửa mục "Tóm tắt" đã cũ ở docs/3; thêm "Giới hạn & hướng phát triển" (AGPL-3.0 của Ultralytics, giấy phép dữ liệu, luật dữ
  liệu cá nhân mới, chưa đo trên selfie, structured output để code dựng giá, cache câu trả lời, gói Gemini trả phí).

### 7. File PDF mô tả đầy đủ project (user yêu cầu 23/11)
- Làm SAU bước 6 để số liệu là của bản cuối. Đọc lại toàn bộ docs/, README, plan, mã chính trước khi viết; nội dung: bài toán, kiến
  trúc, công nghệ + phiên bản, luồng chạy chatbot và phân tích da, dữ liệu, bảo mật, bộ đánh giá + kết quả, chi phí, giới hạn, hướng
  phát triển; dùng lại hình sơ đồ sẵn có trong docs/images. Người đọc: hội đồng / giảng viên chấm khoá luận.

## Điều chỉnh sau review (23/11)

- **Bước 2:** chạy nhóm V MỘT lần ngay sau bước 1 để có mốc "trước", chỉ giữ điểm tổng (không đọc từng câu để sửa); ghi điểm lần
  đầu trước mọi sửa bộ chấm. Nhóm V phải có cả các ca "KHÔNG được kích hoạt" (câu trống, hỏi cách dùng, y tế, da đầu, cơ thể, môi,
  trang điểm có chữ "da") vì lỗi lặp lại của đợt 22/11 là bắt nhầm. So v4.3 với v4.2: chỉ thêm dòng nhóm V.
- **Bước 3:** chẩn đoán trước khi thiết kế — in 5 kết quả của F-001 kèm điểm vector / full-text (điểm 1.000 có thể do nhánh từ khoá
  khớp "bong tróc", khi đó lọc ngành hàng không phải cách chữa). KHÔNG suy ngành hàng bằng từ khoá (chính là kiểu regex đã cấm): bắt
  đầu bằng tham số enum do model điền, đo tỉ lệ model điền; tool đã lấy dư rồi lọc trong Python nên lọc sau truy vấn nếu metadata có
  ngành hàng. Nhãn đo: `checks.spec` của các câu dev (nhóm U không có ở dev).
- **Bước 4:** F-001 đã gọi tool rồi mới hỏi lại nên không phải căn cứ cho việc ép gọi tool. Trước hết thêm bộ đếm số lần bộ chặn sinh
  lại theo từng loại vào kết quả (hiện `regenerate` chỉ đếm Evaluator). Đếm token riêng cho system prompt và schema tool trước khi cắt
  tool. Thử nghiệm rẻ: so hai model làm Advisor trên cùng 30 câu dev × 3 lần (lần đo 22/11: lượt do model dự phòng trả lời trung vị
  3,7 s so với 6,9 s, tỉ lệ đạt tương đương — chưa kiểm soát loại câu). Ép gọi tool chỉ làm nếu số "lượt tìm sản phẩm không gọi tool"
  trên dev đủ lớn, và phải còn hiệu lực khi chuyển model dự phòng.
- **Bước 5:** khoảng mức độ mụn tính bằng cách đếm lại ảnh CHÍNH DIỆN ở 2–3 ngưỡng tin cậy (ảnh nghiêng chỉ thấy một má nên luôn
  lệch); đo trên 27 ảnh test: khoảng xuất hiện bao nhiêu lần và có chứa mức đúng không; chỉ để HIỂN THỊ, `acne_level` lưu vẫn một mức
  (routine, tiến triển, lời giải thích, tool chat đều đọc nó). Trước khi cho không lưu ảnh: liệt kê mọi nơi đọc ảnh (hành trình da,
  trang báo cáo, thẻ chat, chuyển hồ sơ khách vãng lai, tải ảnh từ điện thoại) và định hành vi khi không có ảnh. Không ghi thời hạn
  lưu nếu code không thực thi. Phải build lại container web; gửi user ảnh chụp ô đồng ý.
- **Bước 6:** chạy bài đo trước, rubric SAU CÙNG (rubric dùng chung model với Evaluator). Ghi vào summary: tỉ lệ câu do model dự phòng
  trả lời và số lần Evaluator tạm dừng. Cập nhật cả THANG_DO.md.
- **Bước 7:** số liệu lấy từ lần đo cuối; không đưa tên / địa chỉ khách xuất hiện trong câu trả lời; ghi rõ tỉ lệ đạt là mức trên và
  là hỗn hợp hai model.
- **KH0169:** ngừng đẩy thêm experiment lên LangSmith cho tới khi user trả lời.

## Không làm đợt này
- Structured output cho câu trả lời (đổi kiến trúc, chưa rõ flash-lite hỗ trợ kèm tool); semantic cache (dễ lệch giá); stream từng chữ
  (vướng bộ chặn); huấn luyện lại YOLO / thêm lớp gây nhiễu (không có ảnh selfie kiểm chứng).

## Rủi ro
- Ép gọi tool có thể làm model gọi tool cho câu không cần -> chỉ bật khi câu khách có loại sản phẩm / nhu cầu và chưa có tool nào chạy.
- Lọc ngành hàng suy sai -> không suy được thì không lọc (như hiện tại); có ghi chú trong output tool.
- Hạn mức free: các lần đo có thể kéo qua giờ làm mới (15:05).

## Nhật ký thực hiện

- **Bước 1 xong (23/11):** unit 574, integration 73; chấm lại mọi lần chạy chỉ đổi E-024, O-012, U-020 của `luxberry-release`
  (322 -> 325/330). Đã deploy.
- **Bước 2 xong:** đề v4.3 = 375 câu (dev 231 không đổi, test 144); 330 dòng cũ không đổi dòng nào, thêm 45 dòng nhóm V. Ba đáp án
  (V-039, V-042, V-045) sửa TRƯỚC lần chạy đầu. Thêm vào kết quả: `guard_regenerations` (số lần từng bộ chặn bắt viết lại) và
  `evaluator_errors`.
- **Mốc "trước" của nhóm V** (`2026-11-23_luxberry-v43-baseline`, bản sau bước 1, trước mọi sửa bộ chấm, chỉ ghi điểm tổng):
  **41/45 (91,1 %)**; bộ chặn bắt viết lại 13 lần / 43 câu có gọi model (denies 7, wrong_price 4, too_few 1, ungrounded 1);
  Evaluator lỗi / tạm dừng 48 / 50 lần gọi; 15 / 43 câu do model dự phòng trả lời; P50 7,5 s, P95 25,6 s.
- **Chẩn đoán bước 3:** với "da hay bong tróc", nhánh vector cho điểm gần bằng nhau (0,735–0,739, đứng đầu là phấn nước), nhánh
  full-text khớp chữ rời (son tint, dán mi); cách gộp max-normalized đẩy cả hai lên 1,000. Đo ngoại tuyến 14 câu dev (nhóm F, S có
  `spec.category`): lọc đúng ngành hàng chỉ nâng tỉ lệ kết quả đúng loại 49 % -> 55 %, số câu có ít nhất một kết quả đúng vẫn 10/14.
- **Đầu vào mỗi lần gọi:** system prompt 14.126 ký tự; schema 19 tool 15.448 ký tự (`scope_tools` đã bỏ nhóm đặt lịch / đơn hàng khi
  không cần, còn 12 tool ≈ 11.000 ký tự). Hai phần ngang nhau.
- **Số "trước" trên dev (nhóm C, F, L, T × 3 lần, `before-r1..r3`):** đạt 36/37, 37/37, 37/37 (pass^3 36/37) -> lỗi "hỏi lại thay vì
  tìm" không tái hiện; số lượt không gọi tool mỗi lần là 8 và đều là câu đúng ra phải hỏi lại. **Bỏ việc ép gọi tool (không có căn cứ).**
- **Bước 3 — quyết định: KHÔNG đổi cách tìm đợt này.** Đo ngoại tuyến 46 câu dev có `spec.category`: đúng loại trong 5 kết quả đầu —
  gộp 54 % (B, C) / 77 % (F) / 28 % (S, gõ không dấu); chỉ vector 47 % / 77 % / 15 %; chỉ full-text 71 % / 83 % / 38 %. Nhánh vector yếu
  nhất, nhưng phép đo này không phủ đúng ca lỗi (câu mô tả triệu chứng không nêu loại) nên chưa đủ căn cứ đổi. Ghi vào hướng phát
  triển: reranker cross-encoder hoặc dựng lại văn bản nhúng theo kiểu câu hỏi.
- **Evaluator — quyết định: GIỮ.** So cặp 23 câu có gọi tool: Evaluator chạy 12,5 s / câu, tắt 6,7 s (chậm hơn ở 22/23 câu), bắt viết
  lại ~1/3 số câu; bộ chấm tất định cho đạt như nhau. Kiểm toán 14 câu (ghi từng lời chê + dữ liệu tool đầy đủ): 6/11 bản nháp bị chê
  và MỌI lời chê đều đúng khi đối chiếu (thêm công dụng "kiềm dầu" không có trong `benefits`, "794 lượt mua" của sản phẩm khác, độ pH
  và "chống mồ hôi" không có trong dữ liệu); câu trả lời cuối đã được sửa. Đây là lỗi bộ chấm tất định không đo được -> giữ, ưu tiên
  đúng hơn nhanh. Một lỗi quá tải làm Evaluator nghỉ 300 s (`EVALUATOR_PAUSE`) nên nhiều lần đo trước nó gần như không chạy.
- **Giảm lỗi từ bản nháp:** thêm quy tắc + ví dụ vào prompt (thuộc tính nêu cho một sản phẩm phải có trong dữ liệu của chính nó);
  cùng 14 câu: bản nháp bị chê 6/11 -> 3/10 (mẫu nhỏ, đúng hướng).
- **Bộ chặn bắt nhầm (mỗi lần tốn tới 2 lượt gọi model):** `denies` bắt cả câu trung thực "chưa có loại ghi đúng pH 5.5, nhưng có..."
  và câu "chưa có thông tin <thuộc tính>" -> chỉ bắt khi câu trả lời không giới thiệu sản phẩm nào của tool và không phải thiếu
  thuộc tính; phát lại 1.326 lượt dev: 17 -> 1 lần bắt. `wrong_price` bắt ngân sách khách nêu ở lượt trước / gõ không dấu ("duoi
  300k") và ngưỡng do trợ lý nêu ("dưới 150.000đ") -> nhận số tiền khách nêu ở mọi lượt, bỏ qua số đứng sau từ chỉ ngưỡng; giá đọc
  sai vẫn bị bắt (test).
- **Rubric trên câu gợi ý sản phẩm không dùng được để so:** dữ liệu tool lưu trong kết quả bị cắt ở 4.000 ký tự (giám khảo tưởng sản
  phẩm cuối danh sách là bịa) và giám khảo trừ điểm câu hỏi thêm ở cuối. Đã nâng mức lưu lên 16.000 ký tự cho các lần đo sau.

## Bước 8 — Chuẩn hoá cột công dụng (user nêu 23/11, đã đồng ý sửa)

### Hiện trạng đã đo
- Neo4j: 4.911 nút Benefit, 4.743 (97 %) chỉ gắn 1 sản phẩm, độ dài trung vị 60 ký tự. Chỉ 37 cụm dùng cho >= 5 sản phẩm — chính là
  các nhãn chuẩn do `seeding/enrich.py` suy ra (Dưỡng ẩm 865, Làm dịu da 553, Kiềm dầu 498...). Phần còn lại là tối đa 3 gạch đầu
  dòng mô tả của từng sản phẩm, ghép chung vào cột `benefits` (`join_benefits(tags, bullets)`) rồi bị tách thành nút.
- Hasaki (bản cũ): cụm cũng dài (trung vị 62 ký tự) nhưng ít hơn (2,6 cụm / sản phẩm so với 5,3) và dùng lại nhiều hơn (735 cụm
  dùng cho >= 5 sản phẩm) — cũng chưa phải nhãn chuẩn.
- Nhãn chuẩn cũng dính nhầm: 18 / 23 kem che khuyết điểm mang nhãn "Mờ thâm" (văn bản có "che quầng thâm"); 75 sản phẩm Trang Điểm
  mang "Mờ thâm", 84 mang "Chống lão hoá".
- Các nút khác: SkinType 5, Origin 26, Brand 313, Category 60 — ổn. Ingredient 1.834 nút, 83 % chỉ 1 sản phẩm (thành phần riêng
  của từng hãng) — để nguyên đợt này, ghi vào giới hạn.
- Hệ quả đã gặp: lọc `benefit CONTAINS 'thâm'` khớp câu "Che phủ quầng thâm mắt..." (U-021); `filter_products` chỉ trả 4 công dụng
  đầu, lẫn tên màu ("Mint Green Color") nên model tự suy diễn công dụng; output tool dài.

### Thiết kế
- `benefits` = CHỈ nhãn chuẩn (từ vựng có kiểm soát trong `BENEFIT_RULES`), ngăn cách "; ". Nút Benefit = nhãn chuẩn.
- Cột mới `highlights` (TEXT) = tối đa 3 gạch đầu dòng mô tả của riêng sản phẩm. Trong Neo4j là thuộc tính `Product.highlights`
  (danh sách), KHÔNG là nút; có trong `Product.text` (dòng "Điểm nổi bật") để tìm ngữ nghĩa vẫn thấy, và trong
  `get_product_details`; không có trong kết quả lọc danh sách.
- Nhãn đặc trị da (Mờ thâm, Giảm mụn, Chống lão hoá, Phục hồi da, Se khít lỗ chân lông) không gán cho ngành Trang Điểm.

### Việc làm
1. `seeding/enrich.py` + `seeding/lamthao.py`: tách `benefits` / `highlights`; thêm chặn nhãn đặc trị cho Trang Điểm.
2. Migration 0010 thêm cột `highlights`; `postgres_loader`, `prepare.py`, `graph_build` (thuộc tính), `indexing` (Product.text),
   `cypher/products.py` (PRODUCT_PROFILE trả `highlights`; danh sách trả đủ nhãn).
3. Chạy `prepare-data` (hạt giống cố định) và SO với `data/seed/products.xlsx` cũ: chỉ hai cột này được đổi; không đổi thì dừng.
4. Áp vào hệ đang chạy mà KHÔNG xoá dữ liệu người dùng (đồ thị có 7 SkinAnalysis, 6 UserFact): cập nhật 2 cột trong PostgreSQL
   theo product_id; trong Neo4j gỡ liên kết HAS_BENEFIT cũ, nối nhãn chuẩn, ghi `highlights`, xoá nút Benefit mồ côi, dựng lại
   `Product.text` và nhúng lại. Sao lưu bảng products và danh sách liên kết cũ trước khi sửa.
5. Đề: sinh lại (câu "công dụng gì" của nhóm A lấy đáp án từ cột `benefits`), so từng dòng với v4.3, ghi errata, tăng phiên bản.
6. Đo: unit + integration; chạy dev các nhóm A, B, C, F, G, H × 3 trước (bản hiện tại) và sau; nhóm V không đọc.

### Rủi ro
- `prepare-data` không tất định -> bước 3 phát hiện; khi đó cập nhật 2 cột bằng script riêng thay vì thay cả file seed.
- Bỏ gạch đầu dòng khỏi nút làm lọc theo công dụng hẹp hơn (vd. "chống nước" đã là nhãn riêng; "gàu", "rụng" là nhãn) -> đo các câu
  nhóm B, C, F có lọc công dụng trước / sau.
- Nhúng lại 2.288 văn bản: vài phút trên GPU của máy; trong lúc đó tìm ngữ nghĩa trả ít kết quả hơn.

### Nhật ký bước 8 (chuẩn hoá công dụng) — hướng dẫn mới của user: DỮ LIỆU ĐÚNG TRƯỚC, sau đó mới sửa chatbot; bỏ code vá phức tạp

- **Rà soát toàn bộ dữ liệu sản phẩm** (`data/backup-2026-11-23/audit_data.py`): 2.288 sản phẩm, 5.188 phân loại; tên không trùng;
  không có giá bán > giá gốc; giá cấp sản phẩm luôn là giá của một phân loại có thật (99 sản phẩm = phân loại rẻ nhất CÒN HÀNG);
  thương hiệu / danh mục đủ 100 %, xuất xứ 98 %. Loại da chỉ có ở 38 % (chăm sóc da mặt 63 %): nguồn không ghi — trong 339 sản phẩm
  da mặt thiếu loại da chỉ 11 mô tả nêu rõ -> KHÔNG tự điền. Vấn đề chính là cột công dụng.
- **Độ chính xác nhãn cũ** (đọc tay 66 cặp sản phẩm–nhãn so với văn bản gốc): ~5 sai (8 %) theo 3 kiểu — "dầu thừa" của sữa rửa mặt
  thành Kiềm dầu; "thông thoáng lỗ chân lông" thành Se khít; dụng cụ / đồ trang điểm mang nhãn chăm sóc da.
- **Từ vựng mới: 33 nhãn**, mỗi nhãn giới hạn theo ngành (`seeding/enrich.py: BENEFIT_RULES`); thêm nhãn cho trang điểm (Lên màu
  chuẩn, Mịn lì, Căng bóng, Bắt sáng, Nâng tông, Dày và cong mi), tóc (Suôn mượt, Bồng bềnh), răng miệng (Trắng răng, Thơm miệng).
  Dụng cụ / phụ kiện / dao cạo không mang nhãn công dụng. Sản phẩm không có nhãn: 444, trong đó ~250 là dụng cụ / dao cạo / phụ kiện.
- **Tool lọc**: đổi cách khách gọi sang nhãn chuẩn bằng chính bộ mẫu gắn nhãn (`benefit_tags_for_query`) rồi lọc ĐÚNG nhãn; đã xoá
  quy tắc "trị thâm" (FACE_TREAT, NOT_FACE_CARE, TREAT_CATEGORIES...), bảng BENEFIT_ALIASES, bước "nới về từ khoá dài nhất".
- `prepare-data` tất định cho sản phẩm (chỉ cột `benefits` đổi ở 1.932 dòng + cột mới `highlights`; orders / variants giống hệt)
  nhưng GHI ĐÈ `customers.json` (2 khách đã sửa tay họ tên / giới tính ngày 19/11) -> đã khôi phục từ bản sao lưu.
- Sao lưu bền: `data/backup-2026-11-23/` (thư mục seed cũ, cột benefits của PostgreSQL, liên kết HAS_BENEFIT của Neo4j, các script
  rà soát / áp dụng).
- **Áp vào hệ đang chạy** (`data/backup-2026-11-23/apply_benefit_labels.py`): nút Benefit 4.911 -> 33; đồ thị khớp PostgreSQL ở cả
  2.288 sản phẩm; `Product.text` dựng lại và nhúng lại toàn bộ; dữ liệu của khách còn nguyên (7 SkinAnalysis, 3 Episode, 6 UserFact).
- **Lỗi do chính script áp nhãn gây ra, đã sửa**: ô trống của `benefits` / `highlights` bị ghi vào PostgreSQL thành chữ "NaN"
  (437 và 531 dòng; đồ thị không bị) -> đặt lại NULL, sửa script (`astype(object)` trước khi đổi NaN thành None), so lại với seed.
- **Rà nhãn còn sót** (so câu công dụng gốc với nhãn đã gắn, đọc tay mẫu của từng nhãn thêm): thêm cách nói đồng nghĩa chắc chắn
  đúng — "bổ sung / cung cấp / duy trì độ ẩm" (+177 Dưỡng ẩm), "phục hồi", "hàng rào" (+162 Phục hồi da), "xỉn màu", "trắng sáng"
  (+49 Làm sáng da), "mi dài / cong / dày" (+21), "vết thâm" (+17), "bám lâu" (+13), "sưng tấy / làm dịu mụn" (+13), "che mờ" (+10),
  "xoa dịu" (+6), "mượt mà", "răng trắng". KHÔNG thêm mẫu dễ dính nhầm ("bã nhờn", "lỗ chân lông", "mùi hương", "mịn").
  Nhãn chăm sóc da chỉ gắn cho ngành da mặt + cơ thể (gỡ "Se khít lỗ chân lông" khỏi dung dịch vệ sinh, "Làm dịu da" khỏi kem đánh
  răng...). Sau cùng: 6.086 liên kết HAS_BENEFIT, trung bình 2,66 nhãn / sản phẩm, 413 sản phẩm không nhãn (đa số là dụng cụ).
- **Bộ ánh xạ lời khách -> nhãn** (`benefit_tags_for_query`): câu nói rõ "tóc" / "da" chỉ nhận nhãn của bên đó ("phục hồi tóc" trước
  đó ra cả Phục hồi da); khi không mẫu nào khớp thì dò từ khoá ngắn (`QUERY_KEYWORDS`: "trị thâm" -> Mờ thâm, "sạch mụn" -> Giảm mụn).
- **Tìm ngữ nghĩa lấy dư gấp 4** (trước gấp 2) rồi mới bỏ hàng hết: 6/62 câu dev trước đó trả dưới 5 món còn hàng, nay 0; thêm ~8 ms.
- `graph_build.product_to_graph_document` ghi `highlights` -> dựng lại đồ thị từ đầu cho kết quả giống hệ đang chạy.
- Kiểm chéo sau 6 lần chạy `prepare-data`: variants / orders / customers giống hệt bản sao lưu; products chỉ khác cột `benefits`
  và cột mới `highlights`; PostgreSQL khớp seed. Đề v4.4 so với v4.3: chỉ đổi A-013, A-018, A-023, A-028 (đáp án công dụng) và
  U-021 (errata). Test: 580 đơn vị + 73 tích hợp qua. Tìm ngữ nghĩa sau nhúng lại (B/C dev, đúng loại trong 5 kết quả đầu): gộp
  52 %, vector 46 %, full-text 70 % (trước: 54 / 47 / 71) — không đổi đáng kể.
- **Đo trước / sau trên dev nhóm A, B, C, F, G, H (92 câu, mỗi bên một lần)**: trước 90/92, sau 91/92 (đã chấm lại cả hai bằng bộ chấm và đề hiện hành; trong 90 có A-018 trượt vì đáp án công dụng của đề đổi theo dữ liệu mới); câu đổi:
  F-003 "môi khô nứt nẻ" trượt -> đạt (nay tìm ngay), B-013 "Serum có Niacinamide" đạt -> trượt một lần (model quên truyền loại;
  chạy lại 3 lần đều đạt). Trung vị 7,0 s -> 5,9 s; đầu ra tool trung bình 2.496 -> 2.520 ký tự (không đổi). Một lần chạy mỗi bên,
  trong khi các lần lặp trước đó dao động 2–3 câu, nên kết luận chỉ là "không tệ đi".
- **Địa chỉ giao hàng không còn nằm trong đồ thị**: `graph_build` từng chép `shipping_address` lên nút Order (không tool nào đọc);
  đã bỏ khỏi mã và gỡ khỏi 1.429 nút đang chạy. Tool đơn hàng vẫn đọc địa chỉ từ PostgreSQL của chính khách.
- **Hai test API lỗi thời** (kịch bản "chỉ giới thiệu 1 sản phẩm" bị bộ chặn `too_few` yêu cầu nêu thêm) đã sửa theo hành vi mới.
  Bài học: chạy cả `tests/api`, không chỉ unit + integration. Toàn bộ: 731 test đạt.

### Nhật ký bước 5 — lưu ảnh phân tích da có hỏi đồng ý (23/11)

- Backend: `SkinAnswersIn.keep_photos` (mặc định false); bản nháp giữ ảnh tạm (`photo_consent` false); `finalize_analysis` xoá ảnh
  và viền mặt khi khách không đồng ý, giữ cột `photos` làm danh sách góc đã chụp; `has_photo` = bản nháp hoặc đã đồng ý; `photo()`
  và `claim()` theo đúng cờ này; `purge_expired` dọn cả bản nháp bỏ dở của khách đã đăng nhập (trước chỉ dọn khách vãng lai).
- Giao diện: ô "Lưu ảnh để so sánh các lần sau" ở bước câu hỏi của trang Phân tích da và của thẻ trong chat, mặc định không chọn.
- Kiểm thử thật trên bản đã triển khai (KH0007, gửi ảnh trong chat, không tick): bản ghi `photo_consent = false`, `photo_path` rỗng,
  viền mặt rỗng, ảnh không còn trong kho R2; dữ liệu thử đã xoá. Ảnh màn hình: `docs/images/huong-dan/ui-15-luu-anh-dong-y.png`.
- KHÔNG làm: hiển thị "khoảng mức mụn" theo nhiều ngưỡng tin cậy (ý tưởng ở bước 5). Lý do: thêm một lớp diễn giải trên mô hình
  mới đo 27 ảnh, không kiểm chứng được khi chưa có ảnh tự chụp; giao diện đã ghi "mức ước tính". Ghi vào hướng phát triển.

### Nhật ký bước 6–7 — đo chốt và tài liệu (23/11)

- Đề v4.4 (375 câu). Bộ chấm: thay danh sách cụm "chưa có thông tin" bằng một mẫu chung (từ phủ định + từ chỉ thông tin); kiểm trên
  2.081 câu trả lời đã lưu: chỉ thêm đúng 3 câu vốn bị chấm trượt oan, không câu nào đổi theo chiều ngược lại.
- Ba trợ lý phụ đối chiếu 4 tài liệu + `api.md` với mã nguồn; đã sửa các câu lỗi thời (mô hình mụn AcneSCU + QĐ 75, 13 middleware,
  10 phép kiểm, `/skin` chỉ dùng camera, kho ảnh R2, lệnh `build-image-index`, 375 câu / 22 nhóm, 731 test...). Hai hình luồng Phân
  tích da và hình năm dịch vụ đã vẽ lại. Ảnh màn hình có khung đỏ của tài liệu 2 vẫn là giao diện cũ (đã ghi chú trong tài liệu).
- Báo cáo tổng hợp: `docs/bao-cao-du-an.md` -> `docs/bao-cao-du-an.pdf` (dựng bằng `uv run docs/build.py pdf`).
- **Đo chốt (`luxberry-v44-final`, code đóng băng, 375 câu)**: lúc chạy 362/375; sau khi sửa 5 chỗ chấm oan + 1 câu ra đề sai (V-040,
  đề thành v4.5) và chấm lại đồng đều: **368/375 (98,1 %; 96,2–99,1 %)**; giá 697/701, 0 tên bịa, tiêu chí 492/495, bảo mật 14/14;
  P50 5,4 s / P95 14,5 s; 0,0039 USD / câu. pass^3 trên test 144 câu: 135/144 (93,8 %), pass^1 96,3 %; nhóm V 40/45 (một lần), 38/45
  (cả ba lần). Khoảng 51 % lượt có phần chạy bằng model dự phòng (đạt 175/178 so với 165/168 ở lượt không dự phòng); Evaluator bị bỏ
  qua 65 lượt.
- **Sửa sau đo chốt** (nhóm V từ đây không còn là tập chưa thấy): (1) `booking_login_guard` không còn nuốt câu hai ý của khách vãng lai
  (có nêu loại sản phẩm thì chuyển cho AI); lời nhắc khách vãng lai nói rõ đặt lịch cần đăng nhập; (2) `asks_back` nhận cả câu tả tình
  trạng ("da mặt dễ ửng đỏ", "người hay có mùi mồ hôi"); (3) `ungrounded` bắt câu trả lời còn khung mẫu chưa điền ("[tên sản phẩm 1]",
  gặp ở F-012 trong lần kiểm lại đầu). Kiểm lại: F, K, L, Q, T, V 103/105 (V 44/45); F, K, L 41/42; bốn câu vừa sửa thêm 2 lần: 8/8.
  Test: 736 đạt. Bản đang triển khai là bản đã sửa.
- **Chưa sửa, ghi vào giới hạn**: lọc theo thành phần cần tránh ngoài hoạt chất chính ("không chứa cồn", V-030 trượt 3/3); tìm theo
  nghĩa trả nhầm ngành hàng với câu tả triệu chứng (V-001, V-003); model viết tắt tên sản phẩm / kèm sản phẩm khác loại (D-011, V-027).
- **KHÔNG chạy lại** kiểm toán 14 câu của Evaluator và giám khảo RAGAS / rubric trên bản chốt (dùng chung khoá miễn phí với bài đo;
  Evaluator đang bị quá tải bỏ qua ~17 % lượt). Số RAGAS / rubric trong tài liệu vẫn là của ngày 22/11.
- Ảnh màn hình mới cho báo cáo (`docs/images/bao-cao/`) chụp bằng KH0007; tên khách, địa chỉ cửa hàng và khuôn mặt đã làm mờ; thẻ đặt
  lịch bị từ chối; dữ liệu thử (3 hội thoại, 1 lần phân tích da, 1 ghi nhớ do lượt chat tạo) đã xoá, dữ liệu sẵn có giữ nguyên.
- **Rà soát lần cuối (advisor) và sửa tiếp**: (a) lời nhắc theo lượt cho câu hai ý của khách vãng lai KHÔNG đủ tin (5 lần: 1 lần xin
  ngày giờ, 1 lần bảo "chưa có thông tin về dịch vụ", bộ chấm vẫn cho đạt) -> `booking_login_guard` thành một middleware có cả
  `before_agent` (câu chỉ hỏi lịch: trả lời soạn sẵn) và `after_agent` (câu còn hỏi sản phẩm: mã nối câu mời đăng nhập vào cuối);
  kiểm: K, L, N 32/32, bốn câu vừa sửa × 3 = 12/12, V-023 luôn kết bằng hướng dẫn đăng nhập. (b) Phát lại ngoại tuyến hai điều kiện
  chặn mới trên 663 câu trả lời đã lưu: không bắt nhầm câu nào. (c) Nhóm V lần đầu chấm lại bằng bộ chấm hiện hành là 42/45 (lúc chạy
  41). (d) Các nhóm ngoài F, K, L, N, Q, T, V không chạy lại trên bản đã sửa — đã ghi rõ trong báo cáo. Test: 737 đạt.

