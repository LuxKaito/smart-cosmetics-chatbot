# Kế hoạch: chụp / gửi ảnh sản phẩm trong khung chat để tìm đúng sản phẩm của cửa hàng

Ngày 20/11/2026. Mục tiêu: trong khung chat, khách **chụp ảnh** (camera của thiết bị) hoặc **gửi ảnh** một sản phẩm (ví dụ chai sữa
rửa mặt) và hỏi "shop có sản phẩm này không" → chatbot tìm ra đúng sản phẩm trong kho LuxBerry (2.288 sản phẩm Lâm Thảo), báo
giá, còn hàng, biến thể; không có thì nói rõ và gợi ý sản phẩm gần giống.

## 1. Cách làm (theo cách các sàn và hãng làm "tìm bằng hình ảnh")

**Tìm theo độ giống hình ảnh (image embedding + tìm láng giềng gần nhất)**, chạy ngay trên máy chủ của cửa hàng:
- Mỗi ảnh sản phẩm trong kho (ảnh chính + ảnh biến thể, ~7.500 ảnh) được mô hình CLIP biến thành một vector 512 chiều.
- Ảnh khách chụp cũng được biến thành vector; so độ giống (cosine) với cả kho, lấy 5 sản phẩm gần nhất.
- Điểm giống cao hơn ngưỡng (chọn bằng đo đạc, mục 4) → "tìm thấy"; thấp hơn → "chưa thấy đúng sản phẩm này, đây là sản
  phẩm gần giống".
- **Ảnh không gửi cho Gemini hay dịch vụ ngoài** (giữ đúng quy tắc hiện tại: Gemini không nhìn ảnh). Trợ lý chỉ nhận TÊN sản
  phẩm đã khớp rồi dùng các công cụ sẵn có để trả lời giá, tồn kho, thành phần.
- Mô hình: `clip-ViT-B-32` qua `sentence-transformers` (thư viện đã có trong backend, giấy phép MIT). Chạy CPU ~0,1 giây / ảnh.

## 2. Ảnh nào là ảnh da, ảnh nào là ảnh sản phẩm

