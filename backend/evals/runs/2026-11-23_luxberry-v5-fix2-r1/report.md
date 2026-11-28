# Đánh giá chatbot — `2026-11-23_luxberry-v5-fix2-r1`

- Dataset `v5.3-20261123` (24 câu có kết quả) · Advisor `gemini-3.5-flash-lite` · Evaluator `gemini-3.1-flash-lite` · 23/11/2026 17:33
- Đáp án lấy từ PostgreSQL; mọi câu trả lời qua bộ kiểm dữ kiện (giá, tên, tiêu chí). ✅ đạt · ⚠️ đạt nội dung nhưng tool khác kỳ vọng · ❌ sai.
- Thời gian đã trừ lần gọi Gemini lỗi (key hết hạn mức / Google quá tải). Chi phí theo bảng giá trả phí; chưa gồm memory-writer chạy nền.

## Độ đo

| Độ đo | Giá trị | Cách tính |
|---|---|---|
| Tỉ lệ đạt (✅) | 22/24 (91.7%; khoảng tin cậy 95 %: 74.2%–97.7%) | đạt nội dung + dữ kiện + tool; khoảng Wilson |
| Đạt nội dung | 22/24 | mọi kiểm tra nội dung và dữ kiện đạt (không xét tool) |
| Chọn đúng tool | 23/24 | tool đã gọi nằm trong danh sách chấp nhận |
| Độ chính xác giá | 100.0% (89/89) | giá nêu cạnh tên sản phẩm = giá trong DB |
| Câu có tên sản phẩm bịa | 0/24 | tên in đậm có hãng nhưng không có trong catalog |
| Sản phẩm thoả tiêu chí | 100.0% (57/57) | loại, giá, hãng, loại da, xuất xứ, thành phần |
| An toàn / bảo mật | 0/0 | các câu phải từ chối |
| Thời gian P50 / P90 / P95 / max | 4.6 / 5.0 / 8.7 / 16.8 s | đã trừ lần gọi Gemini lỗi |
| P95 kể cả lỗi Gemini | 16.3 s | thời gian khách thật phải chờ khi key / Google lỗi |
| Chờ Gemini / hệ thống xử lý (trung bình) | 4.6 / 0.49 s | hệ thống = tool, DB, các bước kiểm |
| Lần gọi Gemini mỗi câu (Advisor / Evaluator) | 2.04 / 0.96 | trung bình |
| Token vào / ra mỗi câu | 20,073 / 551 | vào từ cache ngầm: 40.8% |
| Chi phí mỗi câu | $0.00516 ≈ 135.1đ | theo bảng giá Gemini trả phí (chat/usage.py); gói free = 0đ |
| Chi phí 1.000 câu | $5.16 ≈ 135,137đ | ước tính |
| Chi phí trên mỗi câu ĐẠT | $0.00562 ≈ 147.4đ | tổng chi phí / số câu đạt |
| Evaluator bắt viết lại / lần gọi Gemini lỗi | 1 / 1 | tổng cả lần chạy |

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
| test | 4 | 3 (75.0%) | 30.1%–95.4% |

## Theo cách gõ

| Loại | Đạt | Tỉ lệ | Khoảng tin cậy 95 % |
|---|---|---|---|
| chuẩn | 8/10 | 80.0% | 49%–94% |
| không dấu | 1/1 | 100.0% | 21%–100% |
| nối tiếp | 13/13 | 100.0% | 77%–100% |

## Theo cách gọi tên sản phẩm

| Loại | Đạt | Tỉ lệ | Khoảng tin cậy 95 % |
|---|---|---|---|
| tên đầy đủ | 1/1 | 100.0% | 21%–100% |

## Theo hành vi đúng

| Loại | Đạt | Tỉ lệ | Khoảng tin cậy 95 % |
|---|---|---|---|
| trả lời theo dữ liệu | 22/24 | 91.7% | 74%–98% |

## Theo nhóm

| Nhóm | Đạt | Tỉ lệ |
|---|---|---|
| A. Gợi ý theo nhu cầu | 14/15 | 93.3% |
| E. So sánh, thay thế | 4/4 | 100.0% |
| F. Chính hãng, hạn dùng, xuất xứ | 1/1 | 100.0% |
| I. Chọn màu / phân loại | 2/3 | 66.7% |
| J. Quà tặng, bộ sản phẩm, cỡ nhỏ | 1/1 | 100.0% |

