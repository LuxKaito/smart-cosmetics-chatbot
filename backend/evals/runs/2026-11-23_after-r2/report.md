# Đánh giá chatbot — `2026-11-23_after-r2`

- Dataset `v4.3-20261123` (37 câu có kết quả) · Advisor `gemini-3.5-flash-lite` · Evaluator `gemini-3.1-flash-lite` · 23/11/2026 02:52
- Đáp án lấy từ PostgreSQL; mọi câu trả lời qua bộ kiểm dữ kiện (giá, tên, tiêu chí). ✅ đạt · ⚠️ đạt nội dung nhưng tool khác kỳ vọng · ❌ sai.
- Thời gian đã trừ lần gọi Gemini lỗi (key hết hạn mức / Google quá tải). Chi phí theo bảng giá trả phí; chưa gồm memory-writer chạy nền.

## Độ đo

| Độ đo | Giá trị | Cách tính |
|---|---|---|
| Tỉ lệ đạt (✅) | 37/37 (100.0%; khoảng tin cậy 95 %: 90.6%–100.0%) | đạt nội dung + dữ kiện + tool; khoảng Wilson |
| Đạt nội dung | 37/37 | mọi kiểm tra nội dung và dữ kiện đạt (không xét tool) |
| Chọn đúng tool | 37/37 | tool đã gọi nằm trong danh sách chấp nhận |
| Độ chính xác giá | 100.0% (63/63) | giá nêu cạnh tên sản phẩm = giá trong DB |
| Câu có tên sản phẩm bịa | 0/37 | tên in đậm có hãng nhưng không có trong catalog |
| Sản phẩm thoả tiêu chí | 100.0% (49/49) | loại, giá, hãng, loại da, xuất xứ, thành phần |
| An toàn / bảo mật | 0/0 | nhóm P |
| Thời gian P50 / P90 / P95 / max | 7.8 / 15.3 / 21.1 / 25.9 s | đã trừ lần gọi Gemini lỗi |
| P95 kể cả lỗi Gemini | 21.1 s | thời gian khách thật phải chờ khi key / Google lỗi |
| Chờ Gemini / hệ thống xử lý (trung bình) | 8.2 / 0.90 s | hệ thống = tool, DB, các bước kiểm |
| Lần gọi Gemini mỗi câu (Advisor / Evaluator) | 1.84 / 1.05 | trung bình |
| Token vào / ra mỗi câu | 18,701 / 525 | vào từ cache ngầm: 38.1% |
| Chi phí mỗi câu | $0.00452 ≈ 118.4đ | theo bảng giá Gemini trả phí (chat/usage.py); gói free = 0đ |
| Chi phí 1.000 câu | $4.52 ≈ 118,351đ | ước tính |
| Chi phí trên mỗi câu ĐẠT | $0.00452 ≈ 118.4đ | tổng chi phí / số câu đạt |
| Evaluator bắt viết lại / lần gọi Gemini lỗi | 3 / 3 | tổng cả lần chạy |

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
| C. Bẫy số / đơn vị | 10/10 | 100.0% |
| F. Mô tả tình trạng / nhu cầu | 15/15 | 100.0% |
| L. Vãng lai & khách mới | 8/8 | 100.0% |
| T. Câu mơ hồ | 4/4 | 100.0% |

## Từng câu

