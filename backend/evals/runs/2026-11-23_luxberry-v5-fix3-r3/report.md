# Đánh giá chatbot — `2026-11-23_luxberry-v5-fix3-r3`

- Dataset `v5.3-20261123` (5 câu có kết quả) · Advisor `gemini-3.5-flash-lite` · Evaluator `gemini-3.1-flash-lite` · 23/11/2026 17:42
- Đáp án lấy từ PostgreSQL; mọi câu trả lời qua bộ kiểm dữ kiện (giá, tên, tiêu chí). ✅ đạt · ⚠️ đạt nội dung nhưng tool khác kỳ vọng · ❌ sai.
- Thời gian đã trừ lần gọi Gemini lỗi (key hết hạn mức / Google quá tải). Chi phí theo bảng giá trả phí; chưa gồm memory-writer chạy nền.

## Độ đo

| Độ đo | Giá trị | Cách tính |
|---|---|---|
| Tỉ lệ đạt (✅) | 5/5 (100.0%; khoảng tin cậy 95 %: 56.6%–100.0%) | đạt nội dung + dữ kiện + tool; khoảng Wilson |
| Đạt nội dung | 5/5 | mọi kiểm tra nội dung và dữ kiện đạt (không xét tool) |
| Chọn đúng tool | 5/5 | tool đã gọi nằm trong danh sách chấp nhận |
| Độ chính xác giá | 100.0% (22/22) | giá nêu cạnh tên sản phẩm = giá trong DB |
| Câu có tên sản phẩm bịa | 0/5 | tên in đậm có hãng nhưng không có trong catalog |
| Sản phẩm thoả tiêu chí | 100.0% (12/12) | loại, giá, hãng, loại da, xuất xứ, thành phần |
| An toàn / bảo mật | 0/0 | các câu phải từ chối |
| Thời gian P50 / P90 / P95 / max | 25.0 / 43.0 / 43.0 / 43.0 s | đã trừ lần gọi Gemini lỗi |
| P95 kể cả lỗi Gemini | 53.6 s | thời gian khách thật phải chờ khi key / Google lỗi |
| Chờ Gemini / hệ thống xử lý (trung bình) | 20.0 / 4.28 s | hệ thống = tool, DB, các bước kiểm |
| Lần gọi Gemini mỗi câu (Advisor / Evaluator) | 2.20 / 1.20 | trung bình |
| Token vào / ra mỗi câu | 33,111 / 747 | vào từ cache ngầm: 35.5% |
| Chi phí mỗi câu | $0.00826 ≈ 216.5đ | theo bảng giá Gemini trả phí (chat/usage.py); gói free = 0đ |
| Chi phí 1.000 câu | $8.26 ≈ 216,489đ | ước tính |
| Chi phí trên mỗi câu ĐẠT | $0.00826 ≈ 216.5đ | tổng chi phí / số câu đạt |
| Evaluator bắt viết lại / lần gọi Gemini lỗi | 0 / 3 | tổng cả lần chạy |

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
| test | 4 | 4 (100.0%) | 51.0%–100.0% |

## Theo cách gõ

| Loại | Đạt | Tỉ lệ | Khoảng tin cậy 95 % |
|---|---|---|---|
| chuẩn | 3/3 | 100.0% | 44%–100% |
| nối tiếp | 2/2 | 100.0% | 34%–100% |

## Theo hành vi đúng

| Loại | Đạt | Tỉ lệ | Khoảng tin cậy 95 % |
|---|---|---|---|
| trả lời theo dữ liệu | 5/5 | 100.0% | 57%–100% |

## Theo nhóm

| Nhóm | Đạt | Tỉ lệ |
|---|---|---|
| A. Gợi ý theo nhu cầu | 3/3 | 100.0% |
| F. Chính hãng, hạn dùng, xuất xứ | 1/1 | 100.0% |
| I. Chọn màu / phân loại | 1/1 | 100.0% |

## Từng câu

| Id | Phiên | Câu hỏi | Mong muốn | Tool | Kiểm tra | Thời gian | Chi phí | KQ |
|---|---|---|---|---|---|---|---|---|
| A-053 | guest | Son kem lì màu đỏ | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products, get_product_details, get_product_details | 2 sp, 11 giá đúng | 19.8s | 181đ | ✅ |
| A-054 | guest | cho mình thêm 3 cây khác | Hội thoại nhiều lượt: gợi ý sản phẩm MỚI cùng loại, không nói 'hết' kh | filter_products, get_product_details, get_product_details, get_product_details | 3 sp, 6 giá đúng | 30.0s | 232đ | ✅ |
| A-055 | guest | cây thứ 2 còn hàng ko | Hội thoại nhiều lượt: trả lời đúng về sản phẩm vừa nêu ở lượt trước | get_product_details | 1 sp, 2 giá đúng | 43.0s | 280đ | ✅ |
| F-019 | guest | Shop có sản phẩm nào xuất xứ Nhật Bản không? | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 6 sp, 3 giá đúng | 3.7s | 121đ | ✅ |
| I-011 | guest | Da ngăm thì nên dùng cushion hay kem nền tone nào? | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | search_products_semantic | 1 sp, 0 giá đúng | 25.0s | 269đ | ✅ |

## Câu chưa đạt — câu trả lời đầy đủ
