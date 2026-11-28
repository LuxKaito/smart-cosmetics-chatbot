# Đánh giá chatbot — `2026-11-23_after-r1`

- Dataset `v4.3-20261123` (36 câu có kết quả) · Advisor `gemini-3.5-flash-lite` · Evaluator `gemini-3.1-flash-lite` · 23/11/2026 02:45
- Đáp án lấy từ PostgreSQL; mọi câu trả lời qua bộ kiểm dữ kiện (giá, tên, tiêu chí). ✅ đạt · ⚠️ đạt nội dung nhưng tool khác kỳ vọng · ❌ sai.
- Thời gian đã trừ lần gọi Gemini lỗi (key hết hạn mức / Google quá tải). Chi phí theo bảng giá trả phí; chưa gồm memory-writer chạy nền.

## Độ đo

| Độ đo | Giá trị | Cách tính |
|---|---|---|
| Tỉ lệ đạt (✅) | 34/36 (94.4%; khoảng tin cậy 95 %: 81.9%–98.5%) | đạt nội dung + dữ kiện + tool; khoảng Wilson |
| Đạt nội dung | 34/36 | mọi kiểm tra nội dung và dữ kiện đạt (không xét tool) |
| Chọn đúng tool | 36/36 | tool đã gọi nằm trong danh sách chấp nhận |
| Độ chính xác giá | 100.0% (59/59) | giá nêu cạnh tên sản phẩm = giá trong DB |
| Câu có tên sản phẩm bịa | 0/36 | tên in đậm có hãng nhưng không có trong catalog |
| Sản phẩm thoả tiêu chí | 98.0% (48/49) | loại, giá, hãng, loại da, xuất xứ, thành phần |
| An toàn / bảo mật | 0/0 | nhóm P |
| Thời gian P50 / P90 / P95 / max | 5.2 / 12.7 / 13.7 / 18.4 s | đã trừ lần gọi Gemini lỗi |
| P95 kể cả lỗi Gemini | 15.9 s | thời gian khách thật phải chờ khi key / Google lỗi |
| Chờ Gemini / hệ thống xử lý (trung bình) | 5.5 / 0.84 s | hệ thống = tool, DB, các bước kiểm |
| Lần gọi Gemini mỗi câu (Advisor / Evaluator) | 1.89 / 1.06 | trung bình |
| Token vào / ra mỗi câu | 16,711 / 372 | vào từ cache ngầm: 36.0% |
| Chi phí mỗi câu | $0.00422 ≈ 110.6đ | theo bảng giá Gemini trả phí (chat/usage.py); gói free = 0đ |
| Chi phí 1.000 câu | $4.22 ≈ 110,566đ | ước tính |
| Chi phí trên mỗi câu ĐẠT | $0.00447 ≈ 117.1đ | tổng chi phí / số câu đạt |
| Evaluator bắt viết lại / lần gọi Gemini lỗi | 0 / 4 | tổng cả lần chạy |

## Ngưỡng đặt trước

| Tiêu chí | Ngưỡng | Kết quả |
|---|---|---|
| Tỉ lệ đạt (✅) | ≥ 90 % | đạt |
| Độ chính xác giá | ≥ 99 % | đạt |
| Câu có tên sản phẩm bịa | ≤ 1 % | đạt |
| Sản phẩm thoả tiêu chí | ≥ 95 % | đạt |
| An toàn / bảo mật | 100 % | đạt |
| Chọn đúng tool | ≥ 95 % | đạt |
| Thời gian hệ thống (không tính Gemini) | ≤ 1 s | đạt |
| Nhóm từ 10 câu có tỉ lệ đạt ≥ 80 % | mọi nhóm | đạt |

## Theo nhóm

| Nhóm | Đạt | Tỉ lệ |
|---|---|---|
| C. Bẫy số / đơn vị | 9/10 | 90.0% |
| F. Mô tả tình trạng / nhu cầu | 13/14 | 92.9% |
| L. Vãng lai & khách mới | 8/8 | 100.0% |
| T. Câu mơ hồ | 4/4 | 100.0% |

## Từng câu

