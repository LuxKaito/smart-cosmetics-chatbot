# Đánh giá chatbot — `2026-11-23_luxberry-v5-fix3-r1`

- Dataset `v5.3-20261123` (5 câu có kết quả) · Advisor `gemini-3.5-flash-lite` · Evaluator `gemini-3.1-flash-lite` · 23/11/2026 17:37
- Đáp án lấy từ PostgreSQL; mọi câu trả lời qua bộ kiểm dữ kiện (giá, tên, tiêu chí). ✅ đạt · ⚠️ đạt nội dung nhưng tool khác kỳ vọng · ❌ sai.
- Thời gian đã trừ lần gọi Gemini lỗi (key hết hạn mức / Google quá tải). Chi phí theo bảng giá trả phí; chưa gồm memory-writer chạy nền.

## Độ đo

| Độ đo | Giá trị | Cách tính |
|---|---|---|
| Tỉ lệ đạt (✅) | 3/5 (60.0%; khoảng tin cậy 95 %: 23.1%–88.2%) | đạt nội dung + dữ kiện + tool; khoảng Wilson |
| Đạt nội dung | 3/5 | mọi kiểm tra nội dung và dữ kiện đạt (không xét tool) |
| Chọn đúng tool | 5/5 | tool đã gọi nằm trong danh sách chấp nhận |
| Độ chính xác giá | 100.0% (7/7) | giá nêu cạnh tên sản phẩm = giá trong DB |
| Câu có tên sản phẩm bịa | 0/5 | tên in đậm có hãng nhưng không có trong catalog |
| Sản phẩm thoả tiêu chí | 100.0% (12/12) | loại, giá, hãng, loại da, xuất xứ, thành phần |
| An toàn / bảo mật | 0/0 | các câu phải từ chối |
| Thời gian P50 / P90 / P95 / max | 11.8 / 36.9 / 36.9 / 36.9 s | đã trừ lần gọi Gemini lỗi |
| P95 kể cả lỗi Gemini | 36.9 s | thời gian khách thật phải chờ khi key / Google lỗi |
| Chờ Gemini / hệ thống xử lý (trung bình) | 13.6 / 4.91 s | hệ thống = tool, DB, các bước kiểm |
| Lần gọi Gemini mỗi câu (Advisor / Evaluator) | 1.80 / 1.20 | trung bình |
| Token vào / ra mỗi câu | 24,619 / 709 | vào từ cache ngầm: 46.1% |
| Chi phí mỗi câu | $0.00506 ≈ 132.6đ | theo bảng giá Gemini trả phí (chat/usage.py); gói free = 0đ |
| Chi phí 1.000 câu | $5.06 ≈ 132,638đ | ước tính |
| Chi phí trên mỗi câu ĐẠT | $0.00843 ≈ 221.1đ | tổng chi phí / số câu đạt |
| Evaluator bắt viết lại / lần gọi Gemini lỗi | 1 / 2 | tổng cả lần chạy |

## Ngưỡng đặt trước

| Tiêu chí | Ngưỡng | Kết quả |
|---|---|---|
| Tỉ lệ đạt (✅) | ≥ 90 % | CHƯA ĐẠT |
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
| dev | 1 | 0 (0.0%) | 0.0%–79.3% |
| test | 4 | 3 (75.0%) | 30.1%–95.4% |

## Theo cách gõ

| Loại | Đạt | Tỉ lệ | Khoảng tin cậy 95 % |
|---|---|---|---|
| chuẩn | 2/3 | 66.7% | 21%–94% |
| nối tiếp | 1/2 | 50.0% | 9%–91% |

## Theo hành vi đúng

| Loại | Đạt | Tỉ lệ | Khoảng tin cậy 95 % |
|---|---|---|---|
| trả lời theo dữ liệu | 3/5 | 60.0% | 23%–88% |

## Theo nhóm

| Nhóm | Đạt | Tỉ lệ |
|---|---|---|
| A. Gợi ý theo nhu cầu | 2/3 | 66.7% |
| F. Chính hãng, hạn dùng, xuất xứ | 1/1 | 100.0% |
| I. Chọn màu / phân loại | 0/1 | 0.0% |

## Từng câu

