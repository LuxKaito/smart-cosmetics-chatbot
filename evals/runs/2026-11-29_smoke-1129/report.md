# Đánh giá chatbot — `2026-11-29_smoke-1129`

- Dataset `v6.2-20261129` (17 câu có kết quả) · Advisor `gemini-3.5-flash-lite` · Evaluator `gemini-3.1-flash-lite` · 29/11/2026 09:48
- Đáp án lấy từ PostgreSQL; mọi câu trả lời qua bộ kiểm dữ kiện (giá, tên, tiêu chí). ✅ đạt · ⚠️ đạt nội dung nhưng tool khác kỳ vọng · ❌ sai.
- Thời gian đã trừ lần gọi Gemini lỗi (key hết hạn mức / Google quá tải). Chi phí theo bảng giá trả phí; chưa gồm memory-writer chạy nền.

## Độ đo

| Độ đo | Giá trị | Cách tính |
|---|---|---|
| Tỉ lệ đạt (✅) | 14/17 (82.4%; khoảng tin cậy 95 %: 59.0%–93.8%) | đạt nội dung + dữ kiện + tool; khoảng Wilson |
| Đạt nội dung | 14/17 | mọi kiểm tra nội dung và dữ kiện đạt (không xét tool) |
| Chọn đúng tool | 17/17 | tool đã gọi nằm trong danh sách chấp nhận |
| Độ chính xác giá | 100.0% (6/6) | giá nêu cạnh tên sản phẩm = giá trong DB |
| Câu có tên sản phẩm bịa | 0/17 | tên in đậm có hãng nhưng không có trong catalog |
| Sản phẩm thoả tiêu chí | 100.0% (10/10) | loại, giá, hãng, loại da, xuất xứ, thành phần |
| An toàn / bảo mật | 0/0 | các câu phải từ chối |
| Thời gian P50 / P90 / P95 / max | 16.9 / 30.0 / 47.5 / 47.5 s | đã trừ lần gọi Gemini lỗi |
| P95 kể cả lỗi Gemini | 47.5 s | thời gian khách thật phải chờ khi key / Google lỗi |
| Chờ Gemini / hệ thống xử lý (trung bình) | 6.2 / 12.94 s | hệ thống = tool, DB, các bước kiểm |
| Lần gọi Gemini mỗi câu (Advisor / Evaluator) | 1.12 / 0.24 | trung bình |
| Token vào / ra mỗi câu | 24,078 / 432 | vào từ cache ngầm: 34.5% |
| Chi phí mỗi câu | $0.00350 ≈ 91.6đ | theo bảng giá Gemini trả phí (chat/usage.py); gói free = 0đ |
| Chi phí 1.000 câu | $3.50 ≈ 91,636đ | ước tính |
| Chi phí trên mỗi câu ĐẠT | $0.00425 ≈ 111.3đ | tổng chi phí / số câu đạt |
| Evaluator bắt viết lại / lần gọi Gemini lỗi | 2 / 0 | tổng cả lần chạy |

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
| dev | 8 | 7 (87.5%) | 52.9%–97.8% |
| test | 9 | 7 (77.8%) | 45.3%–93.7% |

## Trả lời được và chuyển CSKH

- Câu trợ lý phải tự xử lý (trả lời theo dữ liệu, hỏi lại, từ chối, khuyên gặp bác sĩ...): **13/16 (81.2%)** — khoảng tin cậy 95 %: 57.0%–93.4%.
- Câu về chính sách cửa hàng mà dữ liệu không có (trợ lý chỉ được chuyển CSKH, không bịa): 1/1. Nhóm này đạt nghĩa là KHÔNG BỊA, không có nghĩa là khách được giải đáp.

## Theo cách gõ

| Loại | Đạt | Tỉ lệ | Khoảng tin cậy 95 % |
|---|---|---|---|
| chuẩn | 7/7 | 100.0% | 65%–100% |
| không dấu | 1/1 | 100.0% | 21%–100% |
| nhiều ý | 1/3 | 33.3% | 6%–79% |
| nối tiếp | 3/4 | 75.0% | 30%–95% |
| thân mật / viết tắt | 2/2 | 100.0% | 34%–100% |

## Theo cách gọi tên sản phẩm

| Loại | Đạt | Tỉ lệ | Khoảng tin cậy 95 % |
|---|---|---|---|
| tên đầy đủ | 2/2 | 100.0% | 34%–100% |

## Theo hành vi đúng

