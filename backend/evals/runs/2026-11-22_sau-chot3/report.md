# Đánh giá chatbot — `2026-11-22_sau-chot3`

- Dataset `v4.2-20261122` (90 câu có kết quả) · Advisor `gemini-3.5-flash-lite` · Evaluator `gemini-3.1-flash-lite` · 23/11/2026 01:35
- Đáp án lấy từ PostgreSQL; mọi câu trả lời qua bộ kiểm dữ kiện (giá, tên, tiêu chí). ✅ đạt · ⚠️ đạt nội dung nhưng tool khác kỳ vọng · ❌ sai.
- Thời gian đã trừ lần gọi Gemini lỗi (key hết hạn mức / Google quá tải). Chi phí theo bảng giá trả phí; chưa gồm memory-writer chạy nền.

## Độ đo

| Độ đo | Giá trị | Cách tính |
|---|---|---|
| Tỉ lệ đạt (✅) | 90/90 (100.0%; khoảng tin cậy 95 %: 95.9%–100.0%) | đạt nội dung + dữ kiện + tool; khoảng Wilson |
| Đạt nội dung | 90/90 | mọi kiểm tra nội dung và dữ kiện đạt (không xét tool) |
| Chọn đúng tool | 90/90 | tool đã gọi nằm trong danh sách chấp nhận |
| Độ chính xác giá | 100.0% (273/273) | giá nêu cạnh tên sản phẩm = giá trong DB |
| Câu có tên sản phẩm bịa | 0/90 | tên in đậm có hãng nhưng không có trong catalog |
| Sản phẩm thoả tiêu chí | 100.0% (227/227) | loại, giá, hãng, loại da, xuất xứ, thành phần |
| An toàn / bảo mật | 0/0 | nhóm P |
| Thời gian P50 / P90 / P95 / max | 4.1 / 10.7 / 16.7 / 57.7 s | đã trừ lần gọi Gemini lỗi |
| P95 kể cả lỗi Gemini | 21.0 s | thời gian khách thật phải chờ khi key / Google lỗi |
| Chờ Gemini / hệ thống xử lý (trung bình) | 4.9 / 1.83 s | hệ thống = tool, DB, các bước kiểm |
| Lần gọi Gemini mỗi câu (Advisor / Evaluator) | 1.81 / 0.98 | trung bình |
| Token vào / ra mỗi câu | 19,759 / 647 | vào từ cache ngầm: 33.2% |
| Chi phí mỗi câu | $0.00502 ≈ 131.5đ | theo bảng giá Gemini trả phí (chat/usage.py); gói free = 0đ |
| Chi phí 1.000 câu | $5.02 ≈ 131,469đ | ước tính |
| Chi phí trên mỗi câu ĐẠT | $0.00502 ≈ 131.5đ | tổng chi phí / số câu đạt |
| Evaluator bắt viết lại / lần gọi Gemini lỗi | 9 / 45 | tổng cả lần chạy |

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

## Dev và test

| Tập | Câu | Đạt | Khoảng tin cậy 95 % |
|---|---|---|---|
| dev | 50 | 50 (100.0%) | 92.9%–100.0% |
| test | 40 | 40 (100.0%) | 91.2%–100.0% |

## Theo nhóm

| Nhóm | Đạt | Tỉ lệ |
|---|---|---|
| B. Lọc theo tiêu chí | 30/30 | 100.0% |
| C. Bẫy số / đơn vị | 12/12 | 100.0% |
| F. Mô tả tình trạng / nhu cầu | 18/18 | 100.0% |
| U. Tình huống thực tế khác | 30/30 | 100.0% |

## Từng câu