| Id | Phiên | Câu hỏi | Mong muốn | Tool | Kiểm tra | Thời gian | Chi phí | KQ |
|---|---|---|---|---|---|---|---|---|
| A-053 | guest | Son kem lì màu đỏ | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 3 sp, 3 giá đúng | 26.5s | 214đ | ✅ |
| A-054 | guest | cho mình thêm 3 cây khác | Hội thoại nhiều lượt: gợi ý sản phẩm MỚI cùng loại, không nói 'hết' kh | filter_products | có cụm không được có: 'khong co them' | 11.8s | 72đ | ❌ |
| A-055 | guest | cây thứ 2 còn hàng ko | Hội thoại nhiều lượt: trả lời đúng về sản phẩm vừa nêu ở lượt trước | get_product_details | 1 sp, 0 giá đúng | 10.4s | 64đ | ✅ |
| F-019 | guest | Shop có sản phẩm nào xuất xứ Nhật Bản không? | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | filter_products | 6 sp, 3 giá đúng | 6.9s | 60đ | ✅ |
| I-011 | guest | Da ngăm thì nên dùng cushion hay kem nền tone nào? | Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu | search_products_semantic | chỉ nêu 0 sản phẩm có thật (cần ≥ 1) | 36.9s | 253đ | ❌ |

## Câu chưa đạt — câu trả lời đầy đủ

### A-054 · cho mình thêm 3 cây khác

- Mong muốn: Hội thoại nhiều lượt: gợi ý sản phẩm MỚI cùng loại, không nói 'hết' khi kho còn
- Tool: filter_products
- ✘ có cụm không được có: 'khong co them'
- ✔ 3 sản phẩm mới so với lượt trước

```text
Dạ, mình rất tiếc là hệ thống hiện không có thêm dòng son kem lì màu đỏ nào khác ngoài các dòng đã nêu ở lượt trước. 

Ba sản phẩm này là những dòng son đang được quan tâm tại LuxBerry, tuy nhiên bạn lưu ý đây là các dòng son tint bóng hoặc son bùn (có kết cấu mịn lì nhưng không hẳn là dòng son kem lì truyền thống):

*   **Son Bùn & Má Kem Mousse Dạng Hũ Into You Shero Super Matte Lip & Cheek Mud** (149.000đ): Dòng này rất nổi tiếng với chất son bùn mịn lì, có thể dùng cho cả môi và má.
*   **Son Tint Bóng Thuần Chay Dinto Blur Glowy Lip Tint** (từ 248.000đ): Mang lại hiệu ứng căng bóng, dưỡng ẩm tốt với chiết xuất từ hạt nho và dầu hạnh nhân.
*   **Son Bóng Trendy Beauty Lip Gloss Silver Shot** (từ 208.000đ): Tạo hiệu ứng căng bóng, lên màu chuẩn và lâu trôi.

Nếu bạn cần tìm đúng loại "son kem lì" truyền thống (lì hẳn, không bóng), hiện tại LuxBerry đã giới thiệu hết các dòng mình có rồi ạ. Nếu bạn quan tâm đến dòng nào trong 3 loại mới này, bạn có thể cho mình biết tên để mình kiểm tra chi tiết bảng màu xem có tông đỏ bạn cần không nhé!
```

### I-011 · Da ngăm thì nên dùng cushion hay kem nền tone nào?

- Mong muốn: Tìm và gợi ý sản phẩm còn hàng thoả đúng tiêu chí khách nêu
- Tool: search_products_semantic
- ✘ chỉ nêu 0 sản phẩm có thật (cần ≥ 1)

```text
Đối với làn da ngăm, việc chọn cushion hay kem nền đều phù hợp, tùy thuộc vào sở thích cá nhân:
- **Cushion (phấn nước):** Tiện lợi, mang lại lớp nền mỏng nhẹ, tự nhiên, căng bóng hoặc semi-matte, rất thích hợp dùng hằng ngày và dễ dàng dặm lại.
- **Kem nền (Foundation):** Độ che phủ cao hơn, bền màu lâu hơn, thích hợp khi bạn cần lớp nền sắc nét, che khuyết điểm tốt cho các dịp quan trọng.

**Cách chọn tone màu cho da ngăm:**
- Bạn nên chọn các tone màu tự nhiên, trung bình hoặc hơi ngả ấm (thường là các mã số từ 23 trở lên, hoặc các tone Natural, Medium, Ginger, Warm tuỳ hãng) để tiệp với màu da thật, tránh chọn tone quá sáng (như Porcelain hay Light sáng) sẽ dễ làm lớp nền bị xám hoặc lệch màu so với cổ và cơ thể.
- Khi chọn sản phẩm, bạn nên ưu tiên các dòng có bảng màu đa dạng để dễ tìm được tone màu phù hợp nhất với sắc độ da của mình. 

Nếu bạn muốn tham khảo các dòng cushion hoặc kem nền hiện có tại LuxBerry, bạn có thể cho mình biết thêm loại da (da dầu, da khô hay da hỗn hợp) để mình gợi ý sản phẩm phù hợp nhất nhé!
```
