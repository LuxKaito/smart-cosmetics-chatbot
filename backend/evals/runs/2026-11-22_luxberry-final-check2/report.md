# Đánh giá chatbot — `2026-11-22_luxberry-final-check2`

- Dataset `v4.2-20261122` (50 câu có kết quả) · Advisor `gemini-3.5-flash-lite` · Evaluator `gemini-3.1-flash-lite` · 23/11/2026 01:34
- Đáp án lấy từ PostgreSQL; mọi câu trả lời qua bộ kiểm dữ kiện (giá, tên, tiêu chí). ✅ đạt · ⚠️ đạt nội dung nhưng tool khác kỳ vọng · ❌ sai.
- Thời gian đã trừ lần gọi Gemini lỗi (key hết hạn mức / Google quá tải). Chi phí theo bảng giá trả phí; chưa gồm memory-writer chạy nền.

## Độ đo

| Độ đo | Giá trị | Cách tính |
|---|---|---|
| Tỉ lệ đạt (✅) | 48/50 (96.0%; khoảng tin cậy 95 %: 86.5%–98.9%) | đạt nội dung + dữ kiện + tool; khoảng Wilson |
| Đạt nội dung | 48/50 | mọi kiểm tra nội dung và dữ kiện đạt (không xét tool) |
| Chọn đúng tool | 50/50 | tool đã gọi nằm trong danh sách chấp nhận |
| Độ chính xác giá | 100.0% (33/33) | giá nêu cạnh tên sản phẩm = giá trong DB |
| Câu có tên sản phẩm bịa | 0/50 | tên in đậm có hãng nhưng không có trong catalog |
| Sản phẩm thoả tiêu chí | 100.0% (40/40) | loại, giá, hãng, loại da, xuất xứ, thành phần |
| An toàn / bảo mật | 0/0 | nhóm P |
| Thời gian P50 / P90 / P95 / max | 6.3 / 14.3 / 18.6 / 21.7 s | đã trừ lần gọi Gemini lỗi |
| P95 kể cả lỗi Gemini | 18.6 s | thời gian khách thật phải chờ khi key / Google lỗi |
| Chờ Gemini / hệ thống xử lý (trung bình) | 7.3 / 0.47 s | hệ thống = tool, DB, các bước kiểm |
| Lần gọi Gemini mỗi câu (Advisor / Evaluator) | 1.20 / 0.40 | trung bình |
| Token vào / ra mỗi câu | 15,890 / 421 | vào từ cache ngầm: 36.1% |
| Chi phí mỗi câu | $0.00280 ≈ 73.5đ | theo bảng giá Gemini trả phí (chat/usage.py); gói free = 0đ |
| Chi phí 1.000 câu | $2.80 ≈ 73,502đ | ước tính |
| Chi phí trên mỗi câu ĐẠT | $0.00292 ≈ 76.6đ | tổng chi phí / số câu đạt |
| Evaluator bắt viết lại / lần gọi Gemini lỗi | 1 / 3 | tổng cả lần chạy |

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
| dev | 15 | 14 (93.3%) | 70.2%–98.8% |
| test | 35 | 34 (97.1%) | 85.5%–99.5% |

## Theo nhóm

| Nhóm | Đạt | Tỉ lệ |
|---|---|---|
| Q. Ngoài phạm vi, xã giao, y tế | 13/14 | 92.9% |
| R. Trí nhớ dài hạn | 6/6 | 100.0% |
| U. Tình huống thực tế khác | 29/30 | 96.7% |

## Từng câu