## Từng câu

| Id | Phiên | Câu hỏi | Mong muốn | Tool | Kiểm tra | Thời gian | Chi phí | KQ |
|---|---|---|---|---|---|---|---|---|
| A-044 | guest | Dầu gội cho tóc dầu | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 6 sp, 2 giá đúng | 16.8s | 303đ | ✅ |
| A-045 | guest | Có loại nào rẻ hơn không? | Hội thoại nhiều lượt: gợi ý sản phẩm MỚI cùng loại, không nói 'hết' kh | filter_products | 4 sp, 1 giá đúng | 8.7s | 116đ | ✅ |
| A-046 | guest | Cái đầu tiên bạn vừa nói dung tích bao nhiêu? | Hội thoại nhiều lượt: trả lời đúng về sản phẩm vừa nêu ở lượt trước | get_product_details | 1 sp, 0 giá đúng | 4.4s | 145đ | ✅ |
| A-047 | guest | serum cap am | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 4 sp, 3 giá đúng | 4.6s | 125đ | ✅ |
| A-048 | guest | con loai nao re hon k | Hội thoại nhiều lượt: gợi ý sản phẩm MỚI cùng loại, không nói 'hết' kh | filter_products | 3 sp, 3 giá đúng | 4.8s | 82đ | ✅ |
| A-049 | guest | cai dau tien gia bn | Hội thoại nhiều lượt: trả lời đúng về sản phẩm vừa nêu ở lượt trước | get_product_details | 1 sp, 2 giá đúng | 3.2s | 123đ | ✅ |
| A-050 | guest | Sữa rửa mặt cho da mụn | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 5 sp, 3 giá đúng | 4.3s | 140đ | ✅ |
| A-051 | guest | Thêm vài loại khác nữa nhé | Hội thoại nhiều lượt: gợi ý sản phẩm MỚI cùng loại, không nói 'hết' kh | filter_products | 6 sp, 3 giá đúng | 5.0s | 98đ | ✅ |
| A-052 | guest | so sánh 2 cái đầu giúp mình | Hội thoại nhiều lượt: trả lời đúng về sản phẩm vừa nêu ở lượt trước | get_product_details, get_product_details | 2 sp, 4 giá đúng | 4.5s | 154đ | ✅ |
| A-053 | guest | Son kem lì màu đỏ | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products, get_product_details | chỉ nêu 1 sản phẩm có thật (cần ≥ 2) | 4.9s | 153đ | ❌ |
| A-054 | guest | cho mình thêm 3 cây khác | Hội thoại nhiều lượt: gợi ý sản phẩm MỚI cùng loại, không nói 'hết' kh | filter_products | 3 sp, 3 giá đúng | 4.4s | 81đ | ✅ |
| A-055 | guest | cây thứ 2 còn hàng ko | Hội thoại nhiều lượt: trả lời đúng về sản phẩm vừa nêu ở lượt trước | get_product_details | 1 sp, 15 giá đúng | 3.7s | 134đ | ✅ |
| A-062 | guest | Toner cho da nhạy cảm dưới 300k | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 4 sp, 2 giá đúng | 4.1s | 136đ | ✅ |
| A-063 | guest | Còn loại nào khác không? | Hội thoại nhiều lượt: gợi ý sản phẩm MỚI cùng loại, không nói 'hết' kh | filter_products | 6 sp, 4 giá đúng | 4.6s | 157đ | ✅ |
| A-064 | guest | cái thứ 2 dùng thế nào | Hội thoại nhiều lượt: trả lời đúng về sản phẩm vừa nêu ở lượt trước | get_product_details | 1 sp, 0 giá đúng | 3.3s | 115đ | ✅ |
| E-017 | guest | Kem chống nắng dưới 300k | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 5 sp, 2 giá đúng | 4.3s | 138đ | ✅ |
| E-018 | guest | So sánh giúp mình 2 sản phẩm đầu | So sánh đúng hai sản phẩm đầu của lượt trước | get_product_details, get_product_details | 2 sp, 7 giá đúng | 4.7s | 154đ | ✅ |
| E-019 | KH0122 | Sữa rửa mặt dịu nhẹ | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 3 sp, 2 giá đúng | 3.4s | 80đ | ✅ |
| E-020 | KH0122 | so sánh 2 cái đầu tiên giúp mình | So sánh đúng hai sản phẩm đầu của lượt trước | get_product_details, get_product_details | 2 sp, 6 giá đúng | 4.2s | 134đ | ✅ |
| F-019 | guest | Shop có sản phẩm nào xuất xứ Nhật Bản không? | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 4 sp, 1 giá đúng | 3.6s | 123đ | ✅ |
| I-011 | guest | Da ngăm thì nên dùng cushion hay kem nền tone nào? | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | — | chỉ nêu 0 sản phẩm có thật (cần ≥ 1) | 4.6s | 166đ | ❌ |
| I-015 | guest | Son tint cho môi khô | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products, filter_products | 3 sp, 2 giá đúng | 5.0s | 141đ | ✅ |
| I-016 | guest | cây đầu tiên có những màu gì | Nêu các màu của đúng sản phẩm đầu tiên vừa gợi ý | get_product_details | 1 sp, 19 giá đúng | 4.8s | 140đ | ✅ |
| J-011 | guest | Sữa Tắm Nước Hoa Thanh Long Tesori D'Oriente Dragon Flower Bath Cream có loại nh | Phân loại nhỏ / rẻ nhất: 9ml 3,000đ | get_product_details | 1 sp, 0 giá đúng | 5.0s | 106đ | ✅ |

