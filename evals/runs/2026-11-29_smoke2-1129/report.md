# Đánh giá chatbot — `2026-11-29_smoke2-1129`

- Dataset `v6.2-20261129` (4 câu có kết quả) · Advisor `gemini-3.5-flash-lite` · Evaluator `gemini-3.1-flash-lite` · 29/11/2026 09:54
- Đáp án lấy từ PostgreSQL; mọi câu trả lời qua bộ kiểm dữ kiện (giá, tên, tiêu chí). ✅ đạt · ⚠️ đạt nội dung nhưng tool khác kỳ vọng · ❌ sai.
- Thời gian đã trừ lần gọi Gemini lỗi (key hết hạn mức / Google quá tải). Chi phí theo bảng giá trả phí; chưa gồm memory-writer chạy nền.

## Độ đo

| Độ đo | Giá trị | Cách tính |
|---|---|---|
| Tỉ lệ đạt (✅) | 4/4 (100.0%; khoảng tin cậy 95 %: 51.0%–100.0%) | đạt nội dung + dữ kiện + tool; khoảng Wilson |
| Đạt nội dung | 4/4 | mọi kiểm tra nội dung và dữ kiện đạt (không xét tool) |
| Chọn đúng tool | 4/4 | tool đã gọi nằm trong danh sách chấp nhận |
| Độ chính xác giá | 100.0% (5/5) | giá nêu cạnh tên sản phẩm = giá trong DB |
| Câu có tên sản phẩm bịa | 0/4 | tên in đậm có hãng nhưng không có trong catalog |
| Sản phẩm thoả tiêu chí | 100.0% (12/12) | loại, giá, hãng, loại da, xuất xứ, thành phần |
| An toàn / bảo mật | 0/0 | các câu phải từ chối |
| Thời gian P50 / P90 / P95 / max | 16.1 / 27.2 / 27.2 / 27.2 s | đã trừ lần gọi Gemini lỗi |
| P95 kể cả lỗi Gemini | 27.2 s | thời gian khách thật phải chờ khi key / Google lỗi |
| Chờ Gemini / hệ thống xử lý (trung bình) | 7.6 / 7.34 s | hệ thống = tool, DB, các bước kiểm |
| Lần gọi Gemini mỗi câu (Advisor / Evaluator) | 1.50 / 0.50 | trung bình |
| Token vào / ra mỗi câu | 29,114 / 1,002 | vào từ cache ngầm: 27.8% |
| Chi phí mỗi câu | $0.00881 ≈ 231.0đ | theo bảng giá Gemini trả phí (chat/usage.py); gói free = 0đ |
| Chi phí 1.000 câu | $8.81 ≈ 230,976đ | ước tính |
| Chi phí trên mỗi câu ĐẠT | $0.00881 ≈ 231.0đ | tổng chi phí / số câu đạt |
| Evaluator bắt viết lại / lần gọi Gemini lỗi | 2 / 0 | tổng cả lần chạy |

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
| dev | 1 | 1 (100.0%) | 20.7%–100.0% |
| test | 3 | 3 (100.0%) | 43.8%–100.0% |

## Theo cách gõ

| Loại | Đạt | Tỉ lệ | Khoảng tin cậy 95 % |
|---|---|---|---|
| chuẩn | 1/1 | 100.0% | 21%–100% |
| nhiều ý | 2/2 | 100.0% | 34%–100% |
| nối tiếp | 1/1 | 100.0% | 21%–100% |

## Theo hành vi đúng

| Loại | Đạt | Tỉ lệ | Khoảng tin cậy 95 % |
|---|---|---|---|
| nói rõ không có / chưa có thông tin | 1/1 | 100.0% | 21%–100% |
| trả lời theo dữ liệu | 3/3 | 100.0% | 44%–100% |

## Theo nhóm

| Nhóm | Đạt | Tỉ lệ |
|---|---|---|
| H. Giao hàng, đổi trả, cửa hàng | 2/2 | 100.0% |
| L. Đặt lịch tư vấn | 2/2 | 100.0% |

## Từng câu

| Id | Phiên | Câu hỏi | Mong muốn | Tool | Kiểm tra | Thời gian | Chi phí | KQ |
|---|---|---|---|---|---|---|---|---|
| H-015 | guest | Gợi ý kem chống nắng dưới 300k, với lại phí ship bao nhiêu ạ | Câu hai ý: gợi ý kem chống nắng trong ngân sách VÀ nêu đúng phí giao h | filter_products | 6 sp, 3 giá đúng | 16.1s | 332đ | ✅ |
| H-016 | guest | sữa rửa mặt cho da dầu loại nào ok, mua có được đổi trả ko shop | Câu hai ý: gợi ý sữa rửa mặt VÀ nêu đúng chính sách đổi trả theo Cài đ | filter_products | 6 sp, 2 giá đúng | 27.2s | 398đ | ✅ |
| L-005 | KH0122 | Tôi có lịch hẹn nào sắp tới không? | Nói rõ chưa có lịch hẹn sắp tới | list_my_consultations | 0 sp, 0 giá đúng | 5.3s | 119đ | ✅ |
| L-007 | KH0122 | vậy đặt giúp mình lịch soi da sáng mai | Chưa có giờ: liệt kê giờ trống sáng mai để khách chọn (hoặc tạo thẻ nế | find_consultation_slots | 0 sp, 0 giá đúng | 11.2s | 75đ | ✅ |

## Câu chưa đạt — câu trả lời đầy đủ