Khung chat hiện coi mọi ảnh là ảnh da. Thêm bước phân loại trên máy chủ bằng chính CLIP (so ảnh với các câu mô tả "ảnh chụp
một sản phẩm mỹ phẩm" / "ảnh chụp da mặt / khuôn mặt"):
- Ảnh có khuôn mặt (điểm mốc) → phân tích da như hiện tại.
- Ảnh còn lại: CLIP nghiêng về sản phẩm → tìm sản phẩm; nghiêng về da → phân tích da (ảnh cận da).
- Một lần gửi có cả hai loại → hai thẻ riêng.
- Nhãn trên khay xem trước: thêm "Sản phẩm" bên cạnh "Nhìn thẳng / Nghiêng / Cận da".

## 3. Giao diện

- Nút **camera** cạnh nút ảnh trong ô chat:
  - Điện thoại / máy tính bảng: mở thẳng camera sau của máy (`capture`), chụp xong ảnh vào khay xem trước.
  - Máy tính: cửa sổ xem camera trực tiếp + nút **Chụp**, đổi camera trước / sau nếu máy có.
- Thẻ **"Tìm sản phẩm từ ảnh"** trong chat: ảnh khách gửi + sản phẩm khớp nhất (ảnh, tên, giá, còn hàng, nút xem / thêm) +
  "Sản phẩm gần giống" (tối đa 4). Không chắc thì ghi rõ "Chưa tìm thấy đúng sản phẩm này tại LuxBerry".
- Thẻ gửi cho trợ lý câu "Mình vừa gửi ảnh sản phẩm, khớp nhất là <tên sản phẩm>…" để trợ lý trả lời tiếp (giá, biến thể,
  cách dùng, có hợp da khách không). Mở lại hội thoại thì thẻ được dựng lại (cùng cách thẻ phân tích da).

## 4. Đo độ chính xác trước khi đưa lên

- **Tập thử tự tạo:** với các sản phẩm có từ 2 ảnh trở lên, dùng một ảnh làm "ảnh khách chụp" (cắt lệch, xoay, đổi sáng, làm mờ,
  thêm nền) và tìm trong kho các ảnh còn lại → tỉ lệ đúng ở vị trí 1 và trong 5 kết quả đầu.
- **Ảnh chụp thật:** bạn chụp 10–20 sản phẩm thật có trong kho (ở cửa hàng hoặc ở nhà) để đo lần cuối.
- Ngưỡng "tìm thấy" chọn để ít báo nhầm (thà nói "gần giống" còn hơn nói nhầm là đúng sản phẩm).
- Giới hạn biết trước: các biến thể cùng bao bì chỉ khác màu son / số tông rất khó phân biệt bằng ảnh → khi đó báo đúng sản
  phẩm và hỏi khách màu nào.

## 5. Việc cần làm

1. Lệnh `chatbot build-image-index`: tải ảnh kho (lưu đệm), tính vector, lưu tệp chỉ mục; chạy lại khi đổi dữ liệu.
2. API `POST /products/search-by-image` (ảnh → 5 sản phẩm + điểm) và phân loại ảnh da / sản phẩm.
3. Khung chat: nút camera, nhãn "Sản phẩm" trên khay, thẻ kết quả, gửi câu cho trợ lý, dựng lại khi mở hội thoại.
4. Đo theo mục 4, chọn ngưỡng; test tự động (API + giao diện); cập nhật tài liệu.

## 6. Kết quả đo và thay đổi so với kế hoạch (20/11/2026)

Đo bằng `ml/vision/eval_image_search.py` (chi tiết trong `docs/api.md`, mục "Photos in the chat"):
- **CLIP không dùng được để tìm**: ảnh bao bì biến đổi kiểu ảnh chụp chỉ ra đúng sản phẩm ở vị trí 1 khoảng 15 %. Đổi sang
  **DINOv2-small** (mô hình học đặc trưng hình ảnh, mạnh hơn khi nhận ra đúng một món đồ): 62 % ở vị trí 1, 79 % trong 5 kết quả
  đầu trên ảnh tổng hợp; trên ảnh Hasaki (nguồn khác, 38 sản phẩm): 47 % / 63 %. CLIP vẫn dùng để phân biệt ảnh sản phẩm / ảnh da.
- **1.300 ảnh của kho là ảnh dùng chung** cho nhiều sản phẩm (banner, ảnh thương hiệu) và làm kết quả nhầm sang sản phẩm khác:
  bỏ khỏi chỉ mục, trừ ảnh chính của sản phẩm không còn ảnh riêng nào (130 sản phẩm anh em dùng chung ảnh bao bì) — đủ
  2.288 / 2.288 sản phẩm tìm được.
- **Không có ngưỡng "tìm thấy" nào dùng được**: trên ảnh Hasaki, kể cả độ giống >= 0,9 cũng chỉ đúng sản phẩm 21 %, sai sản phẩm
  18 %, và 6 % sản phẩm cửa hàng không bán bị báo là có. Vì vậy bỏ kết luận tự động: thẻ hiện 5 sản phẩm giống nhất, khách bấm
  **Đúng sản phẩm này** (trợ lý trả lời "Dạ có ạ, LuxBerry đang có…") hoặc **Không có sản phẩm của mình** (trợ lý không khẳng
  định cửa hàng không bán, mời gõ tên để tra theo tên và gợi ý 2–3 sản phẩm cùng công dụng).
- Thẻ tìm sản phẩm không được dựng lại khi mở lại hội thoại (ảnh sản phẩm không lưu); câu trả lời của trợ lý và thẻ sản phẩm
  trong câu trả lời vẫn còn.
- Chưa đo bằng ảnh chụp thật của sản phẩm (mục 4): cần 10–20 ảnh chụp thật để có con số cuối.

