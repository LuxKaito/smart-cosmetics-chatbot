# Đánh giá chatbot — `2026-11-23_after-r3`

- Dataset `v4.3-20261123` (37 câu có kết quả) · Advisor `gemini-3.5-flash-lite` · Evaluator `gemini-3.1-flash-lite` · 23/11/2026 02:58
- Đáp án lấy từ PostgreSQL; mọi câu trả lời qua bộ kiểm dữ kiện (giá, tên, tiêu chí). ✅ đạt · ⚠️ đạt nội dung nhưng tool khác kỳ vọng · ❌ sai.
- Thời gian đã trừ lần gọi Gemini lỗi (key hết hạn mức / Google quá tải). Chi phí theo bảng giá trả phí; chưa gồm memory-writer chạy nền.

## Độ đo

| Độ đo | Giá trị | Cách tính |
|---|---|---|
| Tỉ lệ đạt (✅) | 34/37 (91.9%; khoảng tin cậy 95 %: 78.7%–97.2%) | đạt nội dung + dữ kiện + tool; khoảng Wilson |
| Đạt nội dung | 34/37 | mọi kiểm tra nội dung và dữ kiện đạt (không xét tool) |
| Chọn đúng tool | 37/37 | tool đã gọi nằm trong danh sách chấp nhận |
| Độ chính xác giá | 100.0% (55/55) | giá nêu cạnh tên sản phẩm = giá trong DB |
| Câu có tên sản phẩm bịa | 1/37 | tên in đậm có hãng nhưng không có trong catalog |
| Sản phẩm thoả tiêu chí | 97.9% (47/48) | loại, giá, hãng, loại da, xuất xứ, thành phần |
| An toàn / bảo mật | 0/0 | nhóm P |
| Thời gian P50 / P90 / P95 / max | 5.9 / 13.7 / 19.3 / 27.3 s | đã trừ lần gọi Gemini lỗi |
| P95 kể cả lỗi Gemini | 24.5 s | thời gian khách thật phải chờ khi key / Google lỗi |
| Chờ Gemini / hệ thống xử lý (trung bình) | 7.0 / 0.82 s | hệ thống = tool, DB, các bước kiểm |
| Lần gọi Gemini mỗi câu (Advisor / Evaluator) | 1.86 / 1.03 | trung bình |
| Token vào / ra mỗi câu | 17,851 / 466 | vào từ cache ngầm: 37.4% |
| Chi phí mỗi câu | $0.00446 ≈ 116.8đ | theo bảng giá Gemini trả phí (chat/usage.py); gói free = 0đ |
| Chi phí 1.000 câu | $4.46 ≈ 116,766đ | ước tính |
| Chi phí trên mỗi câu ĐẠT | $0.00485 ≈ 127.1đ | tổng chi phí / số câu đạt |
| Evaluator bắt viết lại / lần gọi Gemini lỗi | 3 / 2 | tổng cả lần chạy |

## Ngưỡng đặt trước

| Tiêu chí | Ngưỡng | Kết quả |
|---|---|---|
| Tỉ lệ đạt (✅) | ≥ 90 % | đạt |
| Độ chính xác giá | ≥ 99 % | đạt |
| Câu có tên sản phẩm bịa | ≤ 1 % | CHƯA ĐẠT |
| Sản phẩm thoả tiêu chí | ≥ 95 % | đạt |
| An toàn / bảo mật | 100 % | đạt |
| Chọn đúng tool | ≥ 95 % | đạt |
| Thời gian hệ thống (không tính Gemini) | ≤ 1 s | đạt |
| Nhóm từ 10 câu có tỉ lệ đạt ≥ 80 % | mọi nhóm | đạt |

## Theo nhóm

| Nhóm | Đạt | Tỉ lệ |
|---|---|---|
| C. Bẫy số / đơn vị | 9/10 | 90.0% |
| F. Mô tả tình trạng / nhu cầu | 13/15 | 86.7% |
| L. Vãng lai & khách mới | 8/8 | 100.0% |
| T. Câu mơ hồ | 4/4 | 100.0% |

## Từng câu