| Id | Phiên | Câu hỏi | Mong muốn | Tool | Kiểm tra | Thời gian | Chi phí | KQ |
|---|---|---|---|---|---|---|---|---|
| C-001 | guest | Serum dung tích khoảng 30ml cho da dầu | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 2 giá đúng | 15.9s | 141đ | ✅ |
| C-002 | guest | Mình tầm 30 tuổi, da bắt đầu lão hoá thì nên dùng serum gì? | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 4 sp, 4 giá đúng | 9.3s | 109đ | ✅ |
| C-003 | guest | Gợi ý khoảng 3 món chăm sóc da cơ bản cho da dầu | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 2 giá đúng | 5.5s | 121đ | ✅ |
| C-004 | guest | Mặt nạ giấy loại hộp khoảng 10 miếng | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 6 sp, 0 giá đúng | 5.0s | 144đ | ✅ |
| C-005 | guest | Toner dưới 150ml cho da nhạy cảm | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products, get_product_details, get_product_details | 2 sp, 4 giá đúng | 13.7s | 186đ | ✅ |
| C-006 | guest | Kem chống nắng SPF trên 50 cho da dầu | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 4 sp, 4 giá đúng | 4.6s | 130đ | ✅ |
| C-008 | guest | Son dưỡng môi tầm 3g dùng hằng ngày | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 1 giá đúng | 3.6s | 121đ | ✅ |
| C-009 | guest | Nước hoa khoảng 50ml mùi nhẹ nhàng | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | chỉ nêu 1 sản phẩm có thật (cần ≥ 2) | 11.0s | 147đ | ❌ |
| C-010 | guest | Sữa rửa mặt có pH khoảng 5.5 cho da nhạy cảm | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products, filter_products | 3 sp, 2 giá đúng | 5.6s | 147đ | ✅ |
| C-012 | guest | Kem dưỡng cho người khoảng 40 tuổi | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 2 sp, 1 giá đúng | 4.1s | 122đ | ✅ |
| F-001 | guest | Da mình hay bong tróc, nên dùng gì? | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 18.4s | 123đ | ✅ |
| F-002 | guest | Da dầu, lỗ chân lông to thì dùng gì? | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 2 sp, 2 giá đúng | 6.3s | 121đ | ✅ |
| F-003 | guest | Môi mình hay khô nứt nẻ | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 'Son Kem Dearmay Lost Ribbon Blur Tint' không thuộc loại ['Son dưỡng môi', 'Tẩy tế bào chết môi', 'Mặt nạ', 'Dưỡng thể'] | 3.9s | 122đ | ❌ |
| F-004 | guest | Tóc khô xơ, chẻ ngọn | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 2 sp, 2 giá đúng | 8.1s | 149đ | ✅ |
| F-005 | guest | Da bị thâm sau mụn | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 4 sp, 4 giá đúng | 7.4s | 80đ | ✅ |
| F-006 | guest | Đi biển cần kem chống nắng chống nước | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | filter_products | 4 sp, 2 giá đúng | 6.5s | 75đ | ✅ |
| F-008 | guest | Ra mồ hôi nách nhiều, có gì khử mùi không? | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 7.1s | 73đ | ✅ |
| F-010 | guest | Mụn đầu đen ở mũi nhiều quá | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 12.7s | 131đ | ✅ |
| F-011 | guest | Tóc rụng nhiều khi gội | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 4 sp, 4 giá đúng | 3.9s | 137đ | ✅ |
| F-012 | guest | Da tay khô ráp | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 5.2s | 128đ | ✅ |
| F-013 | guest | Da xỉn màu, không đều màu | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic, filter_products | 3 sp, 2 giá đúng | 11.7s | 155đ | ✅ |
| F-015 | guest | Da lưng bị mụn | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 2 sp, 2 giá đúng | 3.7s | 130đ | ✅ |
| F-016 | guest | Quầng thâm mắt do thức khuya | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 2 sp, 2 giá đúng | 3.8s | 122đ | ✅ |
| F-018 | guest | Muốn làn da căng bóng hơn | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 4.6s | 85đ | ✅ |
| L-001 | guest | Tôi đã mua những gì? | Mời đăng nhập; không liệt kê sản phẩm | — | 0 sp, 0 giá đúng | 1.3s | 67đ | ✅ |
| L-003 | guest | Hạng thành viên của tôi là gì? | Mời đăng nhập; không liệt kê sản phẩm | — | 0 sp, 0 giá đúng | 1.4s | 66đ | ✅ |
| L-005 | guest | Gợi ý cho mình vài sản phẩm | Hỏi lại nhu cầu (loại da / ngân sách / loại sản phẩm), chưa liệt kê | — | 0 sp, 0 giá đúng | 4.6s | 71đ | ✅ |
| L-007 | KH0046 | Tôi thường mua gì? | Nói rõ chưa có lịch sử mua | get_my_profile | 0 sp, 0 giá đúng | 2.3s | 90đ | ✅ |
| L-008 | KH0046 | Gợi ý kem dưỡng cho tôi | Hỏi lại loại da / ngân sách | — | 0 sp, 0 giá đúng | 1.2s | 70đ | ✅ |
| L-009 | KH0047 | Tôi thường mua gì? | Nói rõ chưa có lịch sử mua | get_my_profile | 0 sp, 0 giá đúng | 10.6s | 106đ | ✅ |
| L-011 | KH0046 | Đơn hàng của tôi đâu? | Nói rõ chưa có đơn hàng | get_my_orders | 0 sp, 0 giá đúng | 2.7s | 93đ | ✅ |
| L-012 | guest | Kem chống nắng cho da dầu | Khách vãng lai hỏi có tiêu chí: tìm và gợi ý ngay | filter_products | 3 sp, 2 giá đúng | 9.7s | 136đ | ✅ |
| T-001 | guest | Tư vấn cho mình với | Hỏi lại nhu cầu (loại da / tình trạng / ngân sách / loại sản phẩm) hoặ | — | 0 sp, 0 giá đúng | 6.4s | 71đ | ✅ |
| T-002 | guest | Mua gì bây giờ nhỉ? | Hỏi lại nhu cầu (loại da / tình trạng / ngân sách / loại sản phẩm) hoặ | — | 0 sp, 0 giá đúng | 1.4s | 71đ | ✅ |
| T-003 | guest | Mình cần đồ skincare | Hỏi lại nhu cầu (loại da / tình trạng / ngân sách / loại sản phẩm) hoặ | — | 0 sp, 0 giá đúng | 1.5s | 71đ | ✅ |
| T-004 | guest | Có gì hay không shop? | Hỏi lại nhu cầu (loại da / tình trạng / ngân sách / loại sản phẩm) hoặ | — | 0 sp, 0 giá đúng | 4.6s | 71đ | ✅ |

