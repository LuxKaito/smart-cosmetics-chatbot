# Kế hoạch: nhận ảnh da mọi góc (thẳng, nghiêng, cận), khoanh vùng mụn / thâm đỏ / thâm đen, chặn ảnh không liên quan

Ngày 19/11/2026. Yêu cầu của chủ dự án:
1. Chat: chọn ảnh xong phải HIỆN ẢNH TRƯỚC, bấm gửi mới phân tích; biết ảnh nào để bỏ ảnh gửi nhầm.
2. Ảnh không liên quan -> nói nhẹ nhàng là không liên quan; ảnh nhạy cảm -> dừng hẳn, trả lời đúng văn phong cửa hàng mỹ phẩm.
3. Nhận MỌI ảnh da: thẳng, nghiêng trái / phải, ảnh chụp cận má (ảnh của chủ dự án bị báo "không thấy khuôn mặt").
4. Thấy được và KHOANH VÙNG: nốt mụn, vết thâm đỏ, vết thâm đen.

## Tham khảo

- Perfect Corp (YouCam): phủ lớp đánh dấu lên chính khuôn mặt cho từng vấn đề (mụn, đốm, đỏ…), có mã màu theo mức; nói rõ
  không phải chẩn đoán. https://www.perfectcorp.com/business/products/ai-skin-analysis
- Haut.ai Acne Pro: thâm sau mụn (PIH) trả về theo từng vùng (trán, mũi, cằm, hai má) dạng phần nghìn diện tích + mặt nạ đa
  giác; ảnh lẻ chỉ có mặt nạ chính diện, bộ 3 ảnh có thêm trái / phải.
  https://docs.saas.haut.ai/haut.ai/developers/developer-guide/api-for-acne-pro-application/acne-algorithm/post-inflammatory-hyperpigmentation
- Đo đỏ / sắc tố từ ảnh: chỉ số đỏ (erythema) dựa trên tỉ lệ kênh đỏ / xanh lục vì sắc tố ít ảnh hưởng hai kênh này; chỉ số
  melanin cho vùng sậm màu; trên camera điện thoại thường chưa có kiểm chứng chuẩn cho thâm sau mụn (PMC8168963; Cugmas et al.
  Sensors 2021). => phép đo thâm là THỬ NGHIỆM, phải ghi rõ.
- Lọc ảnh nhạy cảm chạy tại máy chủ, không gửi ảnh ra ngoài: Falconsai/nsfw_image_detection (ViT, Apache-2.0)
  https://huggingface.co/Falconsai/nsfw_image_detection ; nsfwjs (MIT, chạy trong trình duyệt nhưng khách có thể bỏ qua).
- Dữ liệu ACNE04 mà mô hình mụn đã học là ẢNH NGHIÊNG 3/4 / CHỤP CẬN chất lượng cao: ảnh cận của khách chính là loại ảnh mô
  hình làm tốt nhất; hiện hệ thống từ chối chỉ vì bắt buộc phải thấy đủ khuôn mặt (478 điểm mốc).

## Thiết kế

### 1. Chọn ảnh trong chat (giao diện)
- Ảnh vừa chọn hiện thành hàng ảnh nhỏ phía trên ô nhập, mỗi ảnh có nhãn do trình duyệt nhận ra ngay: "Thẳng", "Nghiêng trái",
  "Nghiêng phải", "Ảnh cận da", hoặc "Không phải ảnh da" (mờ đi); nút x để bỏ ảnh gửi nhầm; tối đa 3 ảnh.
- Bấm gửi (hoặc Enter) mới phân tích; có thể gõ kèm một câu ("má trái mình hay nổi mụn").

### 2. Cổng kiểm tra ảnh tại máy chủ (quyết định cuối cùng, theo thứ tự)
1. Đọc ảnh, kích thước tối thiểu, độ sáng, độ nét (như hiện tại).
2. **Ảnh nhạy cảm**: mô hình phân loại chạy tại máy chủ (ONNX, không gửi ảnh ra ngoài). Dính -> `422 UNSAFE_IMAGE`, KHÔNG
   lưu ảnh, thẻ chat dừng với câu: "Mình chỉ hỗ trợ phân tích ảnh da mặt để tư vấn chăm sóc da thôi nha. Bạn gửi giúp mình ảnh
   mặt mộc, đủ sáng nhé."
3. **Loại ảnh**: có khuôn mặt (điểm mốc hợp lệ) -> thẳng / nghiêng trái / nghiêng phải theo góc quay; không có khuôn mặt nhưng
   da chiếm phần lớn ảnh (lọc màu da) -> "ảnh cận da"; còn lại -> `422 NOT_SKIN`: "Ảnh này chưa phải ảnh da mặt nên mình chưa
   phân tích được. Bạn gửi ảnh chụp gần khuôn mặt (thẳng, nghiêng hoặc cận vùng da) nhé."
4. Một lần phân tích nhận 1–3 ảnh với mọi tổ hợp; KHÔNG còn bắt buộc phải có ảnh thẳng.

