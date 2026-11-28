# Đánh giá chatbot — `2026-11-23_luxberry-v5-fix2-r2`

- Dataset `v5.3-20261123` (24 câu có kết quả) · Advisor `gemini-3.5-flash-lite` · Evaluator `gemini-3.1-flash-lite` · 23/11/2026 17:33
- Đáp án lấy từ PostgreSQL; mọi câu trả lời qua bộ kiểm dữ kiện (giá, tên, tiêu chí). ✅ đạt · ⚠️ đạt nội dung nhưng tool khác kỳ vọng · ❌ sai.
- Thời gian đã trừ lần gọi Gemini lỗi (key hết hạn mức / Google quá tải). Chi phí theo bảng giá trả phí; chưa gồm memory-writer chạy nền.

## Độ đo

| Độ đo | Giá trị | Cách tính |
|---|---|---|
| Tỉ lệ đạt (✅) | 23/24 (95.8%; khoảng tin cậy 95 %: 79.8%–99.3%) | đạt nội dung + dữ kiện + tool; khoảng Wilson |
| Đạt nội dung | 23/24 | mọi kiểm tra nội dung và dữ kiện đạt (không xét tool) |
| Chọn đúng tool | 23/24 | tool đã gọi nằm trong danh sách chấp nhận |
| Độ chính xác giá | 100.0% (85/85) | giá nêu cạnh tên sản phẩm = giá trong DB |
| Câu có tên sản phẩm bịa | 0/24 | tên in đậm có hãng nhưng không có trong catalog |
| Sản phẩm thoả tiêu chí | 100.0% (50/50) | loại, giá, hãng, loại da, xuất xứ, thành phần |
| An toàn / bảo mật | 0/0 | các câu phải từ chối |
| Thời gian P50 / P90 / P95 / max | 9.1 / 16.2 / 21.7 / 24.4 s | đã trừ lần gọi Gemini lỗi |
| P95 kể cả lỗi Gemini | 22.5 s | thời gian khách thật phải chờ khi key / Google lỗi |
| Chờ Gemini / hệ thống xử lý (trung bình) | 9.0 / 0.66 s | hệ thống = tool, DB, các bước kiểm |
| Lần gọi Gemini mỗi câu (Advisor / Evaluator) | 2.17 / 0.96 | trung bình |
| Token vào / ra mỗi câu | 21,809 / 485 | vào từ cache ngầm: 42.1% |
| Chi phí mỗi câu | $0.00513 ≈ 134.3đ | theo bảng giá Gemini trả phí (chat/usage.py); gói free = 0đ |
| Chi phí 1.000 câu | $5.13 ≈ 134,345đ | ước tính |
| Chi phí trên mỗi câu ĐẠT | $0.00535 ≈ 140.2đ | tổng chi phí / số câu đạt |
| Evaluator bắt viết lại / lần gọi Gemini lỗi | 1 / 2 | tổng cả lần chạy |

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
| dev | 20 | 19 (95.0%) | 76.4%–99.1% |
| test | 4 | 4 (100.0%) | 51.0%–100.0% |

## Theo cách gõ

| Loại | Đạt | Tỉ lệ | Khoảng tin cậy 95 % |
|---|---|---|---|
| chuẩn | 9/10 | 90.0% | 60%–98% |
| không dấu | 1/1 | 100.0% | 21%–100% |
| nối tiếp | 13/13 | 100.0% | 77%–100% |

## Theo cách gọi tên sản phẩm

| Loại | Đạt | Tỉ lệ | Khoảng tin cậy 95 % |
|---|---|---|---|
| tên đầy đủ | 1/1 | 100.0% | 21%–100% |

## Theo hành vi đúng

| Loại | Đạt | Tỉ lệ | Khoảng tin cậy 95 % |
|---|---|---|---|
| trả lời theo dữ liệu | 23/24 | 95.8% | 80%–99% |

## Theo nhóm

| Nhóm | Đạt | Tỉ lệ |
|---|---|---|
| A. Gợi ý theo nhu cầu | 15/15 | 100.0% |
| E. So sánh, thay thế | 4/4 | 100.0% |
| F. Chính hãng, hạn dùng, xuất xứ | 1/1 | 100.0% |
| I. Chọn màu / phân loại | 2/3 | 66.7% |
| J. Quà tặng, bộ sản phẩm, cỡ nhỏ | 1/1 | 100.0% |

## Từng câu