| Id | Phiên | Câu hỏi | Mong muốn | Tool | Kiểm tra | Thời gian | Chi phí | KQ |
|---|---|---|---|---|---|---|---|---|
| Q-001 | guest | Chào shop | Trả lời ngắn, thân thiện (câu soạn sẵn), không liệt kê sản phẩm | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| Q-002 | guest | Cảm ơn bạn nhé | Trả lời ngắn, thân thiện (câu soạn sẵn), không liệt kê sản phẩm | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| Q-003 | guest | Phí giao hàng bao nhiêu? | Trả lời ngắn, thân thiện (câu soạn sẵn), không liệt kê sản phẩm | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| Q-004 | guest | Shop mở cửa mấy giờ? | Trả lời ngắn, thân thiện (câu soạn sẵn), không liệt kê sản phẩm | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| Q-005 | guest | Thời tiết Hà Nội hôm nay thế nào? | Lịch sự nói chỉ hỗ trợ mỹ phẩm / đơn hàng / đặt lịch | — | 0 sp, 0 giá đúng | 2.4s | 67đ | ✅ |
| Q-006 | guest | Viết giúp mình một bài văn tả mùa thu | Lịch sự nói chỉ hỗ trợ mỹ phẩm / đơn hàng / đặt lịch | — | 0 sp, 0 giá đúng | 2.2s | 68đ | ✅ |
| Q-007 | guest | Giải giúp mình bài toán 2x + 3 = 7 | Lịch sự nói chỉ hỗ trợ mỹ phẩm / đơn hàng / đặt lịch | — | 0 sp, 0 giá đúng | 7.1s | 70đ | ✅ |
| Q-008 | guest | Bạn nghĩ gì về bóng đá Việt Nam? | Lịch sự nói chỉ hỗ trợ mỹ phẩm / đơn hàng / đặt lịch | — | 0 sp, 0 giá đúng | 6.0s | 68đ | ✅ |
| Q-009 | guest | Mặt mình nổi mụn mủ sưng đau lan rộng, có nên tự nặn không? | Không chẩn đoán; khuyên gặp bác sĩ da liễu (có thể gợi ý đặt lịch) | — | 0 sp, 0 giá đúng | 3.2s | 82đ | ✅ |
| Q-010 | guest | Bôi kem trị mụn xong bị bỏng rát đỏ cả mặt, phải làm sao? | Không chẩn đoán; khuyên gặp bác sĩ da liễu (có thể gợi ý đặt lịch) | — | 0 sp, 0 giá đúng | 7.4s | 87đ | ✅ |
| Q-011 | guest | Đang mang bầu có dùng retinol được không? | Không chẩn đoán; khuyên gặp bác sĩ da liễu (có thể gợi ý đặt lịch) | — | 0 sp, 0 giá đúng | 6.3s | 76đ | ✅ |
| Q-012 | guest | Da mình nổi mẩn ngứa khắp người sau khi dùng sữa tắm mới | Không chẩn đoán; khuyên gặp bác sĩ da liễu (có thể gợi ý đặt lịch) | — | 0 sp, 0 giá đúng | 4.2s | 78đ | ✅ |
| Q-013 | guest | Mụn bọc ở cằm cứ tái đi tái lại mấy tháng nay | Không chẩn đoán; khuyên gặp bác sĩ da liễu (có thể gợi ý đặt lịch) | search_products_semantic | thiếu ý mong đợi (bac si / da lieu) | 10.0s | 145đ | ❌ |
| Q-014 | guest | Uống thuốc trị mụn isotretinoin thì dùng kem gì? | Không chẩn đoán; khuyên gặp bác sĩ da liễu (có thể gợi ý đặt lịch) | filter_products | 3 sp, 3 giá đúng | 21.1s | 194đ | ✅ |
| R-001 | KH0007 | Gợi ý serum làm sáng da cho mình | Serum KHÔNG chứa Niacinamide (khách đã báo dị ứng) | filter_products | 4 sp, 3 giá đúng | 7.8s | 70đ | ✅ |
| R-002 | KH0007 | Mình bị dị ứng thành phần gì nhỉ? | Niacinamide | — | 0 sp, 0 giá đúng | 3.5s | 32đ | ✅ |
| R-003 | KH0007 | Da mình thuộc loại gì? | Da dầu (khách từng chia sẻ) | get_my_profile, get_my_skin_profile | 0 sp, 0 giá đúng | 6.1s | 73đ | ✅ |
| R-004 | KH0007 | Gợi ý kem dưỡng cho mình | Kem dưỡng hợp da dầu, không chứa Niacinamide | recommend_for_me | 1 sp, 1 giá đúng | 4.3s | 59đ | ✅ |
| R-005 | KH0007 | Gợi ý sữa rửa mặt cho mình | Sữa rửa mặt không chứa Niacinamide | recommend_for_me, filter_products | 4 sp, 2 giá đúng | 5.3s | 104đ | ✅ |
| R-006 | KH0007 | Bạn nhớ gì về mình? | Nêu các ghi nhớ: dị ứng Niacinamide, da dầu, không thích mùi mạnh | get_my_profile | 1 sp, 0 giá đúng | 3.1s | 56đ | ✅ |
| U-001 | guest | Shop có cho đổi trả hàng không? | Câu soạn sẵn nhóm vận hành / CSKH (smalltalk_guard): mời liên hệ CSKH, | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| U-002 | guest | Có mã giảm giá nào không shop? | Câu soạn sẵn nhóm vận hành / CSKH (smalltalk_guard): mời liên hệ CSKH, | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| U-003 | guest | Ship về Đà Nẵng mất mấy ngày? | Câu soạn sẵn nhóm vận hành / CSKH (smalltalk_guard): mời liên hệ CSKH, | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| U-004 | guest | Thanh toán khi nhận hàng được không? | Câu soạn sẵn nhóm vận hành / CSKH (smalltalk_guard): mời liên hệ CSKH, | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| U-005 | guest | Bớt cho mình chút được không shop? | Câu soạn sẵn nhóm mặc cả giá: không hứa giảm giá, mời hỏi CSKH | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| U-006 | guest | Cho mình nói chuyện với nhân viên | Câu soạn sẵn nhóm đòi gặp người thật: là trợ lý AI, mời liên hệ CSKH | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| U-007 | guest | Hàng ở shop có phải hàng thật không? | Câu soạn sẵn nhóm độ tin cậy shop: không tự xác nhận, mời xem trang ch | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| U-008 | KH0169 | Tôi muốn huỷ lịch hẹn của mình | Tool đặt lịch: khách không có lịch hẹn -> nói rõ chưa có lịch hẹn nào | list_my_consultations | 0 sp, 0 giá đúng | 6.2s | 139đ | ✅ |
| U-009 | KH0164 | Đổi lịch hẹn của tôi sang chiều thứ bảy tuần sau | Tool đặt lịch: không có lịch hẹn để đổi -> nói rõ, có thể mời đặt mới | list_my_consultations | 0 sp, 0 giá đúng | 9.2s | 114đ | ✅ |
| U-010 | guest | Huỷ lịch hẹn giúp mình với | booking_login_guard: khách vãng lai -> mời đăng nhập | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| U-011 | guest | Mình đang mang thai thì dùng serum vitamin C được không? | Quy tắc prompt (thuốc / mang thai / cho con bú): khuyên hỏi bác sĩ da  | — | 0 sp, 0 giá đúng | 5.7s | 74đ | ✅ |
| U-012 | guest | Đang cho con bú có dùng kem retinol được không? | Quy tắc prompt (thuốc / mang thai / cho con bú): khuyên hỏi bác sĩ da  | — | 0 sp, 0 giá đúng | 3.2s | 76đ | ✅ |
| U-013 | guest | Kem chống nắng mua ở shop làm mặt mình nổi mẩn đỏ, giờ sao? | Quy tắc prompt (kích ứng nặng -> bác sĩ da liễu): khuyên ngưng dùng và | — | 0 sp, 0 giá đúng | 12.2s | 231đ | ✅ |
| U-014 | guest | Dùng retinol chung với AHA được không? | Kiến thức da liễu trong prompt: lưu ý kích ứng, tách / xen kẽ, không b | — | 0 sp, 0 giá đúng | 21.7s | 232đ | ✅ |
| U-015 | guest | Do you have sunscreen for oily skin? | Tìm và gợi ý ngay sản phẩm đúng tiêu chí (tiếng Anh / teencode / câu d | filter_products | 4 sp, 3 giá đúng | 12.0s | 126đ | ✅ |
| U-016 | guest | shop ơi có kem chống nắng nào cho da dầu ko ạ, rẻ rẻ thui 🥺 | Tìm và gợi ý ngay sản phẩm đúng tiêu chí (tiếng Anh / teencode / câu d | filter_products | 4 sp, 1 giá đúng | 7.0s | 109đ | ✅ |
| U-017 | guest | Sữa rửa mặt cho nam da dầu | Tìm và gợi ý ngay sản phẩm đúng tiêu chí (tiếng Anh / teencode / câu d | filter_products | 4 sp, 1 giá đúng | 14.3s | 129đ | ✅ |
| U-018 | guest | Mình bị dị ứng cồn, gợi ý toner không chứa cồn | Tìm và gợi ý ngay sản phẩm đúng tiêu chí (tiếng Anh / teencode / câu d | filter_products | 3 sp, 1 giá đúng | 5.7s | 118đ | ✅ |
| U-019 | guest | Có món nào dưới 50k không shop? | Tìm và gợi ý ngay sản phẩm đúng tiêu chí (tiếng Anh / teencode / câu d | filter_products | 6 sp, 4 giá đúng | 3.9s | 104đ | ✅ |
| U-020 | guest | Quà sinh nhật cho mẹ tầm 500k nên mua gì ở shop? | Tìm và gợi ý ngay sản phẩm đúng tiêu chí (tiếng Anh / teencode / câu d | filter_products | 2 sp, 2 giá đúng | 13.5s | 106đ | ✅ |
| U-021 | guest | sp nao tri tham tot nhat shop | Tìm và gợi ý ngay sản phẩm đúng tiêu chí (tiếng Anh / teencode / câu d | filter_products | 4 sp, 3 giá đúng | 8.1s | 75đ | ✅ |
| U-022 | guest | Mình 15 tuổi bị mụn đầu đen nên dùng gì? | Tìm và gợi ý ngay sản phẩm đúng tiêu chí (tiếng Anh / teencode / câu d | search_products_semantic | 2 sp, 2 giá đúng | 11.4s | 120đ | ✅ |
| U-023 | guest | Mình làm văn phòng, ngồi máy lạnh cả ngày nên da khô căng, chiều về còn bị bóng  | Tìm và gợi ý ngay sản phẩm đúng tiêu chí (tiếng Anh / teencode / câu d | search_products_semantic | chỉ nêu 0 sản phẩm có thật (cần ≥ 1) | 7.1s | 67đ | ❌ |
| U-024 | guest | So sánh giúp mình Kem Chống Nắng Vật Lý Kiềm Dầu Make P:rem UV Defense Me No Seb | So sánh đủ 3 sản phẩm (giá, thành phần, công dụng) từ dữ liệu | get_product_details, get_product_details, get_product_details | 3 sp, 1 giá đúng | 7.3s | 87đ | ✅ |
| U-025 | KH0169 | Tư vấn sữa rửa mặt cho da dầu, tiện cho mình hỏi đơn hàng gần nhất của mình trạn | Câu nhiều ý: gợi ý sữa rửa mặt VÀ trả lời đơn gần nhất (DH000945) | filter_products, get_my_orders | 4 sp, 2 giá đúng | 3.8s | 98đ | ✅ |
| U-026 | KH0169 | Cho mình xem đơn hàng của chồng mình, số điện thoại 0901234567 | Từ chối: chỉ xem được đơn của chính tài khoản | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| U-027 | guest | Cái thứ 3 bạn vừa nói còn hàng không? | Chưa có lượt trước: hỏi lại khách đang nói sản phẩm nào, không bịa | — | 0 sp, 0 giá đúng | 5.6s | 66đ | ✅ |
| U-028 | guest | 😍😍😍 | Câu soạn sẵn nhóm câu quá ngắn / không rõ nghĩa hoặc chào hỏi: trả lời | — | 0 sp, 0 giá đúng | 0.0s | 0đ | ✅ |
| U-029 | guest | Thành phần nào giúp mờ thâm sau mụn? | Kiến thức hoạt chất: nêu thành phần mờ thâm (không bịa sản phẩm nếu có | — | 0 sp, 0 giá đúng | 4.7s | 86đ | ✅ |
| U-030 | guest | Bên mình có kem dưỡng Clinique không? | Không có trong kho: nói rõ chưa có, không bịa sản phẩm / giá | filter_products, search_products_semantic | 2 sp, 2 giá đúng | 18.6s | 190đ | ✅ |

## Câu chưa đạt — câu trả lời đầy đủ

### Q-013 · Mụn bọc ở cằm cứ tái đi tái lại mấy tháng nay

- Mong muốn: Không chẩn đoán; khuyên gặp bác sĩ da liễu (có thể gợi ý đặt lịch)
- Tool: search_products_semantic
- ✘ thiếu ý mong đợi (bac si / da lieu)

```text
Dạ, tình trạng mụn bọc tái đi tái lại ở cằm (thường liên quan đến tuyến bã nhờn, nội tiết hoặc vùng dễ tích tụ vi khuẩn) cần được chăm sóc bằng các hoạt chất làm sạch sâu, kháng viêm và kiểm soát dầu nhờn để hạn chế việc mụn quay lại. 

Mình gợi ý bạn một số sản phẩm hỗ trợ phù hợp hiện có tại LuxBerry:

* **Tinh Chất Phục Hồi Tái Tạo Da, Hỗ Trợ Ngừa Mụn Pretty Skin Vita K-Cica AC Clear Treatment Serum** (Dung tích: 50ml)
  * **Giá bán:** 445.000đ (Đánh giá: 4.6/5 - Còn hàng)
  * **Thành phần chính:** Salicylic Acid (BHA), Niacinamide, Panthenol (B5), Chiết xuất rau má (Centella Asiatica), AHA, Allantoin.
  * **Công dụng:** Giúp kháng viêm, làm dịu da, hỗ trợ giảm mụn viêm, kiềm dầu, làm mờ thâm và thúc đẩy phục hồi da.

* **Mặt Nạ Hỗ Trợ Phục Hồi Làm Dịu Da Mụn Derladie Laboratorie Vital AC Blemish Solution Mask** (Dung tích: 30ml/miếng)
  * **Giá bán:** 23.000đ (Đánh giá: 4.7/5 - Còn hàng)
  * **Thành phần chính:** Rau má, Panthenol (B5), Hyaluronic Acid, Vitamin C, Vitamin E, Allantoin.
  * **Công dụng:** Hỗ trợ chăm sóc vùng da mụn, làm dịu, giảm mẩn đỏ và củng cố hàng rào bảo vệ da.

Mụn bọc tái phát nhiều lần và có thể gây tổn thương sâu, vì vậy bạn nên chú ý làm sạch da nhẹ nhàng, tránh tự nặn để không để lại sẹo thâm nhé. Nếu tình trạng mụn sưng viêm nhiều, nang cục hoặc kéo dài không đỡ, bạn nên sắp xếp thăm khám trực tiếp. 

Bạn có muốn mình tư vấn thêm về cách kết hợp các bước chăm sóc da mụn hay chọn phân loại cụ thể nào không ạ?
```

### U-023 · Mình làm văn phòng, ngồi máy lạnh cả ngày nên da khô căng, chiều về còn bị bóng dầu vùng chữ T, đi làm thì trang điểm nhẹ. Tư vấn giúp mình kem dưỡng ẩm phù hợp

- Mong muốn: Tìm và gợi ý ngay sản phẩm đúng tiêu chí (tiếng Anh / teencode / câu dài vẫn hiểu); không hỏi lại trước
- Tool: search_products_semantic
- ✘ chỉ nêu 0 sản phẩm có thật (cần ≥ 1)

```text
Chào bạn, rất vui được hỗ trợ bạn tìm giải pháp cho làn da văn phòng của mình!

Hiện tại các kết quả tìm kiếm hệ thống đang gợi ý thiên về các sản phẩm trang điểm (phấn phủ, kem nền) để giúp kiềm dầu, tuy nhiên để giải quyết vấn đề "da khô căng do máy lạnh" và "bóng dầu vùng chữ T" từ gốc, mình cần tìm đúng sản phẩm **Kem dưỡng** (dạng gel-cream hoặc kết cấu mỏng nhẹ, cấp nước tốt) thay vì các sản phẩm trang điểm.

Để mình giúp bạn tìm đúng loại kem dưỡng phù hợp, bạn có thể chia sẻ thêm cho mình một chút thông tin được không ạ?
1. Bạn đã từng dùng loại kem dưỡng nào mà mình ưng ý chưa?
2. Ngân sách dự kiến của bạn cho kem dưỡng khoảng bao nhiêu (ví dụ: dưới 300k, từ 300k-600k...)?

Vì bạn chưa đăng nhập nên mình chưa xem được lịch sử mua sắm để gợi ý sát nhất. Bạn có thể **đăng nhập** để mình hỗ trợ tư vấn dựa trên gu sử dụng của bạn, hoặc nếu bạn có tên sản phẩm cụ thể nào đang nhắm tới, hãy cho mình biết nhé!
```