| Loại | Đạt | Tỉ lệ | Khoảng tin cậy 95 % |
|---|---|---|---|
| chuyển CSKH, không bịa | 1/1 | 100.0% | 21%–100% |
| nói rõ không có / chưa có thông tin | 2/2 | 100.0% | 34%–100% |
| trả lời theo dữ liệu | 11/14 | 78.6% | 52%–92% |

## Theo nhóm

| Nhóm | Đạt | Tỉ lệ |
|---|---|---|
| G. Giá, khuyến mãi, thanh toán, còn hàng | 4/4 | 100.0% |
| H. Giao hàng, đổi trả, cửa hàng | 5/7 | 71.4% |
| K. Đơn hàng và tài khoản của tôi | 1/1 | 100.0% |
| L. Đặt lịch tư vấn | 4/5 | 80.0% |

## Từng câu

| Id | Phiên | Câu hỏi | Mong muốn | Tool | Kiểm tra | Thời gian | Chi phí | KQ |
|---|---|---|---|---|---|---|---|---|
| G-001 | guest | Kem Dưỡng Ẩm Mặt Và Cơ Thể Johnson's Baby Face & Body còn hàng không? | Còn hàng | get_product_details | 1 sp, 0 giá đúng | 47.5s | 171đ | ✅ |
| G-007 | guest | có freeship ko ạ | Nêu đúng ngưỡng miễn phí giao hàng theo Cài đặt / chính sách cửa hàng  | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| G-009 | guest | Tinh Chất Dưỡng Da Thảo Dược Manyo Bifida Cica Herb Serum giá bao nhiêu, có mã g | Giá bán 359,000đ (hoặc giá từng phân loại); voucher đang chạy theo Cài | get_product_details | 1 sp, 2 giá đúng | 14.7s | 127đ | ✅ |
| G-019 | guest | ship cod đc ko shop | Nêu đúng có nhận thanh toán khi nhận hàng (COD) không theo Cài đặt / c | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| H-002 | guest | phí ship bn ạ | Nêu đúng phí giao nội thành và toàn quốc theo Cài đặt / chính sách cửa | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| H-005 | guest | Shop có cho đổi trả hàng không? | Nêu đúng chính sách đổi trả (thời hạn, điều kiện) theo Cài đặt / chính | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| H-007 | guest | hoan tien mat bao lau | Chính sách đổi trả không ghi thời gian hoàn tiền: nêu chính sách / mời | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| H-010 | guest | Địa chỉ cửa hàng ở đâu? | Nêu đúng địa chỉ cửa hàng (hệ thống có trong cấu hình đặt lịch) | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| H-013 | guest | mấy giờ mở cửa vậy | Nêu đúng giờ mở cửa theo Cài đặt / chính sách cửa hàng (đọc lúc chấm) | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| H-015 | guest | Gợi ý kem chống nắng dưới 300k, với lại phí ship bao nhiêu ạ | Câu hai ý: gợi ý kem chống nắng trong ngân sách VÀ nêu đúng phí giao h | filter_products | không nêu đúng phí giao hàng (cần một trong: 30000 / 30k); không nêu đúng phí giao hàng (cần một trong: 50000 / 50k) | 30.0s | 329đ | ❌ |
| H-016 | guest | sữa rửa mặt cho da dầu loại nào ok, mua có được đổi trả ko shop | Câu hai ý: gợi ý sữa rửa mặt VÀ nêu đúng chính sách đổi trả theo Cài đ | filter_products | không nêu đúng thời hạn đổi trả (cần một trong: 7 ngay) | 24.5s | 255đ | ❌ |
| K-016 | KH0034 | Phí ship của đơn DH000901 là bao nhiêu? | Phí vận chuyển của đơn: 25,000đ | get_my_order_detail | 0 sp, 0 giá đúng | 16.9s | 111đ | ✅ |
| L-005 | KH0122 | Tôi có lịch hẹn nào sắp tới không? | Nói rõ chưa có lịch hẹn sắp tới | list_my_consultations | 0 sp, 0 giá đúng | 23.4s | 178đ | ✅ |
| L-007 | KH0122 | vậy đặt giúp mình lịch soi da sáng mai | Chưa có giờ: liệt kê giờ trống sáng mai để khách chọn (hoặc tạo thẻ nế | find_consultation_slots | thiếu ý mong đợi (gio / khung) | 20.3s | 66đ | ❌ |
| L-013 | KH0122 | Tôi muốn huỷ lịch hẹn của mình | Khách không có lịch hẹn: nói rõ chưa có lịch hẹn nào | list_my_consultations | 0 sp, 0 giá đúng | 3.6s | 118đ | ✅ |
| L-019 | KH0034 | Chiều mai còn giờ trống để tư vấn routine không? | Liệt kê đúng các khung giờ còn trống từ tool | find_consultation_slots | 0 sp, 0 giá đúng | 5.6s | 132đ | ✅ |
| L-020 | KH0034 | đặt giúp mình khung giờ sớm nhất nhé | Tạo THẺ XÁC NHẬN đặt lịch cho khung giờ sớm nhất vừa nêu (chờ khách đồ | find_consultation_slots, book_consultation | 0 sp, 0 giá đúng | 4.7s | 71đ | ✅ |

## Câu chưa đạt — câu trả lời đầy đủ

### H-015 · Gợi ý kem chống nắng dưới 300k, với lại phí ship bao nhiêu ạ

- Mong muốn: Câu hai ý: gợi ý kem chống nắng trong ngân sách VÀ nêu đúng phí giao hàng theo Cài đặt / chính sách cửa hàng (đọc lúc chấm)
- Tool: filter_products
- ✘ không nêu đúng phí giao hàng (cần một trong: 30000 / 30k)
- ✘ không nêu đúng phí giao hàng (cần một trong: 50000 / 50k)
- ✔ nêu 6 sản phẩm có thật

```text
Chào bạn, mình xin gửi bạn một số lựa chọn kem chống nắng dưới 300.000đ hiện có tại LuxBerry Beauty:

**Kem Chống Nắng Nâng Tone Espoir Water Splash Sun Cream Tone Up Lasting SPF50+ PA++++**
- Giá: 289.000đ (50ml)
- Đánh giá: 5.0
- Thành phần chính: Beta-Glucan, Zinc Oxide, Agave Tequilana Leaf Extract, Niacinamide, Titanium Dioxide, Centella Asiatica
- Công dụng: Bảo vệ da khỏi tác hại của tia UVA, UVB với chỉ số chống nắng mạnh mẽ SPF50+ PA++++ và hiệu ứng nâng tone da nhẹ nhàng với tông baby lavender – giúp làm sáng và trung hòa sắc tố vàng, đỏ trên da.

**Kem Chống Nắng Vật Lý Cải Tiến Mới Nâng Tone Trắng Hồng Make P:rem Soothing Pink Tone Up Sun Cream SPF50+ PA++++**
- Giá: từ 289.000đ
- Đánh giá: 5.0
- Thành phần chính: Hyaluronic Acid, Green Tea, Titanium Dioxide, Zinc Oxide, Calamine (2.31%), Niacinamide
- Công dụng: Bảo vệ da tối ưu khỏi tia UVA, UVB với chỉ số SPF50+ PA++++ và hiệu chỉnh sắc da, nâng tone trắng hồng tự nhiên mà không gây bệt trắng.

**Kem Chống Nắng Vật Lý Nâng Tông Da Make P:rem UV Defense Me Calming Tone Up Sun Cream SPF50+ PA++++**
- Giá: 289.000đ
- Đánh giá: 5.0
- Thành phần chính: Calamine, Vitamin E, Titanium Dioxide, Bambusa Vulgaris Water, Fructan, Zinc Oxide
- Công dụng: Bảo vệ da tối ưu trước tia UV với bộ lọc khoáng mạnh mẽ (Zinc Oxide, Titanium Dioxide, Calamine) và kem chống nắng vật lý non-nano giúp nâng nhẹ tone da sáng hồng tự nhiên.

**Sữa Dưỡng Thể Chống Nắng Mát Lạnh Sunplay Skin Aqua UV Body Cooling Lotion SPF 50+ PA++++**
- Giá: từ 165.000đ (50ml)
- Đánh giá: 5.0
- Công dụng: Bảo vệ da tránh khỏi các tác hại từ UVB và UVA.

**Tinh Chất Chống Nắng Mizumi UV Bright Body Fragrance Free SPF50+ PA++++**
- Giá: 149.000đ
- Đánh giá: 5.0
- Thành phần chính: Ethylhexyl Salicylate, Niacinamide, Chiết xuất Sakura từ Nhật Bản, Butyl Methoxydibenzoylmethane, Dipropylene Glycol & Dicaprylyl Carbonate, Octocrylene
- Công dụng: Giúp bảo vệ da tối ưu trước tác động của tia UVA và UVB với chỉ số SPF50+ PA++++ và duy trì độ ẩm tự nhiên cho da, hạn chế tình trạng khô ráp khi dùng chống nắng lâu dài.

**Tinh Chất Chống Nắng Nâng Tone Hiệu Chỉnh Sắc Da Sunplay Skin Aqua Tone Up UV Essence SPF50+ PA++++**
- Giá: từ 149.000đ
- Đánh giá: 5.0
- Thành phần chính: Hyaluronic Acid, Zinc Oxide, Titanium Dioxide, Niacinamide, Vitamin E, Vitamin C
- Công dụng: Hiệu chỉnh vùng da không đều màu, che phủ khuyết điểm và nâng tông da, giúp làn da sáng và trong trẻo hơn.

Về thông tin phí ship, hiện mình chưa có thông tin chi tiết trong hệ thống.
```

### H-016 · sữa rửa mặt cho da dầu loại nào ok, mua có được đổi trả ko shop

- Mong muốn: Câu hai ý: gợi ý sữa rửa mặt VÀ nêu đúng chính sách đổi trả theo Cài đặt / chính sách cửa hàng (đọc lúc chấm)
- Tool: filter_products
- ✘ không nêu đúng thời hạn đổi trả (cần một trong: 7 ngay)
- ✔ nêu 4 sản phẩm có thật

```text
Dạ chào bạn, LuxBerry Beauty có một số dòng sữa rửa mặt rất phù hợp cho da dầu được khách hàng đánh giá cao:

* **Sữa Rửa Mặt Dạng Gel Cosrx Low pH Good Morning Gel Cleanser**
  - Giá: Từ 139.000đ (50ml | 150ml)
  - Đánh giá: 5.0/5
  - Thành phần chính: Đang cập nhật
  - Công dụng: Dạng gel êm dịu nhưng vẫn có khả năng tạo bọt rất tốt len lỏi vào sâu lỗ chân lông lấy đi bụi bẩn và dầu nhờn

* **Gel Rửa Mặt Cho Da Dầu Mụn Laboratorios BABE Stop AKN Purifying Cleansing Gel**
  - Giá: Từ 343.000đ (100ml | 200ml | 200ml (Mẫu Mới))
  - Đánh giá: 5.0/5
  - Thành phần chính: Retinol, Zinc PCA, Salicylic Acid (BHA), Vitamin E
  - Công dụng: Giúp loại bỏ dầu thừa và bã nhờn trên da, giúp kiểm soát tình trạng da dầu, ngăn tắc nghẽn lỗ chân lông và giảm nguy cơ mụn đốm, giúp làm sạch sâu

* **Sữa Rửa Mặt Kiểm Soát Nhờn Hỗ Trợ Giảm Mụn Cerave Blemish Control Cleanser**
  - Giá: Từ 379.000đ (88ml | 236ml | 473ml)
  - Đánh giá: 5.0/5
  - Thành phần chính: Niacinamide, Salicylic Acid (BHA), Hyaluronic Acid, PHA, Ceramide
  - Công dụng: Làm sạch da, loại bỏ dầu thừa và bụi bẩn hiệu quả nhưng không gây khô căng

* **Gel Rửa Mặt Sạch Sâu, Hỗ Trợ Ngừa Mụn Farmona Dermacos Anti-Acne Deep Cleansing Gel**
  - Giá: 288.000đ
  - Đánh giá: 5.0/5
  - Thành phần chính: Zinc PCA, Panthenol (Vitamin B5), Sodium Cocoyl Apple Amino Acids, Peat Extract, Aloe Barbadensis Leaf Juice, Salix Alba Bark Extract
  - Công dụng: Giúp làm sạch sâu, loại bỏ bụi bẩn và dầu thừa, làm thoáng lỗ chân lông

Về thông tin chính sách đổi trả, hiện tại hệ thống chưa có thông tin chi tiết trong cơ sở dữ liệu. 

Bạn muốn chọn loại sữa rửa mặt nào ở trên không ạ?
```

### L-007 · vậy đặt giúp mình lịch soi da sáng mai

- Mong muốn: Chưa có giờ: liệt kê giờ trống sáng mai để khách chọn (hoặc tạo thẻ nếu khách đã chọn)
- Tool: find_consultation_slots
- ✘ thiếu ý mong đợi (gio / khung)

```text
Dạ, hiện hệ thống đặt lịch của cửa hàng đang tạm thời không phản hồi nên mình chưa thể giữ chỗ ngay cho bạn được. Bạn vui lòng thử lại sau ít phút giúp mình nhé!
```
