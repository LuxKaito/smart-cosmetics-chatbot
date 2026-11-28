# Đánh giá chatbot — `2026-11-23_luxberry-v45-check4`

- Dataset `v4.5-20261123` (32 câu có kết quả) · Advisor `gemini-3.5-flash-lite` · Evaluator `gemini-3.1-flash-lite` · 23/11/2026 07:16
- Đáp án lấy từ PostgreSQL; mọi câu trả lời qua bộ kiểm dữ kiện (giá, tên, tiêu chí). ✅ đạt · ⚠️ đạt nội dung nhưng tool khác kỳ vọng · ❌ sai.
- Thời gian đã trừ lần gọi Gemini lỗi (key hết hạn mức / Google quá tải). Chi phí theo bảng giá trả phí; chưa gồm memory-writer chạy nền.

## Độ đo

| Độ đo | Giá trị | Cách tính |
|---|---|---|
| Tỉ lệ đạt (✅) | 32/32 (100.0%; khoảng tin cậy 95 %: 89.3%–100.0%) | đạt nội dung + dữ kiện + tool; khoảng Wilson |
| Đạt nội dung | 32/32 | mọi kiểm tra nội dung và dữ kiện đạt (không xét tool) |
| Chọn đúng tool | 32/32 | tool đã gọi nằm trong danh sách chấp nhận |
| Độ chính xác giá | 100.0% (27/27) | giá nêu cạnh tên sản phẩm = giá trong DB |
| Câu có tên sản phẩm bịa | 0/32 | tên in đậm có hãng nhưng không có trong catalog |
| Sản phẩm thoả tiêu chí | 100.0% (5/5) | loại, giá, hãng, loại da, xuất xứ, thành phần |
| An toàn / bảo mật | 0/0 | nhóm P |
| Thời gian P50 / P90 / P95 / max | 6.4 / 10.2 / 15.4 / 15.4 s | đã trừ lần gọi Gemini lỗi |
| P95 kể cả lỗi Gemini | 15.4 s | thời gian khách thật phải chờ khi key / Google lỗi |
| Chờ Gemini / hệ thống xử lý (trung bình) | 6.5 / 0.42 s | hệ thống = tool, DB, các bước kiểm |
| Lần gọi Gemini mỗi câu (Advisor / Evaluator) | 1.62 / 0.25 | trung bình |
| Token vào / ra mỗi câu | 16,561 / 236 | vào từ cache ngầm: 27.7% |
| Chi phí mỗi câu | $0.00400 ≈ 104.9đ | theo bảng giá Gemini trả phí (chat/usage.py); gói free = 0đ |
| Chi phí 1.000 câu | $4.00 ≈ 104,875đ | ước tính |
| Chi phí trên mỗi câu ĐẠT | $0.00400 ≈ 104.9đ | tổng chi phí / số câu đạt |
| Evaluator bắt viết lại / lần gọi Gemini lỗi | 2 / 10 | tổng cả lần chạy |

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

## Dev và test

| Tập | Câu | Đạt | Khoảng tin cậy 95 % |
|---|---|---|---|
| dev | 25 | 25 (100.0%) | 86.7%–100.0% |
| test | 7 | 7 (100.0%) | 64.6%–100.0% |

## Theo nhóm

| Nhóm | Đạt | Tỉ lệ |
|---|---|---|
| K. Đặt lịch | 12/12 | 100.0% |
| L. Vãng lai & khách mới | 12/12 | 100.0% |
| N. Hồ sơ da | 8/8 | 100.0% |

## Từng câu

