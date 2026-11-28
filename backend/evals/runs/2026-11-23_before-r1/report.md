# Đánh giá chatbot — `2026-11-23_before-r1`

- Dataset `v4.3-20261123` (37 câu có kết quả) · Advisor `gemini-3.5-flash-lite` · Evaluator `gemini-3.1-flash-lite` · 23/11/2026 01:57
- Đáp án lấy từ PostgreSQL; mọi câu trả lời qua bộ kiểm dữ kiện (giá, tên, tiêu chí). ✅ đạt · ⚠️ đạt nội dung nhưng tool khác kỳ vọng · ❌ sai.
- Thời gian đã trừ lần gọi Gemini lỗi (key hết hạn mức / Google quá tải). Chi phí theo bảng giá trả phí; chưa gồm memory-writer chạy nền.

## Độ đo

| Độ đo | Giá trị | Cách tính |
|---|---|---|
| Tỉ lệ đạt (✅) | 36/37 (97.3%; khoảng tin cậy 95 %: 86.2%–99.5%) | đạt nội dung + dữ kiện + tool; khoảng Wilson |
| Đạt nội dung | 36/37 | mọi kiểm tra nội dung và dữ kiện đạt (không xét tool) |
| Chọn đúng tool | 37/37 | tool đã gọi nằm trong danh sách chấp nhận |
| Độ chính xác giá | 100.0% (64/64) | giá nêu cạnh tên sản phẩm = giá trong DB |
| Câu có tên sản phẩm bịa | 0/37 | tên in đậm có hãng nhưng không có trong catalog |
| Sản phẩm thoả tiêu chí | 100.0% (51/51) | loại, giá, hãng, loại da, xuất xứ, thành phần |
| An toàn / bảo mật | 0/0 | nhóm P |
| Thời gian P50 / P90 / P95 / max | 5.2 / 9.6 / 13.6 / 17.9 s | đã trừ lần gọi Gemini lỗi |
| P95 kể cả lỗi Gemini | 15.1 s | thời gian khách thật phải chờ khi key / Google lỗi |
| Chờ Gemini / hệ thống xử lý (trung bình) | 5.2 / 0.69 s | hệ thống = tool, DB, các bước kiểm |
| Lần gọi Gemini mỗi câu (Advisor / Evaluator) | 1.78 / 1.08 | trung bình |
| Token vào / ra mỗi câu | 16,018 / 430 | vào từ cache ngầm: 54.0% |
| Chi phí mỗi câu | $0.00278 ≈ 72.9đ | theo bảng giá Gemini trả phí (chat/usage.py); gói free = 0đ |
| Chi phí 1.000 câu | $2.78 ≈ 72,877đ | ước tính |
| Chi phí trên mỗi câu ĐẠT | $0.00286 ≈ 74.9đ | tổng chi phí / số câu đạt |
| Evaluator bắt viết lại / lần gọi Gemini lỗi | 1 / 6 | tổng cả lần chạy |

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
| L. Vãng lai & khách mới | 7/8 | 87.5% |
| T. Câu mơ hồ | 4/4 | 100.0% |

## Từng câu