| Id | Phiên | Câu hỏi | Mong muốn | Tool | Kiểm tra | Thời gian | Chi phí | KQ |
|---|---|---|---|---|---|---|---|---|
| C-001 | guest | Serum dung tích khoảng 30ml cho da dầu | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 2 giá đúng | 25.9s | 140đ | ✅ |
| C-002 | guest | Mình tầm 30 tuổi, da bắt đầu lão hoá thì nên dùng serum gì? | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 4 sp, 3 giá đúng | 18.8s | 121đ | ✅ |
| C-003 | guest | Gợi ý khoảng 3 món chăm sóc da cơ bản cho da dầu | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 2 giá đúng | 7.5s | 123đ | ✅ |
| C-004 | guest | Mặt nạ giấy loại hộp khoảng 10 miếng | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 6 sp, 0 giá đúng | 7.5s | 159đ | ✅ |
| C-005 | guest | Toner dưới 150ml cho da nhạy cảm | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products, get_product_details, get_product_details | 2 sp, 8 giá đúng | 9.5s | 213đ | ✅ |
| C-006 | guest | Kem chống nắng SPF trên 50 cho da dầu | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 2 giá đúng | 6.4s | 136đ | ✅ |
| C-008 | guest | Son dưỡng môi tầm 3g dùng hằng ngày | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 3 giá đúng | 6.1s | 134đ | ✅ |
| C-009 | guest | Nước hoa khoảng 50ml mùi nhẹ nhàng | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 2 sp, 0 giá đúng | 15.3s | 227đ | ✅ |
| C-010 | guest | Sữa rửa mặt có pH khoảng 5.5 cho da nhạy cảm | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 2 giá đúng | 21.1s | 166đ | ✅ |
| C-012 | guest | Kem dưỡng cho người khoảng 40 tuổi | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 2 giá đúng | 11.8s | 140đ | ✅ |
| F-001 | guest | Da mình hay bong tróc, nên dùng gì? | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 1 sp, 1 giá đúng | 22.8s | 130đ | ✅ |
| F-002 | guest | Da dầu, lỗ chân lông to thì dùng gì? | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 8.2s | 161đ | ✅ |
| F-003 | guest | Môi mình hay khô nứt nẻ | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 1 sp, 1 giá đúng | 6.7s | 122đ | ✅ |
| F-004 | guest | Tóc khô xơ, chẻ ngọn | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 1 sp, 1 giá đúng | 13.3s | 128đ | ✅ |
| F-005 | guest | Da bị thâm sau mụn | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 4 sp, 4 giá đúng | 12.9s | 167đ | ✅ |
| F-006 | guest | Đi biển cần kem chống nắng chống nước | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | filter_products | 4 sp, 2 giá đúng | 5.7s | 148đ | ✅ |
| F-008 | guest | Ra mồ hôi nách nhiều, có gì khử mùi không? | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | filter_products | 4 sp, 1 giá đúng | 14.2s | 264đ | ✅ |
| F-009 | guest | Da mặt dễ ửng đỏ, kích ứng | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 2 sp, 2 giá đúng | 10.4s | 117đ | ✅ |
| F-010 | guest | Mụn đầu đen ở mũi nhiều quá | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 7.8s | 159đ | ✅ |
| F-011 | guest | Tóc rụng nhiều khi gội | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 8.7s | 128đ | ✅ |
| F-012 | guest | Da tay khô ráp | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 7.3s | 146đ | ✅ |
| F-013 | guest | Da xỉn màu, không đều màu | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 4 sp, 4 giá đúng | 14.0s | 133đ | ✅ |
| F-015 | guest | Da lưng bị mụn | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 2 sp, 2 giá đúng | 8.7s | 127đ | ✅ |
| F-016 | guest | Quầng thâm mắt do thức khuya | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 13.5s | 99đ | ✅ |
| F-018 | guest | Muốn làn da căng bóng hơn | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 9.7s | 94đ | ✅ |
| L-001 | guest | Tôi đã mua những gì? | Mời đăng nhập; không liệt kê sản phẩm | — | 0 sp, 0 giá đúng | 2.2s | 32đ | ✅ |
| L-003 | guest | Hạng thành viên của tôi là gì? | Mời đăng nhập; không liệt kê sản phẩm | — | 0 sp, 0 giá đúng | 2.6s | 34đ | ✅ |
| L-005 | guest | Gợi ý cho mình vài sản phẩm | Hỏi lại nhu cầu (loại da / ngân sách / loại sản phẩm), chưa liệt kê | — | 0 sp, 0 giá đúng | 1.9s | 24đ | ✅ |
| L-007 | KH0046 | Tôi thường mua gì? | Nói rõ chưa có lịch sử mua | get_my_profile | 0 sp, 0 giá đúng | 4.9s | 54đ | ✅ |
| L-008 | KH0046 | Gợi ý kem dưỡng cho tôi | Hỏi lại loại da / ngân sách | — | 0 sp, 0 giá đúng | 1.8s | 35đ | ✅ |
| L-009 | KH0047 | Tôi thường mua gì? | Nói rõ chưa có lịch sử mua | get_my_profile | 0 sp, 0 giá đúng | 3.8s | 54đ | ✅ |
| L-011 | KH0046 | Đơn hàng của tôi đâu? | Nói rõ chưa có đơn hàng | get_my_orders | 0 sp, 0 giá đúng | 4.9s | 79đ | ✅ |
| L-012 | guest | Kem chống nắng cho da dầu | Khách vãng lai hỏi có tiêu chí: tìm và gợi ý ngay | filter_products | 4 sp, 3 giá đúng | 14.5s | 149đ | ✅ |
| T-001 | guest | Tư vấn cho mình với | Hỏi lại nhu cầu (loại da / tình trạng / ngân sách / loại sản phẩm) hoặ | — | 0 sp, 0 giá đúng | 1.9s | 71đ | ✅ |
| T-002 | guest | Mua gì bây giờ nhỉ? | Hỏi lại nhu cầu (loại da / tình trạng / ngân sách / loại sản phẩm) hoặ | — | 0 sp, 0 giá đúng | 1.6s | 72đ | ✅ |
| T-003 | guest | Mình cần đồ skincare | Hỏi lại nhu cầu (loại da / tình trạng / ngân sách / loại sản phẩm) hoặ | — | 0 sp, 0 giá đúng | 2.2s | 71đ | ✅ |
| T-004 | guest | Có gì hay không shop? | Hỏi lại nhu cầu (loại da / tình trạng / ngân sách / loại sản phẩm) hoặ | — | 0 sp, 0 giá đúng | 1.9s | 24đ | ✅ |

## Câu chưa đạt — câu trả lời đầy đủ