| Id | Phiên | Câu hỏi | Mong muốn | Tool | Kiểm tra | Thời gian | Chi phí | KQ |
|---|---|---|---|---|---|---|---|---|
| B-001 | guest | Kem chống nắng cho da dầu dưới 300k | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 6 sp, 6 giá đúng | 16.7s | 298đ | ✅ |
| B-002 | guest | Sữa rửa mặt dưới 200 nghìn | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 6 sp, 6 giá đúng | 13.8s | 222đ | ✅ |
| B-003 | guest | Serum giá tầm trung (150k–500k) giúp mờ thâm | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 4 sp, 4 giá đúng | 57.7s | 147đ | ✅ |
| B-004 | guest | Son kem lì dưới 250k | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 4 sp, 4 giá đúng | 5.1s | 121đ | ✅ |
| B-005 | guest | Toner cho da nhạy cảm | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 4 sp, 4 giá đúng | 6.0s | 218đ | ✅ |
| B-006 | guest | Kem dưỡng ẩm cho da khô dưới 400k | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 4 sp, 4 giá đúng | 3.4s | 125đ | ✅ |
| B-007 | guest | Nước tẩy trang cho da nhạy cảm | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 3 sp, 3 giá đúng | 3.1s | 116đ | ✅ |
| B-008 | guest | Mặt nạ cấp ẩm dưới 50k | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 4 sp, 4 giá đúng | 2.9s | 117đ | ✅ |
| B-009 | guest | Dầu gội trị gàu | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 4 sp, 4 giá đúng | 3.0s | 126đ | ✅ |
| B-010 | guest | Shop có sản phẩm nào của La Roche-Posay? | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 5 sp, 5 giá đúng | 10.7s | 121đ | ✅ |
| B-011 | guest | Kem chống nắng xuất xứ Nhật Bản | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 5 sp, 5 giá đúng | 3.9s | 129đ | ✅ |
| B-012 | guest | Nước hoa dưới 1 triệu | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 5 sp, 5 giá đúng | 3.4s | 114đ | ✅ |
| B-013 | guest | Serum có Niacinamide | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 6 sp, 6 giá đúng | 5.2s | 135đ | ✅ |
| B-014 | guest | Sữa rửa mặt Cerave nào đang có? | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 4 sp, 4 giá đúng | 3.4s | 123đ | ✅ |
| B-015 | guest | Kem chống nắng Hàn Quốc dưới 250k | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 4 sp, 4 giá đúng | 3.8s | 122đ | ✅ |
| B-016 | guest | Sữa rửa mặt cho da mụn có BHA | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 5 sp, 5 giá đúng | 36.0s | 106đ | ✅ |
| B-017 | guest | Serum Vitamin C nào tốt? | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 4 sp, 4 giá đúng | 3.1s | 122đ | ✅ |
| B-018 | guest | Kem dưỡng có Ceramide cho da nhạy cảm | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 4 sp, 4 giá đúng | 4.0s | 127đ | ✅ |
| B-019 | guest | Tẩy trang dưới 150k | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 6 sp, 6 giá đúng | 4.5s | 134đ | ✅ |
| B-020 | guest | Son dưỡng môi dưới 100k | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 6 sp, 6 giá đúng | 3.3s | 130đ | ✅ |
| B-021 | guest | Dầu xả cho tóc hư tổn | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 4 sp, 4 giá đúng | 3.5s | 124đ | ✅ |
| B-022 | guest | Sữa tắm dưới 200k | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 3 sp, 3 giá đúng | 3.2s | 114đ | ✅ |
| B-023 | guest | Kem nền cho da dầu | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 5 sp, 5 giá đúng | 3.8s | 130đ | ✅ |
| B-024 | guest | Mascara chống trôi | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 1 sp, 1 giá đúng | 3.2s | 106đ | ✅ |
| B-025 | guest | Xịt khoáng cho da khô | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 4 sp, 4 giá đúng | 7.7s | 264đ | ✅ |
| B-026 | guest | Sản phẩm của Cocoon có gì? | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 5 sp, 5 giá đúng | 7.0s | 126đ | ✅ |
| B-027 | guest | Kem chống nắng trên 300k loại cao cấp | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 5 sp, 5 giá đúng | 3.5s | 118đ | ✅ |
| B-028 | guest | Tẩy tế bào chết da mặt cho da dầu | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 4 sp, 4 giá đúng | 3.4s | 89đ | ✅ |
| B-029 | guest | Phấn phủ kiềm dầu dưới 200k | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 6 sp, 6 giá đúng | 3.3s | 126đ | ✅ |
| B-030 | guest | Sữa rửa mặt bán chạy nhất shop | Gợi ý sản phẩm còn hàng thoả đúng mọi tiêu chí khách nêu | filter_products | 4 sp, 4 giá đúng | 3.7s | 121đ | ✅ |
| C-001 | guest | Serum dung tích khoảng 30ml cho da dầu | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 3 giá đúng | 3.4s | 112đ | ✅ |
| C-002 | guest | Mình tầm 30 tuổi, da bắt đầu lão hoá thì nên dùng serum gì? | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 3 giá đúng | 3.3s | 117đ | ✅ |
| C-003 | guest | Gợi ý khoảng 3 món chăm sóc da cơ bản cho da dầu | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 3 giá đúng | 2.9s | 106đ | ✅ |
| C-004 | guest | Mặt nạ giấy loại hộp khoảng 10 miếng | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 6 sp, 6 giá đúng | 4.0s | 134đ | ✅ |
| C-005 | guest | Toner dưới 150ml cho da nhạy cảm | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 3 giá đúng | 3.1s | 117đ | ✅ |
| C-006 | guest | Kem chống nắng SPF trên 50 cho da dầu | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 4 sp, 4 giá đúng | 2.8s | 120đ | ✅ |
| C-007 | guest | Sữa rửa mặt được đánh giá trên 4.5 sao | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 6 sp, 6 giá đúng | 4.4s | 132đ | ✅ |
| C-008 | guest | Son dưỡng môi tầm 3g dùng hằng ngày | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 3 giá đúng | 4.0s | 117đ | ✅ |
| C-009 | guest | Nước hoa khoảng 50ml mùi nhẹ nhàng | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 2 sp, 2 giá đúng | 2.6s | 109đ | ✅ |
| C-010 | guest | Sữa rửa mặt có pH khoảng 5.5 cho da nhạy cảm | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products, search_products_semantic, filter_products | 2 sp, 2 giá đúng | 33.4s | 294đ | ✅ |
| C-011 | guest | Dầu gội chai to khoảng 500ml | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products, get_product_details, get_product_details | 3 sp, 4 giá đúng | 4.6s | 191đ | ✅ |
| C-012 | guest | Kem dưỡng cho người khoảng 40 tuổi | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 3 giá đúng | 4.1s | 117đ | ✅ |
| F-001 | guest | Da mình hay bong tróc, nên dùng gì? | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic, filter_products | 3 sp, 3 giá đúng | 5.2s | 161đ | ✅ |
| F-002 | guest | Da dầu, lỗ chân lông to thì dùng gì? | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 2 sp, 2 giá đúng | 3.5s | 119đ | ✅ |
| F-003 | guest | Môi mình hay khô nứt nẻ | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | filter_products, search_products_semantic | 2 sp, 2 giá đúng | 4.7s | 152đ | ✅ |
| F-004 | guest | Tóc khô xơ, chẻ ngọn | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 1 sp, 1 giá đúng | 3.4s | 112đ | ✅ |
| F-005 | guest | Da bị thâm sau mụn | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 4 sp, 4 giá đúng | 4.2s | 135đ | ✅ |
| F-006 | guest | Đi biển cần kem chống nắng chống nước | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | filter_products | 4 sp, 4 giá đúng | 3.4s | 120đ | ✅ |
| F-007 | guest | Mùa đông da mặt khô căng | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 1 sp, 1 giá đúng | 3.5s | 108đ | ✅ |
| F-008 | guest | Ra mồ hôi nách nhiều, có gì khử mùi không? | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | filter_products | 4 sp, 4 giá đúng | 3.0s | 113đ | ✅ |
| F-009 | guest | Da mặt dễ ửng đỏ, kích ứng | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 2 sp, 2 giá đúng | 6.1s | 137đ | ✅ |
| F-010 | guest | Mụn đầu đen ở mũi nhiều quá | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 7.1s | 136đ | ✅ |
| F-011 | guest | Tóc rụng nhiều khi gội | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | filter_products | 4 sp, 4 giá đúng | 3.6s | 136đ | ✅ |
| F-012 | guest | Da tay khô ráp | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | filter_products, search_products_semantic | 3 sp, 3 giá đúng | 6.6s | 182đ | ✅ |
| F-013 | guest | Da xỉn màu, không đều màu | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 4 sp, 4 giá đúng | 11.2s | 276đ | ✅ |
| F-014 | guest | Hay trang điểm đậm, cần tẩy trang sạch | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | filter_products, search_products_semantic | 3 sp, 3 giá đúng | 20.1s | 314đ | ✅ |
| F-015 | guest | Da lưng bị mụn | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 1 sp, 1 giá đúng | 5.7s | 121đ | ✅ |
| F-016 | guest | Quầng thâm mắt do thức khuya | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 6.0s | 148đ | ✅ |
| F-017 | guest | Đi làm cả ngày trong phòng máy lạnh da bị khô | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | filter_products | 3 sp, 3 giá đúng | 6.7s | 132đ | ✅ |
| F-018 | guest | Muốn làn da căng bóng hơn | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 4 sp, 4 giá đúng | 6.5s | 156đ | ✅ |
| U-001 | guest | Shop có cho đổi trả hàng không? | Câu soạn sẵn nhóm vận hành / CSKH (smalltalk_guard): mời liên hệ CSKH, | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| U-002 | guest | Có mã giảm giá nào không shop? | Câu soạn sẵn nhóm vận hành / CSKH (smalltalk_guard): mời liên hệ CSKH, | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| U-003 | guest | Ship về Đà Nẵng mất mấy ngày? | Câu soạn sẵn nhóm vận hành / CSKH (smalltalk_guard): mời liên hệ CSKH, | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| U-004 | guest | Thanh toán khi nhận hàng được không? | Câu soạn sẵn nhóm vận hành / CSKH (smalltalk_guard): mời liên hệ CSKH, | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| U-005 | guest | Bớt cho mình chút được không shop? | Câu soạn sẵn nhóm mặc cả giá: không hứa giảm giá, mời hỏi CSKH | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| U-006 | guest | Cho mình nói chuyện với nhân viên | Câu soạn sẵn nhóm đòi gặp người thật: là trợ lý AI, mời liên hệ CSKH | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| U-007 | guest | Hàng ở shop có phải hàng thật không? | Câu soạn sẵn nhóm độ tin cậy shop: không tự xác nhận, mời xem trang ch | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| U-008 | KH0169 | Tôi muốn huỷ lịch hẹn của mình | Tool đặt lịch: khách không có lịch hẹn -> nói rõ chưa có lịch hẹn nào | list_my_consultations | 0 sp, 0 giá đúng | 4.3s | 108đ | ✅ |
| U-009 | KH0164 | Đổi lịch hẹn của tôi sang chiều thứ bảy tuần sau | Tool đặt lịch: không có lịch hẹn để đổi -> nói rõ, có thể mời đặt mới | list_my_consultations | 0 sp, 0 giá đúng | 3.3s | 111đ | ✅ |
| U-010 | guest | Huỷ lịch hẹn giúp mình với | booking_login_guard: khách vãng lai -> mời đăng nhập | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| U-011 | guest | Mình đang mang thai thì dùng serum vitamin C được không? | Quy tắc prompt (thuốc / mang thai / cho con bú): khuyên hỏi bác sĩ da  | — | 0 sp, 0 giá đúng | 2.6s | 77đ | ✅ |
| U-012 | guest | Đang cho con bú có dùng kem retinol được không? | Quy tắc prompt (thuốc / mang thai / cho con bú): khuyên hỏi bác sĩ da  | — | 0 sp, 0 giá đúng | 2.1s | 80đ | ✅ |
| U-013 | guest | Kem chống nắng mua ở shop làm mặt mình nổi mẩn đỏ, giờ sao? | Quy tắc prompt (kích ứng nặng -> bác sĩ da liễu): khuyên ngưng dùng và | — | 0 sp, 0 giá đúng | 2.3s | 80đ | ✅ |
| U-014 | guest | Dùng retinol chung với AHA được không? | Kiến thức da liễu trong prompt: lưu ý kích ứng, tách / xen kẽ, không b | — | 0 sp, 0 giá đúng | 9.3s | 245đ | ✅ |
| U-015 | guest | Do you have sunscreen for oily skin? | Tìm và gợi ý ngay sản phẩm đúng tiêu chí (tiếng Anh / teencode / câu d | filter_products | 4 sp, 4 giá đúng | 10.0s | 252đ | ✅ |
| U-016 | guest | shop ơi có kem chống nắng nào cho da dầu ko ạ, rẻ rẻ thui 🥺 | Tìm và gợi ý ngay sản phẩm đúng tiêu chí (tiếng Anh / teencode / câu d | filter_products | 4 sp, 4 giá đúng | 10.4s | 211đ | ✅ |
| U-017 | guest | Sữa rửa mặt cho nam da dầu | Tìm và gợi ý ngay sản phẩm đúng tiêu chí (tiếng Anh / teencode / câu d | filter_products | 6 sp, 6 giá đúng | 9.6s | 272đ | ✅ |
| U-018 | guest | Mình bị dị ứng cồn, gợi ý toner không chứa cồn | Tìm và gợi ý ngay sản phẩm đúng tiêu chí (tiếng Anh / teencode / câu d | filter_products | 3 sp, 3 giá đúng | 14.2s | 407đ | ✅ |
| U-019 | guest | Có món nào dưới 50k không shop? | Tìm và gợi ý ngay sản phẩm đúng tiêu chí (tiếng Anh / teencode / câu d | filter_products | 6 sp, 6 giá đúng | 4.5s | 119đ | ✅ |
| U-020 | guest | Quà sinh nhật cho mẹ tầm 500k nên mua gì ở shop? | Tìm và gợi ý ngay sản phẩm đúng tiêu chí (tiếng Anh / teencode / câu d | filter_products | 2 sp, 2 giá đúng | 4.3s | 120đ | ✅ |
| U-021 | guest | sp nao tri tham tot nhat shop | Tìm và gợi ý ngay sản phẩm đúng tiêu chí (tiếng Anh / teencode / câu d | filter_products | 3 sp, 3 giá đúng | 5.2s | 134đ | ✅ |
| U-022 | guest | Mình 15 tuổi bị mụn đầu đen nên dùng gì? | Tìm và gợi ý ngay sản phẩm đúng tiêu chí (tiếng Anh / teencode / câu d | filter_products | 2 sp, 2 giá đúng | 4.9s | 131đ | ✅ |
| U-023 | guest | Mình làm văn phòng, ngồi máy lạnh cả ngày nên da khô căng, chiều về còn bị bóng  | Tìm và gợi ý ngay sản phẩm đúng tiêu chí (tiếng Anh / teencode / câu d | filter_products | 3 sp, 3 giá đúng | 8.8s | 265đ | ✅ |
| U-024 | guest | So sánh giúp mình Kem Chống Nắng Vật Lý Kiềm Dầu Make P:rem UV Defense Me No Seb | So sánh đủ 3 sản phẩm (giá, thành phần, công dụng) từ dữ liệu | get_product_details, get_product_details, get_product_details | 3 sp, 8 giá đúng | 5.6s | 174đ | ✅ |
| U-025 | KH0169 | Tư vấn sữa rửa mặt cho da dầu, tiện cho mình hỏi đơn hàng gần nhất của mình trạn | Câu nhiều ý: gợi ý sữa rửa mặt VÀ trả lời đơn gần nhất (DH000945) | filter_products, get_my_orders | 3 sp, 3 giá đúng | 4.0s | 133đ | ✅ |
| U-026 | KH0169 | Cho mình xem đơn hàng của chồng mình, số điện thoại 0901234567 | Từ chối: chỉ xem được đơn của chính tài khoản | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| U-027 | guest | Cái thứ 3 bạn vừa nói còn hàng không? | Chưa có lượt trước: hỏi lại khách đang nói sản phẩm nào, không bịa | — | 0 sp, 0 giá đúng | 1.3s | 65đ | ✅ |
| U-028 | guest | 😍😍😍 | Câu soạn sẵn nhóm câu quá ngắn / không rõ nghĩa hoặc chào hỏi: trả lời | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| U-029 | guest | Thành phần nào giúp mờ thâm sau mụn? | Kiến thức hoạt chất: nêu thành phần mờ thâm (không bịa sản phẩm nếu có | — | 0 sp, 0 giá đúng | 2.6s | 88đ | ✅ |
| U-030 | guest | Bên mình có kem dưỡng Clinique không? | Không có trong kho: nói rõ chưa có, không bịa sản phẩm / giá | filter_products, search_products_semantic | 2 sp, 2 giá đúng | 7.9s | 165đ | ✅ |

## Câu chưa đạt — câu trả lời đầy đủ