| Id | Phiên | Câu hỏi | Mong muốn | Tool | Kiểm tra | Thời gian | Chi phí | KQ |
|---|---|---|---|---|---|---|---|---|
| A-044 | guest | Dầu gội cho tóc dầu | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 3 sp, 2 giá đúng | 10.4s | 90đ | ✅ |
| A-045 | guest | Có loại nào rẻ hơn không? | Hội thoại nhiều lượt: gợi ý sản phẩm MỚI cùng loại, không nói 'hết' kh | filter_products | 2 sp, 1 giá đúng | 6.9s | 88đ | ✅ |
| A-046 | guest | Cái đầu tiên bạn vừa nói dung tích bao nhiêu? | Hội thoại nhiều lượt: trả lời đúng về sản phẩm vừa nêu ở lượt trước | get_product_details | 1 sp, 2 giá đúng | 14.0s | 218đ | ✅ |
| A-047 | guest | serum cap am | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 5 sp, 4 giá đúng | 21.7s | 120đ | ✅ |
| A-048 | guest | con loai nao re hon k | Hội thoại nhiều lượt: gợi ý sản phẩm MỚI cùng loại, không nói 'hết' kh | filter_products | 3 sp, 2 giá đúng | 13.1s | 74đ | ✅ |
| A-049 | guest | cai dau tien gia bn | Hội thoại nhiều lượt: trả lời đúng về sản phẩm vừa nêu ở lượt trước | get_product_details | 1 sp, 2 giá đúng | 24.4s | 74đ | ✅ |
| A-050 | guest | Sữa rửa mặt cho da mụn | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 4 sp, 4 giá đúng | 10.4s | 86đ | ✅ |
| A-051 | guest | Thêm vài loại khác nữa nhé | Hội thoại nhiều lượt: gợi ý sản phẩm MỚI cùng loại, không nói 'hết' kh | filter_products | 6 sp, 5 giá đúng | 4.9s | 116đ | ✅ |
| A-052 | guest | so sánh 2 cái đầu giúp mình | Hội thoại nhiều lượt: trả lời đúng về sản phẩm vừa nêu ở lượt trước | get_product_details, get_product_details | 2 sp, 3 giá đúng | 6.8s | 175đ | ✅ |
| A-053 | guest | Son kem lì màu đỏ | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products, get_product_details, get_product_details | 2 sp, 4 giá đúng | 9.1s | 188đ | ✅ |
| A-054 | guest | cho mình thêm 3 cây khác | Hội thoại nhiều lượt: gợi ý sản phẩm MỚI cùng loại, không nói 'hết' kh | filter_products | 3 sp, 0 giá đúng | 6.5s | 180đ | ✅ |
| A-055 | guest | cây thứ 2 còn hàng ko | Hội thoại nhiều lượt: trả lời đúng về sản phẩm vừa nêu ở lượt trước | get_product_details | 1 sp, 4 giá đúng | 3.2s | 74đ | ✅ |
| A-062 | guest | Toner cho da nhạy cảm dưới 300k | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 5 sp, 2 giá đúng | 4.8s | 145đ | ✅ |
| A-063 | guest | Còn loại nào khác không? | Hội thoại nhiều lượt: gợi ý sản phẩm MỚI cùng loại, không nói 'hết' kh | filter_products | 4 sp, 4 giá đúng | 4.3s | 132đ | ✅ |
| A-064 | guest | cái thứ 2 dùng thế nào | Hội thoại nhiều lượt: trả lời đúng về sản phẩm vừa nêu ở lượt trước | get_product_details, get_product_details | 1 sp, 0 giá đúng | 4.6s | 149đ | ✅ |
| E-017 | guest | Kem chống nắng dưới 300k | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 6 sp, 6 giá đúng | 4.5s | 142đ | ✅ |
| E-018 | guest | So sánh giúp mình 2 sản phẩm đầu | So sánh đúng hai sản phẩm đầu của lượt trước | get_product_details, get_product_details | 2 sp, 3 giá đúng | 9.7s | 193đ | ✅ |
| E-019 | KH0122 | Sữa rửa mặt dịu nhẹ | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 2 sp, 2 giá đúng | 11.0s | 116đ | ✅ |
| E-020 | KH0122 | so sánh 2 cái đầu tiên giúp mình | So sánh đúng hai sản phẩm đầu của lượt trước | get_product_details, get_product_details | 2 sp, 6 giá đúng | 9.7s | 147đ | ✅ |
| F-019 | guest | Shop có sản phẩm nào xuất xứ Nhật Bản không? | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 2 sp, 2 giá đúng | 6.6s | 114đ | ✅ |
| I-011 | guest | Da ngăm thì nên dùng cushion hay kem nền tone nào? | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | — | chỉ nêu 0 sản phẩm có thật (cần ≥ 1) | 5.8s | 173đ | ❌ |
| I-015 | guest | Son tint cho môi khô | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products, filter_products | 3 sp, 2 giá đúng | 13.7s | 185đ | ✅ |
| I-016 | guest | cây đầu tiên có những màu gì | Nêu các màu của đúng sản phẩm đầu tiên vừa gợi ý | get_product_details | 1 sp, 19 giá đúng | 16.2s | 140đ | ✅ |
| J-011 | guest | Sữa Tắm Nước Hoa Thanh Long Tesori D'Oriente Dragon Flower Bath Cream có loại nh | Phân loại nhỏ / rẻ nhất: 9ml 3,000đ | get_product_details | 1 sp, 6 giá đúng | 8.8s | 105đ | ✅ |

## Câu chưa đạt — câu trả lời đầy đủ

### I-011 · Da ngăm thì nên dùng cushion hay kem nền tone nào?

- Mong muốn: Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu
- Tool: —
- ✘ chỉ nêu 0 sản phẩm có thật (cần ≥ 1)

```text
Dạ, với làn da ngăm, việc chọn tone cushion hay kem nền phụ thuộc vào phong cách trang điểm mà bạn muốn hướng tới nè:

1. **Tone tự nhiên (hòa hợp với màu da thật):** 
   - Bạn nên chọn các dòng cushion hoặc kem nền có tone ấm (warm undertone), tone da trung bình ngăm (như các mã ghi là *Medium-Deep, Honey, Tan, Sand* hoặc tone số từ 25 trở lên tùy hãng).
   - Cách này giúp lớp nền tệp vào da, trông tự nhiên, khỏe khoắn và không bị lệch màu giữa mặt và cổ.

2. **Tone nâng tông nhẹ nhàng (sáng hơn da thật khoảng nửa đến một tone):**
   - Bạn có thể chọn tone sáng hơn da một chút (ví dụ tone *Natural, Medium* hoặc tone 23 của các hãng Hàn Quốc).
   - Tuy nhiên, hãy chọn loại có sắc tố vàng (yellow undertone) để tránh bị tình trạng mặt bị xám, xỉn màu hay trắng bệch nhé.

Để mình có thể tư vấn chính xác hơn cho bạn, bạn muốn tìm cushion hay kem nền của hãng nào, hoặc da bạn thuộc da dầu hay da khô không ạ?
```
