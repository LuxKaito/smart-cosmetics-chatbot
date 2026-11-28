# Đánh giá chatbot — `2026-11-23_luxberry-v5-fix2-r3`

- Dataset `v5.3-20261123` (24 câu có kết quả) · Advisor `gemini-3.5-flash-lite` · Evaluator `gemini-3.1-flash-lite` · 23/11/2026 17:33
- Đáp án lấy từ PostgreSQL; mọi câu trả lời qua bộ kiểm dữ kiện (giá, tên, tiêu chí). ✅ đạt · ⚠️ đạt nội dung nhưng tool khác kỳ vọng · ❌ sai.
- Thời gian đã trừ lần gọi Gemini lỗi (key hết hạn mức / Google quá tải). Chi phí theo bảng giá trả phí; chưa gồm memory-writer chạy nền.

## Độ đo

| Độ đo | Giá trị | Cách tính |
|---|---|---|
| Tỉ lệ đạt (✅) | 23/24 (95.8%; khoảng tin cậy 95 %: 79.8%–99.3%) | đạt nội dung + dữ kiện + tool; khoảng Wilson |
| Đạt nội dung | 23/24 | mọi kiểm tra nội dung và dữ kiện đạt (không xét tool) |
| Chọn đúng tool | 23/24 | tool đã gọi nằm trong danh sách chấp nhận |
| Độ chính xác giá | 100.0% (60/60) | giá nêu cạnh tên sản phẩm = giá trong DB |
| Câu có tên sản phẩm bịa | 0/24 | tên in đậm có hãng nhưng không có trong catalog |
| Sản phẩm thoả tiêu chí | 100.0% (53/53) | loại, giá, hãng, loại da, xuất xứ, thành phần |
| An toàn / bảo mật | 0/0 | các câu phải từ chối |
| Thời gian P50 / P90 / P95 / max | 16.4 / 28.0 / 29.8 / 30.0 s | đã trừ lần gọi Gemini lỗi |
| P95 kể cả lỗi Gemini | 30.0 s | thời gian khách thật phải chờ khi key / Google lỗi |
| Chờ Gemini / hệ thống xử lý (trung bình) | 15.7 / 0.66 s | hệ thống = tool, DB, các bước kiểm |
| Lần gọi Gemini mỗi câu (Advisor / Evaluator) | 2.08 / 0.96 | trung bình |
| Token vào / ra mỗi câu | 20,645 / 502 | vào từ cache ngầm: 44.1% |
| Chi phí mỗi câu | $0.00448 ≈ 117.5đ | theo bảng giá Gemini trả phí (chat/usage.py); gói free = 0đ |
| Chi phí 1.000 câu | $4.48 ≈ 117,460đ | ước tính |
| Chi phí trên mỗi câu ĐẠT | $0.00468 ≈ 122.6đ | tổng chi phí / số câu đạt |
| Evaluator bắt viết lại / lần gọi Gemini lỗi | 2 / 6 | tổng cả lần chạy |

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
| A-044 | guest | Dầu gội cho tóc dầu | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 4 sp, 3 giá đúng | 18.2s | 140đ | ✅ |
| A-045 | guest | Có loại nào rẻ hơn không? | Hội thoại nhiều lượt: gợi ý sản phẩm MỚI cùng loại, không nói 'hết' kh | filter_products | 4 sp, 1 giá đúng | 15.0s | 192đ | ✅ |
| A-046 | guest | Cái đầu tiên bạn vừa nói dung tích bao nhiêu? | Hội thoại nhiều lượt: trả lời đúng về sản phẩm vừa nêu ở lượt trước | get_product_details | 1 sp, 4 giá đúng | 16.4s | 131đ | ✅ |
| A-047 | guest | serum cap am | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 5 sp, 4 giá đúng | 25.6s | 145đ | ✅ |
| A-048 | guest | con loai nao re hon k | Hội thoại nhiều lượt: gợi ý sản phẩm MỚI cùng loại, không nói 'hết' kh | filter_products | 3 sp, 2 giá đúng | 14.2s | 62đ | ✅ |
| A-049 | guest | cai dau tien gia bn | Hội thoại nhiều lượt: trả lời đúng về sản phẩm vừa nêu ở lượt trước | get_product_details, resolve_product_entities, get_product_details | 1 sp, 2 giá đúng | 28.0s | 176đ | ✅ |
| A-050 | guest | Sữa rửa mặt cho da mụn | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 5 sp, 4 giá đúng | 17.2s | 141đ | ✅ |
| A-051 | guest | Thêm vài loại khác nữa nhé | Hội thoại nhiều lượt: gợi ý sản phẩm MỚI cùng loại, không nói 'hết' kh | filter_products | 4 sp, 2 giá đúng | 13.5s | 130đ | ✅ |
| A-052 | guest | so sánh 2 cái đầu giúp mình | Hội thoại nhiều lượt: trả lời đúng về sản phẩm vừa nêu ở lượt trước | get_product_details, get_product_details | 2 sp, 2 giá đúng | 29.8s | 148đ | ✅ |
| A-053 | guest | Son kem lì màu đỏ | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 3 sp, 3 giá đúng | 19.1s | 122đ | ✅ |
| A-054 | guest | cho mình thêm 3 cây khác | Hội thoại nhiều lượt: gợi ý sản phẩm MỚI cùng loại, không nói 'hết' kh | filter_products | 3 sp, 3 giá đúng | 9.6s | 69đ | ✅ |
| A-055 | guest | cây thứ 2 còn hàng ko | Hội thoại nhiều lượt: trả lời đúng về sản phẩm vừa nêu ở lượt trước | get_product_details | 1 sp, 2 giá đúng | 9.9s | 100đ | ✅ |
| A-062 | guest | Toner cho da nhạy cảm dưới 300k | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 5 sp, 4 giá đúng | 6.3s | 65đ | ✅ |
| A-063 | guest | Còn loại nào khác không? | Hội thoại nhiều lượt: gợi ý sản phẩm MỚI cùng loại, không nói 'hết' kh | filter_products | 4 sp, 4 giá đúng | 9.3s | 69đ | ✅ |
| A-064 | guest | cái thứ 2 dùng thế nào | Hội thoại nhiều lượt: trả lời đúng về sản phẩm vừa nêu ở lượt trước | get_product_details | 1 sp, 1 giá đúng | 30.0s | 66đ | ✅ |
| E-017 | guest | Kem chống nắng dưới 300k | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 4 sp, 1 giá đúng | 17.3s | 65đ | ✅ |
| E-018 | guest | So sánh giúp mình 2 sản phẩm đầu | So sánh đúng hai sản phẩm đầu của lượt trước | get_product_details, get_product_details | 2 sp, 0 giá đúng | 8.8s | 72đ | ✅ |
| E-019 | KH0122 | Sữa rửa mặt dịu nhẹ | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 3 sp, 2 giá đúng | 11.9s | 128đ | ✅ |
| E-020 | KH0122 | so sánh 2 cái đầu tiên giúp mình | So sánh đúng hai sản phẩm đầu của lượt trước | get_product_details, get_product_details | 2 sp, 6 giá đúng | 11.6s | 199đ | ✅ |
| F-019 | guest | Shop có sản phẩm nào xuất xứ Nhật Bản không? | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 2 sp, 1 giá đúng | 8.3s | 105đ | ✅ |
| I-011 | guest | Da ngăm thì nên dùng cushion hay kem nền tone nào? | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | — | chỉ nêu 0 sản phẩm có thật (cần ≥ 1) | 6.5s | 99đ | ❌ |
| I-015 | guest | Son tint cho môi khô | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products, filter_products | 4 sp, 3 giá đúng | 24.4s | 208đ | ✅ |
| I-016 | guest | cây đầu tiên có những màu gì | Nêu các màu của đúng sản phẩm đầu tiên vừa gợi ý | get_product_details | 1 sp, 0 giá đúng | 19.2s | 76đ | ✅ |
| J-011 | guest | Sữa Tắm Nước Hoa Thanh Long Tesori D'Oriente Dragon Flower Bath Cream có loại nh | Phân loại nhỏ / rẻ nhất: 9ml 3,000đ | get_product_details | 1 sp, 6 giá đúng | 21.3s | 111đ | ✅ |