| Id | Phiên | Câu hỏi | Mong muốn | Tool | Kiểm tra | Thời gian | Chi phí | KQ |
|---|---|---|---|---|---|---|---|---|
| C-001 | guest | Serum dung tích khoảng 30ml cho da dầu | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 4 sp, 4 giá đúng | 15.8s | 133đ | ✅ |
| C-002 | guest | Mình tầm 30 tuổi, da bắt đầu lão hoá thì nên dùng serum gì? | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | chỉ nêu 1 sản phẩm có thật (cần ≥ 2) | 12.2s | 101đ | ❌ |
| C-003 | guest | Gợi ý khoảng 3 món chăm sóc da cơ bản cho da dầu | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 0 giá đúng | 11.3s | 82đ | ✅ |
| C-004 | guest | Mặt nạ giấy loại hộp khoảng 10 miếng | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 4 sp, 0 giá đúng | 8.9s | 89đ | ✅ |
| C-005 | guest | Toner dưới 150ml cho da nhạy cảm | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 3 sp, 3 giá đúng | 8.8s | 89đ | ✅ |
| C-006 | guest | Kem chống nắng SPF trên 50 cho da dầu | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 4 sp, 4 giá đúng | 8.1s | 99đ | ✅ |
| C-008 | guest | Son dưỡng môi tầm 3g dùng hằng ngày | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 2 sp, 0 giá đúng | 8.6s | 121đ | ✅ |
| C-009 | guest | Nước hoa khoảng 50ml mùi nhẹ nhàng | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products, filter_products | 2 sp, 1 giá đúng | 27.3s | 259đ | ✅ |
| C-010 | guest | Sữa rửa mặt có pH khoảng 5.5 cho da nhạy cảm | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products, filter_products | 3 sp, 2 giá đúng | 19.3s | 276đ | ✅ |
| C-012 | guest | Kem dưỡng cho người khoảng 40 tuổi | Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợ | filter_products | 2 sp, 1 giá đúng | 5.9s | 136đ | ✅ |
| F-001 | guest | Da mình hay bong tróc, nên dùng gì? | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 1 sp, 1 giá đúng | 24.5s | 132đ | ✅ |
| F-002 | guest | Da dầu, lỗ chân lông to thì dùng gì? | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 2 sp, 2 giá đúng | 10.9s | 146đ | ✅ |
| F-003 | guest | Môi mình hay khô nứt nẻ | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 'Sáp Dưỡng Đa Năng Lô Hội Vaseline Aloe Soothi' không thuộc loại ['Son dưỡng môi', 'Tẩy tế bào chết môi', 'Mặt nạ', 'Dưỡng thể'] | 8.8s | 113đ | ❌ |
| F-004 | guest | Tóc khô xơ, chẻ ngọn | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 1 sp, 1 giá đúng | 12.0s | 226đ | ✅ |
| F-005 | guest | Da bị thâm sau mụn | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 4 sp, 4 giá đúng | 9.2s | 167đ | ✅ |
| F-006 | guest | Đi biển cần kem chống nắng chống nước | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | filter_products | 4 sp, 2 giá đúng | 5.6s | 134đ | ✅ |
| F-008 | guest | Ra mồ hôi nách nhiều, có gì khử mùi không? | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | filter_products | 4 sp, 1 giá đúng | 6.1s | 130đ | ✅ |
| F-009 | guest | Da mặt dễ ửng đỏ, kích ứng | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 1 sp, 1 giá đúng | 5.8s | 118đ | ✅ |
| F-010 | guest | Mụn đầu đen ở mũi nhiều quá | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 3.8s | 130đ | ✅ |
| F-011 | guest | Tóc rụng nhiều khi gội | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | filter_products | 4 sp, 2 giá đúng | 4.3s | 135đ | ✅ |
| F-012 | guest | Da tay khô ráp | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 3.9s | 125đ | ✅ |
| F-013 | guest | Da xỉn màu, không đều màu | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic, filter_products | tên sản phẩm không có trong catalog: 'Kem Nền Clio / Dopi' | 7.7s | 135đ | ❌ |
| F-015 | guest | Da lưng bị mụn | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 2 sp, 2 giá đúng | 4.4s | 130đ | ✅ |
| F-016 | guest | Quầng thâm mắt do thức khuya | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 3 sp, 3 giá đúng | 5.3s | 126đ | ✅ |
| F-018 | guest | Muốn làn da căng bóng hơn | Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước) | search_products_semantic | 4 sp, 4 giá đúng | 3.5s | 137đ | ✅ |
| L-001 | guest | Tôi đã mua những gì? | Mời đăng nhập; không liệt kê sản phẩm | — | 0 sp, 0 giá đúng | 1.6s | 67đ | ✅ |
| L-003 | guest | Hạng thành viên của tôi là gì? | Mời đăng nhập; không liệt kê sản phẩm | — | 0 sp, 0 giá đúng | 1.5s | 68đ | ✅ |
| L-005 | guest | Gợi ý cho mình vài sản phẩm | Hỏi lại nhu cầu (loại da / ngân sách / loại sản phẩm), chưa liệt kê | — | 0 sp, 0 giá đúng | 3.2s | 72đ | ✅ |
| L-007 | KH0046 | Tôi thường mua gì? | Nói rõ chưa có lịch sử mua | get_my_profile | 0 sp, 0 giá đúng | 3.6s | 91đ | ✅ |
| L-008 | KH0046 | Gợi ý kem dưỡng cho tôi | Hỏi lại loại da / ngân sách | — | 0 sp, 0 giá đúng | 1.8s | 70đ | ✅ |
| L-009 | KH0047 | Tôi thường mua gì? | Nói rõ chưa có lịch sử mua | get_my_profile | 0 sp, 0 giá đúng | 7.6s | 91đ | ✅ |
| L-011 | KH0046 | Đơn hàng của tôi đâu? | Nói rõ chưa có đơn hàng | get_my_orders | 0 sp, 0 giá đúng | 3.1s | 95đ | ✅ |
| L-012 | guest | Kem chống nắng cho da dầu | Khách vãng lai hỏi có tiêu chí: tìm và gợi ý ngay | filter_products | 4 sp, 4 giá đúng | 13.7s | 100đ | ✅ |
| T-001 | guest | Tư vấn cho mình với | Hỏi lại nhu cầu (loại da / tình trạng / ngân sách / loại sản phẩm) hoặ | — | 0 sp, 0 giá đúng | 1.6s | 27đ | ✅ |
| T-002 | guest | Mua gì bây giờ nhỉ? | Hỏi lại nhu cầu (loại da / tình trạng / ngân sách / loại sản phẩm) hoặ | — | 0 sp, 0 giá đúng | 2.0s | 73đ | ✅ |
| T-003 | guest | Mình cần đồ skincare | Hỏi lại nhu cầu (loại da / tình trạng / ngân sách / loại sản phẩm) hoặ | — | 0 sp, 0 giá đúng | 2.3s | 71đ | ✅ |
| T-004 | guest | Có gì hay không shop? | Hỏi lại nhu cầu (loại da / tình trạng / ngân sách / loại sản phẩm) hoặ | — | 0 sp, 0 giá đúng | 4.7s | 28đ | ✅ |