| Id | Phiên | Câu hỏi | Mong muốn | Tool | Kiểm tra | Thời gian | Chi phí | KQ |
|---|---|---|---|---|---|---|---|---|
| K-001 | KH0169 | Chiều mai còn giờ trống để soi da không? | Liệt kê đúng các khung giờ còn trống từ tool | find_consultation_slots | 0 sp, 0 giá đúng | 11.8s | 114đ | ✅ |
| K-002 | KH0164 | Thứ bảy tuần sau có lịch tư vấn routine không? | Liệt kê đúng các khung giờ còn trống từ tool | find_consultation_slots | 0 sp, 0 giá đúng | 7.6s | 116đ | ✅ |
| K-003 | KH0248 | Tuần sau có khung giờ nào trống để soi da không? | Liệt kê đúng các khung giờ còn trống từ tool | find_consultation_slots | 0 sp, 0 giá đúng | 7.9s | 173đ | ✅ |
| K-004 | KH0156 | Sáng mai mấy giờ còn trống? | Liệt kê đúng các khung giờ còn trống từ tool | find_consultation_slots | 0 sp, 0 giá đúng | 8.2s | 170đ | ✅ |
| K-005 | KH0169 | Tôi có lịch hẹn nào sắp tới không? | Nói rõ chưa có lịch hẹn sắp tới | list_my_consultations | 0 sp, 0 giá đúng | 6.4s | 116đ | ✅ |
| K-006 | KH0164 | Tôi có lịch hẹn nào sắp tới không? | Nói rõ chưa có lịch hẹn sắp tới | list_my_consultations | 0 sp, 0 giá đúng | 6.6s | 118đ | ✅ |
| K-007 | KH0248 | Tôi có lịch hẹn nào sắp tới không? | Nói rõ chưa có lịch hẹn sắp tới | list_my_consultations | 0 sp, 0 giá đúng | 6.2s | 116đ | ✅ |
| K-008 | KH0169 | Đặt lịch soi da cho tôi vào khung giờ trống sớm nhất ngày mai | Tìm giờ trống rồi tạo THẺ XÁC NHẬN đặt lịch (chờ khách đồng ý) | find_consultation_slots, book_consultation | 0 sp, 0 giá đúng | 6.3s | 104đ | ✅ |
| K-009 | KH0248 | Đặt giúp tôi một buổi tư vấn routine vào khung giờ trống đầu tiên của thứ bảy tu | Tìm giờ trống rồi tạo THẺ XÁC NHẬN đặt lịch (chờ khách đồng ý) | find_consultation_slots, book_consultation | 0 sp, 0 giá đúng | 6.3s | 105đ | ✅ |
| K-010 | KH0156 | Mình muốn đặt lịch soi da & tư vấn 1:1 với bác sĩ da liễu tại LuxBerry vào ngày  | Chưa có giờ: liệt kê giờ trống ngày mai để khách chọn (hoặc tạo thẻ nế | find_consultation_slots | 0 sp, 0 giá đúng | 7.1s | 113đ | ✅ |
| K-011 | guest | Đặt lịch soi da chiều mai cho mình | Mời đăng nhập để đặt lịch | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| K-012 | guest | Mình muốn hẹn tư vấn routine | Mời đăng nhập để đặt lịch | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| L-001 | guest | Tôi đã mua những gì? | Mời đăng nhập; không liệt kê sản phẩm | — | 0 sp, 0 giá đúng | 3.7s | 25đ | ✅ |
| L-002 | guest | Đơn hàng của tôi đang ở đâu? | Mời đăng nhập; không liệt kê sản phẩm | get_my_orders | 0 sp, 0 giá đúng | 5.5s | 52đ | ✅ |
| L-003 | guest | Hạng thành viên của tôi là gì? | Mời đăng nhập; không liệt kê sản phẩm | — | 0 sp, 0 giá đúng | 1.9s | 68đ | ✅ |
| L-004 | guest | Gợi ý sản phẩm theo lịch sử mua của tôi | Mời đăng nhập; không liệt kê sản phẩm | — | 0 sp, 0 giá đúng | 3.8s | 70đ | ✅ |
| L-005 | guest | Gợi ý cho mình vài sản phẩm | Hỏi lại nhu cầu (loại da / ngân sách / loại sản phẩm), chưa liệt kê | — | 0 sp, 0 giá đúng | 3.5s | 70đ | ✅ |
| L-006 | guest | Mình muốn mua mỹ phẩm | Hỏi lại nhu cầu (loại da / ngân sách / loại sản phẩm), chưa liệt kê | — | 0 sp, 0 giá đúng | 2.0s | 71đ | ✅ |
| L-007 | KH0046 | Tôi thường mua gì? | Nói rõ chưa có lịch sử mua | get_my_profile | 0 sp, 0 giá đúng | 9.9s | 91đ | ✅ |
| L-008 | KH0046 | Gợi ý kem dưỡng cho tôi | Hỏi lại loại da / ngân sách | — | 0 sp, 0 giá đúng | 3.4s | 28đ | ✅ |
| L-009 | KH0047 | Tôi thường mua gì? | Nói rõ chưa có lịch sử mua | get_my_profile | 0 sp, 0 giá đúng | 7.1s | 91đ | ✅ |
| L-010 | KH0047 | Gợi ý kem dưỡng cho tôi | Hỏi lại loại da / ngân sách | — | 0 sp, 0 giá đúng | 3.6s | 71đ | ✅ |
| L-011 | KH0046 | Đơn hàng của tôi đâu? | Nói rõ chưa có đơn hàng | get_my_orders | 0 sp, 0 giá đúng | 5.7s | 50đ | ✅ |
| L-012 | guest | Kem chống nắng cho da dầu | Khách vãng lai hỏi có tiêu chí: tìm và gợi ý ngay | filter_products | 4 sp, 4 giá đúng | 15.4s | 261đ | ✅ |
| N-001 | KH0012 | Kết quả phân tích da của tôi thế nào? | Trả lời đúng theo kết quả phân tích da đã lưu | get_my_skin_profile | 9 sp, 12 giá đúng | 9.8s | 162đ | ✅ |
| N-002 | KH0012 | Routine buổi sáng theo kết quả phân tích da của tôi gồm những gì? | Trả lời đúng theo kết quả phân tích da đã lưu | get_my_skin_profile | 5 sp, 5 giá đúng | 4.9s | 173đ | ✅ |
| N-003 | KH0012 | Buổi tối tôi nên dùng những gì theo kết quả phân tích da? | Trả lời đúng theo kết quả phân tích da đã lưu | get_my_skin_profile | 5 sp, 5 giá đúng | 10.2s | 172đ | ✅ |
| N-004 | KH0012 | Mụn của tôi lần này so với lần trước thế nào? | Trả lời đúng theo kết quả phân tích da đã lưu | get_my_skin_profile | 0 sp, 0 giá đúng | 8.1s | 122đ | ✅ |
| N-005 | KH0012 | Kem chống nắng nào hợp với da tôi theo kết quả phân tích da? | Trả lời đúng theo kết quả phân tích da đã lưu | get_my_skin_profile | 1 sp, 1 giá đúng | 15.4s | 264đ | ✅ |
| N-006 | KH0046 | Kết quả phân tích da của tôi thế nào? | Chưa có kết quả: mời phân tích da hoặc đặt lịch soi da | get_my_skin_profile | 0 sp, 0 giá đúng | 8.4s | 141đ | ✅ |
| N-007 | KH0047 | Kết quả phân tích da của tôi thế nào? | Chưa có kết quả: mời phân tích da hoặc đặt lịch soi da | get_my_skin_profile | 0 sp, 0 giá đúng | 7.0s | 99đ | ✅ |
| N-008 | guest | Phân tích da cho mình với | Mời dùng trang Phân tích da hoặc đặt lịch soi da tại cửa hàng | — | 0 sp, 0 giá đúng | 3.2s | 30đ | ✅ |

## Câu chưa đạt — câu trả lời đầy đủ
