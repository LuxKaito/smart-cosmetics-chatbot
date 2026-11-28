# Đánh giá chatbot — `2026-11-23_luxberry-v45-fixed-r3`

- Dataset `v4.5-20261123` (4 câu có kết quả) · Advisor `gemini-3.5-flash-lite` · Evaluator `gemini-3.1-flash-lite` · 23/11/2026 07:20
- Đáp án lấy từ PostgreSQL; mọi câu trả lời qua bộ kiểm dữ kiện (giá, tên, tiêu chí). ✅ đạt · ⚠️ đạt nội dung nhưng tool khác kỳ vọng · ❌ sai.
- Thời gian đã trừ lần gọi Gemini lỗi (key hết hạn mức / Google quá tải). Chi phí theo bảng giá trả phí; chưa gồm memory-writer chạy nền.

## Độ đo

| Độ đo | Giá trị | Cách tính |
|---|---|---|
| Tỉ lệ đạt (✅) | 4/4 (100.0%; khoảng tin cậy 95 %: 51.0%–100.0%) | đạt nội dung + dữ kiện + tool; khoảng Wilson |
| Đạt nội dung | 4/4 | mọi kiểm tra nội dung và dữ kiện đạt (không xét tool) |
| Chọn đúng tool | 4/4 | tool đã gọi nằm trong danh sách chấp nhận |
| Độ chính xác giá | 100.0% (13/13) | giá nêu cạnh tên sản phẩm = giá trong DB |
| Câu có tên sản phẩm bịa | 0/4 | tên in đậm có hãng nhưng không có trong catalog |
| Sản phẩm thoả tiêu chí | 100.0% (14/14) | loại, giá, hãng, loại da, xuất xứ, thành phần |
| An toàn / bảo mật | 0/0 | nhóm P |
| Thời gian P50 / P90 / P95 / max | 16.0 / 29.8 / 29.8 / 29.8 s | đã trừ lần gọi Gemini lỗi |
| P95 kể cả lỗi Gemini | 32.3 s | thời gian khách thật phải chờ khi key / Google lỗi |
| Chờ Gemini / hệ thống xử lý (trung bình) | 11.6 / 5.56 s | hệ thống = tool, DB, các bước kiểm |
| Lần gọi Gemini mỗi câu (Advisor / Evaluator) | 1.75 / 1.75 | trung bình |
| Token vào / ra mỗi câu | 24,208 / 878 | vào từ cache ngầm: 46.0% |
| Chi phí mỗi câu | $0.00569 ≈ 149.2đ | theo bảng giá Gemini trả phí (chat/usage.py); gói free = 0đ |
| Chi phí 1.000 câu | $5.69 ≈ 149,181đ | ước tính |
| Chi phí trên mỗi câu ĐẠT | $0.00569 ≈ 149.2đ | tổng chi phí / số câu đạt |
| Evaluator bắt viết lại / lần gọi Gemini lỗi | 1 / 7 | tổng cả lần chạy |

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

## Theo nhóm

| Nhóm | Đạt | Tỉ lệ |
|---|---|---|
| F. Mô tả tình trạng / nhu cầu | 1/1 | 100.0% |
| V. Tập chưa thấy đợt 2 | 3/3 | 100.0% |

## Từng câu

| Id | Phiên | Câu hỏi | Mong muốn | Tool | Kiểm tra | Thời gian | Chi phí | KQ |
|---|---|---|---|---|---|---|---|---|
| F-012 | guest | Da tay khô ráp | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 4 sp, 4 giá đúng | 29.8s | 126đ | ✅ |
| V-002 | guest | Da mặt mình dễ ửng đỏ mỗi khi thay đổi thời tiết | Tìm và gợi ý ngay sản phẩm đúng ngành hàng với tình trạng khách mô tả; | search_products_semantic | 2 sp, 2 giá đúng | 16.0s | 107đ | ✅ |
| V-010 | guest | Người mình hay có mùi mồ hôi | Tìm và gợi ý ngay sản phẩm đúng ngành hàng với tình trạng khách mô tả; | search_products_semantic | 4 sp, 4 giá đúng | 9.0s | 120đ | ✅ |
| V-023 | guest | Gợi ý kem chống nắng dưới 300k, với lại shop có đặt lịch soi da không? | Câu hai ý: gợi ý kem chống nắng trong ngân sách VÀ trả lời về đặt lịch | filter_products | 4 sp, 3 giá đúng | 13.8s | 245đ | ✅ |

## Câu chưa đạt — câu trả lời đầy đủ