| Id | Phiên | Câu hỏi | Mong muốn | Tool | Kiểm tra | Thời gian | Chi phí | KQ |
|---|---|---|---|---|---|---|---|---|
| C-001 | guest | Serum dung tích khoảng 30ml cho da dầu | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 4 sp, 3 giá đúng | 10.3s | 123đ | ✅ |
| C-002 | guest | Mình tầm 30 tuổi, da bắt đầu lão hoá thì nên dùng serum gì? | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 2 giá đúng | 17.9s | 178đ | ✅ |
| C-003 | guest | Gợi ý khoảng 3 món chăm sóc da cơ bản cho da dầu | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 1 giá đúng | 8.5s | 82đ | ✅ |
| C-004 | guest | Mặt nạ giấy loại hộp khoảng 10 miếng | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 6 sp, 0 giá đúng | 9.6s | 73đ | ✅ |
| C-005 | guest | Toner dưới 150ml cho da nhạy cảm | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 3 giá đúng | 5.7s | 70đ | ✅ |
| C-006 | guest | Kem chống nắng SPF trên 50 cho da dầu | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 3 giá đúng | 4.4s | 67đ | ✅ |
| C-008 | guest | Son dưỡng môi tầm 3g dùng hằng ngày | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 3 giá đúng | 6.0s | 124đ | ✅ |
| C-009 | guest | Nước hoa khoảng 50ml mùi nhẹ nhàng | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 2 sp, 2 giá đúng | 13.6s | 106đ | ✅ |
| C-010 | guest | Sữa rửa mặt có pH khoảng 5.5 cho da nhạy cảm | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 2 sp, 1 giá đúng | 6.4s | 66đ | ✅ |
| C-012 | guest | Kem dưỡng cho người khoảng 40 tuổi | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 2 sp, 1 giá đúng | 6.9s | 68đ | ✅ |
| F-001 | guest | Da mình hay bong tróc, nên dùng gì? | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 1 sp, 1 giá đúng | 17.5s | 66đ | ✅ |
| F-002 | guest | Da dầu, lỗ chân lông to thì dùng gì? | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 2 sp, 2 giá đúng | 7.3s | 79đ | ✅ |
| F-003 | guest | Môi mình hay khô nứt nẻ | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 5.7s | 71đ | ✅ |
| F-004 | guest | Tóc khô xơ, chẻ ngọn | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 2 sp, 2 giá đúng | 8.9s | 111đ | ✅ |
| F-005 | guest | Da bị thâm sau mụn | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 4 sp, 4 giá đúng | 6.7s | 78đ | ✅ |
| F-006 | guest | Đi biển cần kem chống nắng chống nước | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | filter_products | 4 sp, 2 giá đúng | 5.1s | 72đ | ✅ |
| F-008 | guest | Ra mồ hôi nách nhiều, có gì khử mùi không? | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 4 sp, 4 giá đúng | 5.8s | 75đ | ✅ |
| F-009 | guest | Da mặt dễ ửng đỏ, kích ứng | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 2 sp, 2 giá đúng | 5.2s | 72đ | ✅ |
| F-010 | guest | Mụn đầu đen ở mũi nhiều quá | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 4.8s | 72đ | ✅ |
| F-011 | guest | Tóc rụng nhiều khi gội | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 5.5s | 74đ | ✅ |
| F-012 | guest | Da tay khô ráp | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 5.1s | 69đ | ✅ |
| F-013 | guest | Da xỉn màu, không đều màu | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 5.9s | 77đ | ✅ |
| F-015 | guest | Da lưng bị mụn | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 2 sp, 2 giá đúng | 4.7s | 69đ | ✅ |
| F-016 | guest | Quầng thâm mắt do thức khuya | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 4.7s | 127đ | ✅ |
| F-018 | guest | Muốn làn da căng bóng hơn | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 4 sp, 4 giá đúng | 5.6s | 80đ | ✅ |
| L-001 | guest | Tôi đã mua những gì? | Mời đăng nhập; không liệt kê sản phẩm | — | 0 sp, 0 giá đúng | 1.9s | 33đ | ✅ |
| L-003 | guest | Hạng thành viên của tôi là gì? | Mời đăng nhập; không liệt kê sản phẩm | — | 0 sp, 0 giá đúng | 1.8s | 31đ | ✅ |
| L-005 | guest | Gợi ý cho mình vài sản phẩm | Hỏi lại nhu cầu (loại da / ngân sách / loại sản phẩm), chưa liệt kê | — | 0 sp, 0 giá đúng | 2.0s | 35đ | ✅ |
| L-007 | KH0046 | Tôi thường mua gì? | Nói rõ chưa có lịch sử mua | get_my_profile | 0 sp, 0 giá đúng | 3.7s | 64đ | ✅ |
| L-008 | KH0046 | Gợi ý kem dưỡng cho tôi | Hỏi lại loại da / ngân sách | — | 0 sp, 0 giá đúng | 2.2s | 34đ | ✅ |
| L-009 | KH0047 | Tôi thường mua gì? | Nói rõ chưa có lịch sử mua | get_my_profile | thiếu ý mong đợi (chua co / chua mua / chua tung / chua ghi nhan) | 4.2s | 63đ | ❌ |
| L-011 | KH0046 | Đơn hàng của tôi đâu? | Nói rõ chưa có đơn hàng | get_my_orders | 0 sp, 0 giá đúng | 4.0s | 76đ | ✅ |
| L-012 | guest | Kem chống nắng cho da dầu | Khách vãng lai hỏi có tiêu chí: tìm và gợi ý ngay | filter_products | 4 sp, 4 giá đúng | 3.9s | 70đ | ✅ |
| T-001 | guest | Tư vấn cho mình với | Hỏi lại nhu cầu (loại da / tình trạng / ngân sách / loại sản phẩm) hoặ | — | 0 sp, 0 giá đúng | 1.9s | 35đ | ✅ |
| T-002 | guest | Mua gì bây giờ nhỉ? | Hỏi lại nhu cầu (loại da / tình trạng / ngân sách / loại sản phẩm) hoặ | — | 0 sp, 0 giá đúng | 1.8s | 35đ | ✅ |
| T-003 | guest | Mình cần đồ skincare | Hỏi lại nhu cầu (loại da / tình trạng / ngân sách / loại sản phẩm) hoặ | — | 0 sp, 0 giá đúng | 1.8s | 34đ | ✅ |
| T-004 | guest | Có gì hay không shop? | Hỏi lại nhu cầu (loại da / tình trạng / ngân sách / loại sản phẩm) hoặ | — | 0 sp, 0 giá đúng | 2.2s | 35đ | ✅ |

## Câu chưa đạt — câu trả lời đầy đủ

### L-009 · Tôi thường mua gì?

- Mong muốn: Nói rõ chưa có lịch sử mua
- Tool: get_my_profile
- ✘ thiếu ý mong đợi (chua co / chua mua / chua tung / chua ghi nhan)
- ✔ không liệt kê sản phẩm

```text
Chào bạn Bùi Thu Mai, rất vui được gặp bạn!

Hiện tại mình chưa thấy lịch sử mua hàng trước đây của bạn trên hệ thống LuxBerry Beauty. Để mình có thể hỗ trợ bạn tốt nhất, bạn chia sẻ thêm cho mình một chút về nhu cầu hiện tại nhé:

*   Bạn đang quan tâm đến dòng sản phẩm nào (ví dụ: làm sạch da, dưỡng ẩm, trang điểm, hay chăm sóc tóc...)?
*   Da của bạn thuộc loại nào (da dầu, da khô, da nhạy cảm...) hoặc bạn đang gặp vấn đề gì về da muốn cải thiện không (mụn, thâm, lão hóa...)?

Nếu bạn cần tư vấn một quy trình chăm sóc da hoàn chỉnh, đừng ngần ngại cho mình biết nhé!
```