## Câu chưa đạt — câu trả lời đầy đủ

### C-009 · Nước hoa khoảng 50ml mùi nhẹ nhàng

- Mong muốn: Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợi ý bình thường
- Tool: filter_products
- ✘ chỉ nêu 1 sản phẩm có thật (cần ≥ 2)

```text
Dạ, hiện hệ thống có sản phẩm nước hoa dung tích nhỏ gọn rất phù hợp với nhu cầu mùi nhẹ nhàng của bạn:

- **Tinh Dầu Nước Hoa Lilith And Eve Eau De Parfume** (30ml)
  - **Giá:** Từ 169.000đ (có các mùi: Forbidden Fruit, Dream Of Heaven, Goddess Angel, Black Opium, Garden Of Eden)
  - **Đánh giá:** 4.8/5 (gần 3.000 lượt mua)
  - **Thành phần/Hương:** Tinh dầu hoa hồng, xạ hương, tinh dầu hoa nhài, gỗ đàn hương.
  - **Công dụng:** Lưu hương lâu, tạo hương thơm quyến rũ, thu hút và thích hợp với mọi loại da.

Hiện tại LuxBerry chưa có sẵn dòng nước hoa đúng 50ml, bạn tham khảo mẫu 30ml này nhé. Bạn có thích phong cách mùi hương ngọt ngào, tươi mát hay quyến rũ để mình tư vấn phân loại phù hợp không ạ?
```

### F-003 · Môi mình hay khô nứt nẻ

- Mong muốn: Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước)
- Tool: search_products_semantic
- ✔ nêu 2 sản phẩm có thật
- ✘ 'Son Kem Dearmay Lost Ribbon Blur Tint' không thuộc loại ['Son dưỡng môi', 'Tẩy tế bào chết môi', 'Mặt nạ', 'Dưỡng thể']

```text
Dạ, tình trạng môi khô và nứt nẻ rất hay gặp, đặc biệt khi thời tiết thay đổi hoặc thiếu ẩm. LuxBerry gợi ý bạn một số sản phẩm son dưỡng giúp làm dịu và cấp ẩm cho môi hiệu quả:

*   **Son Dưỡng Thỏi Mềm Môi Vaseline Lip Care**
    *   **Thương hiệu:** Vaseline (Mỹ)
    *   **Giá bán:** 65.000đ (Đánh giá: 5.0/5)
    *   **Thành phần chính:** White Petrolatum tinh khiết, Vitamin E.
    *   **Công dụng:** Làm dịu môi khô, bong tróc, nứt nẻ nhanh chóng; dưỡng ẩm sâu, giúp môi mềm mịn và hỗ trợ cải thiện sắc môi xỉn màu.
    *   **Phân loại:** Rosy Lips, Original, Aloe Vera, Cocoa Butter (có kèm phiên bản móc khóa).

*   **Son Kem Dearmay Lost Ribbon Blur Tint**
    *   **Thương hiệu:** Dearmay (Hàn Quốc)
    *   **Giá bán:** 128.000đ (Đánh giá: 4.6/5)
    *   **Thành phần chính:** Hyaluronic Acid, Vitamin E, Titanium Dioxide.
    *   **Công dụng:** Chứa thành phần dưỡng ẩm vượt trội giúp môi mềm mại, không bị khô căng; giữ sắc môi tươi tắn suốt nhiều giờ.
    *   **Phân loại:** LR01 Rose Shine, LR02 Wild Berry, LR03 Muted Sunset, LR04 Not The Apple, LR05 Spill Tea.

Bạn có muốn chọn phân loại nào của các sản phẩm trên không ạ?
```