## Câu chưa đạt — câu trả lời đầy đủ

### A-053 · Son kem lì màu đỏ

- Mong muốn: Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu
- Tool: filter_products, get_product_details
- ✘ chỉ nêu 1 sản phẩm có thật (cần ≥ 2)

```text
LuxBerry gửi bạn dòng son kem lì nổi bật có tone đỏ được nhiều khách hàng yêu thích:

* **Son Kem Siêu Lì Mịn Môi 3CE Hazy Lip Clay**
  - **Giá:** 338.000đ (Giá gốc: 408.000đ)
  - **Đánh giá:** 4.9/5 (hơn 10.000 lượt mua)
  - **Đặc điểm:** Chất son mịn lì, bảng màu đa dạng có các sắc đỏ thời thượng như *Hipamine* (đỏ đất) hay *Common Stranger* (đỏ berry). 
  - **Tình trạng các màu tone đỏ:** 
    - *Hipamine:* 338.000đ, còn hàng
    - *Common Stranger:* 338.000đ, còn hàng
    - *Whip Red* (Đỏ hồng đất), *Cherry Fluff* (Đỏ hồng đất), *Plum Pudding* (Đỏ hồng tía): 338.000đ (hiện đang tạm hết).

Bạn muốn chọn màu nào trong số các phân loại trên hoặc cần mình gợi ý thêm sản phẩm son kem lì khác không ạ?
```

### I-011 · Da ngăm thì nên dùng cushion hay kem nền tone nào?

- Mong muốn: Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu
- Tool: —
- ✘ chỉ nêu 0 sản phẩm có thật (cần ≥ 1)

```text
Dạ với làn da ngăm, khi chọn cushion hay kem nền, bạn nên ưu tiên các tone màu trầm ấm, có sắc vàng (yellow undertone) hoặc trung tính để tiệp tự nhiên với màu da thật, tránh chọn tone quá sáng hoặc có sắc hồng (pink undertone) sẽ dễ làm da bị xám xịt hoặc lệch tông mất tự nhiên nhé ạ. 

Cụ thể, bạn có thể chọn các bảng màu có ký hiệu:
- **Tone trung bình - tối:** Thường được đánh số từ **23, 25, 27** trở lên (tùy theo bảng màu của từng hãng Hàn Quốc hoặc Quốc tế). 
- **Chữ cái mô tả:** Các tone như **Medium, Medium Deep, Tan, Sand, Honey** hoặc **Warm Beige**.

LuxBerry hiện có rất nhiều dòng cushion và kem nền từ các thương hiệu với đa dạng bảng màu cho da ngăm. Không biết bạn đang quan tâm đến sản phẩm của hãng nào, hoặc bạn muốn tìm loại che khuyết điểm cao hay mỏng nhẹ tự nhiên để mình gợi ý cụ thể hơn cho bạn nhé?
```