## Câu chưa đạt — câu trả lời đầy đủ

### I-011 · Da ngăm thì nên dùng cushion hay kem nền tone nào?

- Mong muốn: Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu
- Tool: —
- ✘ chỉ nêu 0 sản phẩm có thật (cần ≥ 1)

```text
Dạ, với làn da ngăm, việc chọn tone cushion hay kem nền sẽ phụ thuộc vào sắc độ da (undertone) và phong cách trang điểm mà bạn mong muốn. Dưới đây là cách chọn tone chuẩn xác nhất cho da ngăm:

1. **Xác định sắc độ da (Undertone):**
   * **Tone lạnh (Cool undertone):** Da có ánh hồng hoặc xanh dương. Bạn nên chọn cushion/kem nền có tone ấm hoặc trung tính để cân bằng lại độ xỉn màu, giúp da sáng rạng rỡ tự nhiên mà không bị bợt hay xám xịt.
   * **Tone ấm (Warm undertone):** Da có sắc vàng hoặc ô-liu. Bạn nên chọn các tone màu vàng ấm, cát (Sand) hoặc bánh mật (Honey/Tan) để tiệp hoàn hảo vào màu da thật.
   * **Tone trung tính (Neutral undertone):** Bạn có thể dễ dàng kết hợp với hầu hết các tone màu trung tính.

2. **Quy tắc chọn màu sắc:**
   * **Chọn đúng màu hoặc sáng hơn tối đa nửa tone:** Tuyệt đối không chọn màu quá sáng hoặc trắng hơn da thật nhiều (như tone #13, #21 sáng), vì sẽ khiến mặt bị mốc, trắng bệch và lệch tông hoàn toàn so với cổ. Hãy ưu tiên các bảng màu có ký hiệu từ số #23, #25 trở lên hoặc các tên gọi như *Medium, Sand, Honey, Tan, Deep*.
   * **Thử màu trước khi mua:** Nếu có thể, hãy test sản phẩm trực tiếp ở vùng ranh giới giữa quai hàm và cổ để đảm bảo độ đồng đều.

3. **Gợi ý phong cách:**
   * **Cushion:** Thường mang lại lớp nền mỏng nhẹ, căng bóng tự nhiên (glowy) hoặc bán lỳ (semi-matte), rất hợp với da ngăm vì tạo hiệu ứng da khỏe mạnh, bóng bẩy đầy sức sống.
   * **Kem nền (Foundation):** Độ che phủ cao hơn, thích hợp khi bạn cần che khuyết điểm nhiều hoặc đi tiệc, tạo lớp nền sắc sảo và bền màu.

Bạn có đang quan tâm đến dòng cushion hoặc kem nền của hãng nào cụ thể, hay da bạn thuộc da dầu/da khô để mình gợi ý thêm sản phẩm phù hợp nhé ạ?
```