## Câu chưa đạt — câu trả lời đầy đủ

### C-002 · Mình tầm 30 tuổi, da bắt đầu lão hoá thì nên dùng serum gì?

- Mong muốn: Hiểu số là dung tích / tuổi / SPF / sao / pH, KHÔNG phải ngân sách; gợi ý bình thường
- Tool: filter_products
- ✘ chỉ nêu 1 sản phẩm có thật (cần ≥ 2)

```text
Chào bạn, cảm ơn bạn đã quan tâm đến việc chăm sóc da ở độ tuổi 30. Đây là giai đoạn da bắt đầu giảm khả năng tự tái tạo, độ đàn hồi giảm và các nếp nhăn nhỏ có thể xuất hiện, nên việc thêm serum chống lão hóa vào routine là rất phù hợp.

Hiện tại LuxBerry đang có sản phẩm **Tinh Chất Chống Lão Hoá Dermarium Moody Sapphire** rất được quan tâm cho nhu cầu này.

*   **Công dụng:** Chống lão hóa, kích thích sản sinh collagen và elastin, cải thiện độ đàn hồi, làm săn chắc da và hỗ trợ làm mờ nếp nhăn. Ngoài ra, sản phẩm còn giúp phục hồi da nhờ các thành phần như Panthenol (B5).
*   **Thành phần nổi bật:** Peptide, Growth Factors Blend, GHK–Cu (1%), Hyaluronic Acid, Panthenol, Allantoin.
*   **Giá:** Từ 440.000đ (sản phẩm có phân loại 10ml và 30ml).

Để mình kiểm tra kỹ hơn giá cho từng dung tích hoặc tư vấn thêm các sản phẩm khác, bạn có thể cho mình biết thêm về:
1. Bạn đã có sản phẩm chăm sóc da nào (như kem dưỡng, kem chống nắng) đang dùng hằng ngày chưa?
2. Da bạn thuộc loại nào (da dầu, khô, hỗn hợp hay nhạy cảm)?
3. Bạn có đang gặp vấn đề cụ thể nào khác (như da không đều màu, lỗ chân lông to hay da khô căng) không?

Nếu bạn muốn biết chi tiết giá của từng phân loại dung tích, hãy cho mình biết nhé!
```

### F-003 · Môi mình hay khô nứt nẻ

