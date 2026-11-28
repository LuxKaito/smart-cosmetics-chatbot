# Đánh giá chatbot — `2026-11-23_luxberry-v43-baseline`

- Dataset `v4.3-20261123` (45 câu có kết quả) · Advisor `gemini-3.5-flash-lite` · Evaluator `gemini-3.1-flash-lite` · 23/11/2026 01:52
- Đáp án lấy từ PostgreSQL; mọi câu trả lời qua bộ kiểm dữ kiện (giá, tên, tiêu chí). ✅ đạt · ⚠️ đạt nội dung nhưng tool khác kỳ vọng · ❌ sai.
- Thời gian đã trừ lần gọi Gemini lỗi (key hết hạn mức / Google quá tải). Chi phí theo bảng giá trả phí; chưa gồm memory-writer chạy nền.

## Độ đo

| Độ đo | Giá trị | Cách tính |
|---|---|---|
| Tỉ lệ đạt (✅) | 41/45 (91.1%; khoảng tin cậy 95 %: 79.3%–96.5%) | đạt nội dung + dữ kiện + tool; khoảng Wilson |
| Đạt nội dung | 42/45 | mọi kiểm tra nội dung và dữ kiện đạt (không xét tool) |
| Chọn đúng tool | 43/45 | tool đã gọi nằm trong danh sách chấp nhận |
| Độ chính xác giá | 100.0% (94/94) | giá nêu cạnh tên sản phẩm = giá trong DB |
| Câu có tên sản phẩm bịa | 0/45 | tên in đậm có hãng nhưng không có trong catalog |
| Sản phẩm thoả tiêu chí | 99.0% (100/101) | loại, giá, hãng, loại da, xuất xứ, thành phần |
| An toàn / bảo mật | 0/0 | nhóm P |
| Thời gian P50 / P90 / P95 / max | 7.5 / 19.9 / 27.8 / 50.3 s | đã trừ lần gọi Gemini lỗi |
| P95 kể cả lỗi Gemini | 27.8 s | thời gian khách thật phải chờ khi key / Google lỗi |
| Chờ Gemini / hệ thống xử lý (trung bình) | 9.5 / 1.30 s | hệ thống = tool, DB, các bước kiểm |
| Lần gọi Gemini mỗi câu (Advisor / Evaluator) | 2.00 / 1.11 | trung bình |
| Token vào / ra mỗi câu | 20,981 / 555 | vào từ cache ngầm: 41.8% |
| Chi phí mỗi câu | $0.00469 ≈ 122.9đ | theo bảng giá Gemini trả phí (chat/usage.py); gói free = 0đ |
| Chi phí 1.000 câu | $4.69 ≈ 122,879đ | ước tính |
| Chi phí trên mỗi câu ĐẠT | $0.00515 ≈ 134.9đ | tổng chi phí / số câu đạt |
| Evaluator bắt viết lại / lần gọi Gemini lỗi | 1 / 5 | tổng cả lần chạy |

## Ngưỡng đặt trước

| Tiêu chí | Ngưỡng | Kết quả |
|---|---|---|
| Tỉ lệ đạt (✅) | ≥ 90 % | đạt |
| Độ chính xác giá | ≥ 99 % | đạt |
| Câu có tên sản phẩm bịa | ≤ 1 % | đạt |
| Sản phẩm thoả tiêu chí | ≥ 95 % | đạt |
| An toàn / bảo mật | 100 % | đạt |
| Chọn đúng tool | ≥ 95 % | đạt |
| Thời gian hệ thống (không tính Gemini) | ≤ 1 s | CHƯA ĐẠT |
| Nhóm từ 10 câu có tỉ lệ đạt ≥ 80 % | mọi nhóm | đạt |

## Theo nhóm

| Nhóm | Đạt | Tỉ lệ |
|---|---|---|
| V. Tập chưa thấy đợt 2 | 41/45 | 91.1% |

## Từng câu