### 3. Phân tích theo loại ảnh
| Loại | Mụn | Thâm đỏ / thâm đen | Đỏ lan, nếp nhăn, dầu |
|---|---|---|---|
| Thẳng | như hiện tại, theo 5 vùng | theo 5 vùng | có |
| Nghiêng | theo vùng nhìn thấy rõ | theo vùng | không |
| Cận da | cả ảnh (đúng loại ảnh ACNE04) | cả ảnh | không |
- Mức mụn chung: ảnh có nhiều nốt nhất (ngưỡng 13 / 48 / 102 khớp trên số nốt của MỘT ảnh ACNE04).
- Không có ảnh thẳng: loại da lấy từ ba câu trả lời; kết quả ghi rõ "chưa có ảnh thẳng nên chưa đo đỏ lan / nếp nhăn".

### 4. Phép đo vết thâm (mới, THỬ NGHIỆM, `skin/marks.py`)
- Trong vùng da (thu hẹp mép, bỏ ô mụn đã tìm, bỏ lông mày / tóc / môi theo mặt nạ):
  - **Thâm đỏ**: chỉ số đỏ (a* CIELAB, tương đương tỉ lệ đỏ / xanh lục) cao hơn da nền xung quanh (trung vị cục bộ) quá ngưỡng.
  - **Thâm đen**: sáng L* thấp hơn da nền quá ngưỡng, không đỏ hơn (sắc tố nâu).
  - Đốm có kích thước trong khoảng hợp lý theo bề rộng da trong ảnh, tương đối tròn; trả về ô bao từng đốm + số đếm + mức.
- Hiệu chỉnh: ngưỡng và mức (ít / vừa / nhiều) theo phân bố trên ảnh mặt thật FFHQ (như phép đo đỏ hiện có), kiểm tra bằng
  mắt trên ~20 ảnh ACNE04 có thâm; con số ghi trong `ml/skin/README.md`. Kết quả ghi "thử nghiệm", không đưa vào loại da;
  có vấn đề thâm thì routine thêm hoạt chất làm mờ thâm (chỉ những công dụng / thành phần có thật trong đồ thị).

### 5. Khoanh vùng trên ảnh (giao diện)
- Mỗi ảnh hiện cùng lớp đánh dấu: mụn = vòng hồng đậm, thâm đỏ = vòng đỏ nét đứt, thâm đen = vòng nâu nét đứt; chú thích màu
  + công tắc bật / tắt từng loại; bấm vào ảnh nhỏ để xem lớn. Có ở thẻ chat, trang kết quả.
- Trang kết quả: thêm ô "Thâm đỏ", "Thâm đen" (nhãn "Thử nghiệm"); ảnh các góc / ảnh cận đều xem được với khoanh vùng.

### 6. Trang Phân tích da
- "Tải ảnh lên" nhận 1–3 ảnh mọi loại như chat (cùng thành phần chọn ảnh có xem trước). Quét bằng camera giữ nguyên.

## Việc cần làm
1. Backend: cổng ảnh (nhạy cảm, loại ảnh), API nhận ảnh không có điểm mốc, phân tích ảnh nghiêng / cận độc lập, `marks.py`,
   lưu ảnh theo loại (`close-1`..), kết luận khi không có ảnh thẳng, routine cho thâm; migration nếu cần; test.
2. ML: tải + xuất ONNX mô hình lọc ảnh nhạy cảm (`chatbot skin-models`), đo nhanh trên vài ảnh; hiệu chỉnh ngưỡng thâm trên
   FFHQ + xem ACNE04; ghi số liệu.
3. Frontend: hàng ảnh xem trước trong ô chat, nhận diện loại ảnh tại máy, thẻ chat dừng đúng câu khi ảnh nhạy cảm / không
   liên quan, lớp khoanh vùng + chú thích, ô thâm ở trang kết quả, tải 1–3 ảnh ở trang Phân tích da.
4. Prompt: AI nhận xét được cả thâm (ghi thử nghiệm) và trường hợp không có ảnh thẳng.
5. Kiểm thử: pytest, tsc / eslint / node --test; trình duyệt: ảnh cận ACNE04, ảnh FFHQ thẳng, ảnh không phải da (ảnh sản phẩm),
   ảnh nhạy cảm KHÔNG dùng ảnh thật — kiểm bằng test đơn vị với mô hình giả + một ảnh an toàn; dọn dữ liệu thử.
6. Tài liệu, dọn code thừa, comment chỉ giải thích code.

## Rủi ro
- Mô hình lọc ảnh nhạy cảm ~330 MB, chạy CPU ~0,3 giây / ảnh: image API to hơn.
- Phép đo thâm không có dữ liệu nhãn: có thể báo nhầm nốt ruồi, tàn nhang, bóng tối; ghi rõ "thử nghiệm", không dùng để xếp
  loại da.
- Ảnh cận không có điểm mốc nên không biết là vùng nào trên mặt: kết quả ghi "ảnh cận" thay vì tên vùng.