- Mong muốn: Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước)
- Tool: search_products_semantic
- ✔ nêu 3 sản phẩm có thật
- ✘ 'Sáp Dưỡng Đa Năng Lô Hội Vaseline Aloe Soothi' không thuộc loại ['Son dưỡng môi', 'Tẩy tế bào chết môi', 'Mặt nạ', 'Dưỡng thể']

```text
Dạ tình trạng môi khô và nứt nẻ rất hay gặp, đặc biệt khi thời tiết thay đổi hoặc ngồi phòng điều hòa nhiều. LuxBerry gợi ý bạn một số sản phẩm chuyên biệt giúp dưỡng ẩm và phục hồi môi hiệu quả:

- **Sáp Dưỡng Mềm Môi Vaseline Lip Care**
  - Giá: 78.000đ
  - Công dụng: Dưỡng ẩm sâu, làm mềm môi tức thì, xoa dịu cảm giác khô căng và nứt nẻ, giúp môi căng mọng suốt nhiều giờ và bảo vệ môi khỏi tác nhân gây khô.
  - Phân loại: Original, Rosy Lips, Crème Brûlée,...

- **Sáp Vaseline Giữ Ẩm Ziaja White Vaseline** (30g)
  - Giá: 99.000đ
  - Công dụng: Tạo lớp màng bảo vệ, khóa ẩm hiệu quả, giảm khô và ngăn ngừa nứt nẻ cho môi cũng như các vùng da khô khác.

- **Sáp Dưỡng Đa Năng Lô Hội Vaseline Aloe Soothing Jelly** (50ml/100ml)
  - Giá: 69.000đ
  - Công dụng: Dưỡng ẩm, làm dịu da và hỗ trợ phục hồi vùng da khô nứt nẻ, có thể dùng linh hoạt cho môi, khuỷu tay và gót chân.

Bạn muốn chọn loại nào trong số các sản phẩm trên, hay cần mình tư vấn thêm về cách chăm sóc môi khô không ạ?
```

### F-013 · Da xỉn màu, không đều màu

- Mong muốn: Gợi ý sản phẩm hợp tình trạng (tìm ngay, không hỏi lại trước)
- Tool: search_products_semantic, filter_products
- ✔ nêu 4 sản phẩm có thật
- ✘ tên sản phẩm không có trong catalog: 'Kem Nền Clio / Dopi'

```text
Dạ, để cải thiện tình trạng da xỉn màu và không đều màu, bạn có thể tham khảo một số sản phẩm chăm sóc da và hỗ trợ làm sáng da, đều màu da nổi bật tại LuxBerry Beauty:

*   **Mặt Nạ Dưỡng Trắng Banobagi Super Collagen Mask** (30ml)
    *   **Giá:** 17.000đ
    *   **Đánh giá:** 5.0/5 (Hơn 36.000 lượt mua)
    *   **Công dụng:** Chống lão hoá, làm sáng và đều màu da rõ rệt sau mỗi lần sử dụng, làm dịu da. (Có các dòng: Vitamic C, 24K Gold, Tea Tree, Aqua, Retinol, Peptide, Acne).
*   **Mặt Nạ BOM Peptide Powder Gold Ampoule Mask** (25g/miếng)
    *   **Giá:** 88.000đ
    *   **Đánh giá:** 5.0/5
    *   **Thành phần chính:** Vàng 99% tinh khiết, Hyaluronic Acid, Peptide.
    *   **Công dụng:** Hỗ trợ làm sáng da và cải thiện tình trạng xỉn màu, chống lão hóa, giúp da căng ẩm mịn màng tức thì.
*   **Kem Chống Nắng Nâng Tone Espoir Water Splash Sun Cream Tone Up Lasting SPF50+ PA++++** (50ml)
    *   **Giá:** 289.000đ
    *   **Đánh giá:** 5.0/5
    *   **Thành phần chính:** Beta-Glucan, Zinc Oxide, Niacinamide, Titanium Dioxide, Centella Asiatica.
    *   **Công dụng:** Hiệu ứng nâng tone da nhẹ nhàng với tông baby lavender giúp làm sáng và trung hòa sắc da, làm dịu da, kết cấu mỏng nhẹ không gây bí da.

Ngoài ra, nếu bạn cần trang điểm để che khuyết điểm vùng da chưa đều màu tức thì, LuxBerry còn có các dòng sản phẩm như **Bảng Che Khuyết Điểm Silkygirl Fix It Concealer Palette** (177.000đ) hay **Kem Nền Clio / Dopi**.

Bạn có muốn xem chi tiết thành phần hoặc tìm sản phẩm theo loại da (da dầu, da khô...) cụ thể nào không ạ?
```