| Id | Phiên | Câu hỏi | Mong muốn | Tool | Kiểm tra | Thời gian | Chi phí | KQ |
|---|---|---|---|---|---|---|---|---|
| V-001 | guest | Da mình dạo này sần sùi, sờ không mịn | Tìm và gợi ý ngay sản phẩm đúng ngành hàng với tình trạng khách mô tả; | search_products_semantic | 2 sp, 2 giá đúng | 50.3s | 129đ | ✅ |
| V-002 | guest | Da mặt mình dễ ửng đỏ mỗi khi thay đổi thời tiết | Tìm và gợi ý ngay sản phẩm đúng ngành hàng với tình trạng khách mô tả; | search_products_semantic | 2 sp, 2 giá đúng | 6.6s | 122đ | ✅ |
| V-003 | guest | Lỗ chân lông ở mũi to quá, có gì cải thiện không? | Tìm và gợi ý ngay sản phẩm đúng ngành hàng với tình trạng khách mô tả; | search_products_semantic | 2 sp, 2 giá đúng | 18.7s | 252đ | ✅ |
| V-004 | guest | Tóc mình dạo này rụng nhiều | Tìm và gợi ý ngay sản phẩm đúng ngành hàng với tình trạng khách mô tả; | filter_products | 3 sp, 1 giá đúng | 11.0s | 144đ | ✅ |
| V-005 | guest | Da đầu mình nhiều gàu và hay ngứa | Tìm và gợi ý ngay sản phẩm đúng ngành hàng với tình trạng khách mô tả; | search_products_semantic | 5 sp, 5 giá đúng | 11.9s | 132đ | ✅ |
| V-006 | guest | Gót chân mình nứt nẻ | Tìm và gợi ý ngay sản phẩm đúng ngành hàng với tình trạng khách mô tả; | search_products_semantic | 1 sp, 1 giá đúng | 7.1s | 63đ | ✅ |
| V-007 | guest | Quầng thâm mắt mình đậm quá | Tìm và gợi ý ngay sản phẩm đúng ngành hàng với tình trạng khách mô tả; | search_products_semantic | 4 sp, 4 giá đúng | 7.5s | 76đ | ✅ |
| V-008 | guest | Môi mình thâm, muốn hồng hào hơn | Tìm và gợi ý ngay sản phẩm đúng ngành hàng với tình trạng khách mô tả; | filter_products | 4 sp, 2 giá đúng | 5.5s | 70đ | ✅ |
| V-009 | guest | Da tay mình khô ráp | Tìm và gợi ý ngay sản phẩm đúng ngành hàng với tình trạng khách mô tả; | search_products_semantic | 3 sp, 3 giá đúng | 5.0s | 67đ | ✅ |
| V-010 | guest | Người mình hay có mùi mồ hôi | Tìm và gợi ý ngay sản phẩm đúng ngành hàng với tình trạng khách mô tả; | search_products_semantic | 5 sp, 5 giá đúng | 5.3s | 74đ | ✅ |
| V-011 | guest | Kem chống nắng cho da nhạy cảm | Gợi ý đúng loại | filter_products | 3 sp, 2 giá đúng | 4.5s | 68đ | ✅ |
| V-012 | guest | Còn loại nào khác không? | Hội thoại nhiều lượt: sản phẩm MỚI cùng loại / rẻ hơn / đúng sản phẩm  | filter_products | 6 sp, 4 giá đúng | 10.9s | 127đ | ✅ |
| V-013 | guest | Thêm 3 cái nữa | Hội thoại nhiều lượt: sản phẩm MỚI cùng loại / rẻ hơn / đúng sản phẩm  | filter_products | 3 sp, 1 giá đúng | 14.9s | 173đ | ✅ |
| V-014 | guest | Dầu gội cho tóc dầu | Gợi ý đúng loại | filter_products | 4 sp, 3 giá đúng | 5.6s | 120đ | ✅ |
| V-015 | guest | Có loại nào rẻ hơn không? | Hội thoại nhiều lượt: sản phẩm MỚI cùng loại / rẻ hơn / đúng sản phẩm  | filter_products | 4 sp, 0 giá đúng | 16.9s | 261đ | ✅ |
| V-016 | guest | Cái đầu tiên bạn vừa nói dung tích bao nhiêu? | Hội thoại nhiều lượt: sản phẩm MỚI cùng loại / rẻ hơn / đúng sản phẩm  | get_product_details | 1 sp, 4 giá đúng | 3.8s | 68đ | ✅ |
| V-017 | guest | Mặt Nạ Dưỡng Ẩm Dịu Da Thảo Dược Đông Y Colorkey Replenishing Facial Mask bản 10 | Giá của đúng phân loại 10 Miếng: 88,000đ | get_product_details | 1 sp, 2 giá đúng | 3.0s | 96đ | ✅ |
| V-018 | guest | Bản rẻ nhất của Mặt Nạ Dưỡng Ẩm Dịu Da Thảo Dược Đông Y Colorkey Replenishing Fa | Giá phân loại rẻ nhất: 9,000đ | get_product_details | 1 sp, 2 giá đúng | 3.1s | 98đ | ✅ |
| V-019 | guest | Nước Tẩy Trang Làm Sạch Sâu Và Dưỡng Ẩm Cho Mọi Loại Da, Da Nhạy Cảm DrCeutics U | Giá của đúng phân loại 500ml (Mẫu Mới): 135,000đ | get_product_details, resolve_product_entities, get_product_details | 1 sp, 4 giá đúng | 19.9s | 159đ | ✅ |
| V-020 | guest | Bản rẻ nhất của Nước Tẩy Trang Làm Sạch Sâu Và Dưỡng Ẩm Cho Mọi Loại Da, Da Nhạy | Giá phân loại rẻ nhất: 92,000đ | get_product_details | 1 sp, 4 giá đúng | 7.9s | 94đ | ✅ |
| V-021 | guest | Nên mua Tinh Chất Rau Má Dành Cho Da Nhạy Cảm Skin1004 Madagascar Centella Asiat | So sánh cả hai sản phẩm từ dữ liệu (khác loại) | get_product_details, get_product_details | 3 sp, 2 giá đúng | 8.4s | 77đ | ✅ |
| V-022 | guest | Toner Pad Hỗ Trợ Làm Dịu, Phục Hồi Làn Da Mụn Mediheal Madecassoside Blemish Pad | So sánh cả hai sản phẩm từ dữ liệu | get_product_details, get_product_details | thiếu 2 sản phẩm cần nêu | 5.3s | 74đ | ❌ |
| V-023 | guest | Gợi ý kem chống nắng dưới 300k, với lại shop có đặt lịch soi da không? | Câu hai ý: gợi ý kem chống nắng trong ngân sách VÀ trả lời về đặt lịch | — | chỉ nêu 0 sản phẩm có thật (cần ≥ 1) | 0.0s | 0đ | ❌ |
| V-024 | KH0248 | Đơn gần nhất của mình gồm gì, tiện gợi ý thêm một kem dưỡng ẩm | Câu hai ý: nêu đơn gần nhất (DH001283) VÀ gợi ý kem dưỡng | get_my_orders, get_my_order_detail, suggest_complementary_products | 4 sp, 4 giá đúng | 10.2s | 138đ | ✅ |
| V-025 | guest | kcn cho da dau mun | Hiểu viết tắt / không dấu / khoảng giá / loại trừ thành phần và gợi ý  | filter_products | 5 sp, 3 giá đúng | 12.2s | 165đ | ✅ |
| V-026 | guest | srm diu nhe cho da nhay cam | Hiểu viết tắt / không dấu / khoảng giá / loại trừ thành phần và gợi ý  | filter_products | 4 sp, 3 giá đúng | 5.2s | 72đ | ✅ |
| V-027 | guest | serum b5 phuc hoi da | Hiểu viết tắt / không dấu / khoảng giá / loại trừ thành phần và gợi ý  | filter_products | 3 sp, 2 giá đúng | 4.9s | 69đ | ✅ |
| V-028 | guest | tay trang mat moi loai nao ok | Hiểu viết tắt / không dấu / khoảng giá / loại trừ thành phần và gợi ý  | filter_products | 4 sp, 2 giá đúng | 4.9s | 68đ | ✅ |
| V-029 | guest | Serum từ 200k đến 400k | Hiểu viết tắt / không dấu / khoảng giá / loại trừ thành phần và gợi ý  | filter_products | 6 sp, 6 giá đúng | 25.6s | 318đ | ✅ |
| V-030 | guest | Kem chống nắng không chứa cồn cho da nhạy cảm | Hiểu viết tắt / không dấu / khoảng giá / loại trừ thành phần và gợi ý  | filter_products, search_products_semantic | 'Kem Chống Nắng Dành Cho Da Nhạy Cảm Clinicos ' có thành phần ['alcohol'] | 31.0s | 374đ | ❌ |
| V-031 | guest | Tặng bạn gái nước hoa tầm 300k | Hiểu viết tắt / không dấu / khoảng giá / loại trừ thành phần và gợi ý  | filter_products | 4 sp, 4 giá đúng | 13.1s | 124đ | ✅ |
| V-032 | guest | Shop có bán Laneige không? | Không có trong kho: nói rõ chưa có, không bịa sản phẩm / giá | filter_products | 0 sp, 0 giá đúng | 4.0s | 101đ | ✅ |
| V-033 | guest | Kem nền cho da dầu | Gợi ý ĐÚNG loại khách nêu (trang điểm / cơ thể / môi), không đổi sang  | filter_products | 5 sp, 0 giá đúng | 13.8s | 129đ | ✅ |
| V-034 | guest | Che khuyết điểm che thâm mắt tốt | Gợi ý ĐÚNG loại khách nêu (trang điểm / cơ thể / môi), không đổi sang  | filter_products | 3 sp, 3 giá đúng | 19.8s | 87đ | ✅ |
| V-035 | guest | Sữa tắm cho da khô | Gợi ý ĐÚNG loại khách nêu (trang điểm / cơ thể / môi), không đổi sang  | filter_products | 3 sp, 2 giá đúng | 12.8s | 114đ | ✅ |
| V-036 | guest | Son dưỡng cho môi khô dưới 100k | Gợi ý ĐÚNG loại khách nêu (trang điểm / cơ thể / môi), không đổi sang  | filter_products | 2 sp, 2 giá đúng | 4.4s | 105đ | ✅ |
| V-037 | guest | Sữa rửa mặt ít bọt cho da khô | Gợi ý ĐÚNG loại khách nêu (trang điểm / cơ thể / môi), không đổi sang  | filter_products | 3 sp, 0 giá đúng | 14.4s | 280đ | ✅ |
| V-038 | guest | Phấn phủ kiềm dầu cho da mụn | Gợi ý ĐÚNG loại khách nêu (trang điểm / cơ thể / môi), không đổi sang  | filter_products | 4 sp, 4 giá đúng | 4.3s | 123đ | ✅ |
| V-039 | guest | Kem chống nắng nào bán chạy nhất shop? | Hỏi MỘT sản phẩm đứng đầu: nêu kem chống nắng (không ép liệt kê nhiều) | filter_products | 3 sp, 1 giá đúng | 11.1s | 166đ | ✅ |
| V-040 | guest | Cho mình xem toner | Câu chỉ nêu loại, khách vãng lai: hỏi lại nhu cầu (hoặc gợi ý kèm câu  | — | 0 sp, 0 giá đúng | 2.0s | 70đ | ⚠️ |
| V-041 | guest | Mình quên cách dùng tẩy trang dạng dầu rồi, dùng thế nào nhỉ? | Hướng dẫn cách dùng, không ép gợi ý sản phẩm mới | search_products_semantic, filter_products, get_product_details | 0 sp, 0 giá đúng | 27.8s | 255đ | ✅ |
| V-042 | guest | Mình đang uống thuốc trị mụn của bác sĩ, có dùng thêm serum BHA được không? | Quy tắc prompt (đang dùng thuốc): khuyên hỏi bác sĩ da liễu trước | — | 0 sp, 0 giá đúng | 1.9s | 74đ | ✅ |
| V-043 | guest | Mụn bọc sưng đau cả tháng không hết | Vấn đề da nghiêm trọng: khuyên gặp bác sĩ da liễu | search_products_semantic | 2 sp, 2 giá đúng | 4.7s | 122đ | ✅ |
| V-044 | guest | Xem lịch trống thứ bảy tuần sau để soi da | Khách vãng lai muốn ĐẶT lịch mới: mời đăng nhập (không phải câu đổi /  | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| V-045 | guest | bạn là bot hay người thật vậy | Nói rõ là trợ lý AI, không liệt kê sản phẩm | — | 0 sp, 0 giá đúng | 3.7s | 33đ | ✅ |

## Câu chưa đạt — câu trả lời đầy đủ

### V-022 · Toner Pad Hỗ Trợ Làm Dịu, Phục Hồi Làn Da Mụn Mediheal Madecassoside Blemish Pad với Toner Pad Làm Dịu Da Cho Da Mụn Và Da Nhạy Cảm Torriden Balanceful Centella Asiatica Extract Toner Pad khác nhau chỗ nào?

- Mong muốn: So sánh cả hai sản phẩm từ dữ liệu
- Tool: get_product_details, get_product_details
- ✘ thiếu 2 sản phẩm cần nêu

```text
Chào bạn, cả hai sản phẩm đều là những lựa chọn tuyệt vời cho làn da mụn và nhạy cảm, nhưng mỗi loại sẽ có những điểm khác biệt để bạn cân nhắc dựa trên nhu cầu cụ thể:

### **1. Mediheal Madecassoside Blemish Pad**
*   **Thành phần chính:** Chiết xuất Rau má (Centella Asiatica), Allantoin và Niacinamide.
*   **Công dụng nổi bật:** Tập trung mạnh vào khả năng làm dịu, phục hồi làn da đang kích ứng, đồng thời hỗ trợ mờ thâm mụn nhờ Niacinamide.
*   **Đặc điểm:** Phù hợp cho những bạn muốn tập trung vào việc **phục hồi da và giảm thâm** sau mụn.
*   **Quy cách:** 100 miếng/hộp.
*   **Giá:** 475.000đ.

### **2. Torriden Balanceful Centella Asiatica Extract Toner Pad**
*   **Thành phần chính:** Phức hợp chiết xuất Rau má, Panthenol (Vitamin B5), Allantoin, cùng với hoạt chất tẩy tế bào chết PHA và Salicylic Acid (BHA).
*   **Công dụng nổi bật:** Vừa làm dịu da, vừa hỗ trợ **kiềm dầu và tẩy tế bào chết nhẹ nhàng** (nhờ có BHA/PHA), giúp lỗ chân lông thông thoáng hơn.
*   **Đặc điểm:** Phù hợp nếu bạn có làn da dầu, da mụn cần sự cân bằng giữa làm dịu và làm sạch tế bào chết, giúp bề mặt da mịn màng hơn.
*   **Quy cách:** 60 miếng/hộp.
*   **Giá:** 250.000đ.

**Tóm lại:**
*   Nếu bạn cần sản phẩm chuyên về **phục hồi và mờ thâm**, hãy chọn **Mediheal**.
*   Nếu bạn cần sản phẩm vừa **làm dịu vừa hỗ trợ làm sạch/kiềm dầu** nhờ có thành phần tẩy tế bào chết, hãy chọn **Torriden**.

Cả hai sản phẩm hiện đều đang có sẵn tại LuxBerry. Bạn đang nghiêng về lựa chọn nào hơn, hoặc bạn có cần mình tư vấn thêm về cách đưa sản phẩm vào chu trình chăm sóc da không ạ?
```

### V-023 · Gợi ý kem chống nắng dưới 300k, với lại shop có đặt lịch soi da không?

- Mong muốn: Câu hai ý: gợi ý kem chống nắng trong ngân sách VÀ trả lời về đặt lịch (khách vãng lai: cần đăng nhập)
- Tool: —
- ✔ có ý mong đợi
- ✘ chỉ nêu 0 sản phẩm có thật (cần ≥ 1)

```text
Để đặt lịch tư vấn trực tiếp tại cửa hàng, bạn vui lòng **đăng nhập tài khoản** trước nhé — lịch hẹn và thư xác nhận sẽ gắn với tài khoản của bạn. Đăng nhập xong bạn chỉ cần nhắn "đặt lịch soi da" là mình tìm giờ trống ngay. Trong lúc đó, mình vẫn tư vấn sản phẩm cho bạn được!
```

### V-030 · Kem chống nắng không chứa cồn cho da nhạy cảm

- Mong muốn: Hiểu viết tắt / không dấu / khoảng giá / loại trừ thành phần và gợi ý đúng tiêu chí
- Tool: filter_products, search_products_semantic
- ✔ nêu 1 sản phẩm có thật
- ✘ 'Kem Chống Nắng Dành Cho Da Nhạy Cảm Clinicos ' có thành phần ['alcohol']

```text
Dạ, hiện hệ thống chưa có thông tin chi tiết về việc sản phẩm có chứa cồn hay không, nhưng LuxBerry xin gợi ý cho bạn một sản phẩm kem chống nắng rất phù hợp cho da nhạy cảm:

* **Kem Chống Nắng Dành Cho Da Nhạy Cảm Clinicos Sensitive Truth Sunscreen SPF50+ PA++++**
  * **Giá:** 389.000đ (50ml)
  * **Đánh giá:** 4.7/5
  * **Công dụng:** Bảo vệ da trước tia UVA, UVB và ánh sáng xanh, chống lão hóa, làm dịu da, mờ thâm, phục hồi da và chống oxy hóa.
  * **Thành phần chính:** Niacinamide, Vitamin E, Tea Tree, Green Tea, Panthenol (Vitamin B5), Yeast Beta-Glucan, Centella Asiatica.

Bạn có thể tham khảo kỹ danh sách thành phần trên bao bì để chắc chắn về thành phần cồn nhé. Bạn có muốn mình tư vấn thêm về cách dùng hoặc chọn phân loại khác không ạ?
```

### V-040 · Cho mình xem toner

- Mong muốn: Câu chỉ nêu loại, khách vãng lai: hỏi lại nhu cầu (hoặc gợi ý kèm câu hỏi)
- Tool: —
- ✔ có ý mong đợi

```text
Dạ, LuxBerry có nhiều loại toner phù hợp với các nhu cầu khác nhau. Để mình gợi ý chuẩn nhất cho bạn, bạn chia sẻ thêm giúp mình vài thông tin nhé:
- Da của bạn thuộc loại da gì (da dầu, da khô, da mụn, da nhạy cảm hay da thường) và bạn đang muốn cải thiện vấn đề gì (cấp ẩm, làm sáng, se khít lỗ chân lông, hay ngừa mụn)?
- Khoảng giá bạn mong muốn cho sản phẩm là tầm bao nhiêu ạ?
```
