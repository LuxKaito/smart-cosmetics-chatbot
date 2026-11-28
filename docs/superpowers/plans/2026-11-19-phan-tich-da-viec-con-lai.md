# Phân tích da — các việc còn lại (19/11/2026)

Nối tiếp `2026-11-18-phan-tich-da-v2.md`. Trạng thái trước khi làm: mụn, nếp nhăn, độ đỏ, quét ba góc (kiểu A), khách vãng lai,
luôn lưu ảnh, lời giải thích của Gemini đã chạy trên hệ thống; 535 test backend qua. Tài liệu này chỉ gồm những việc ĐÃ CHỐT
trong kế hoạch 18/11 mà chưa làm, cộng các rủi ro đã ghi nhận khi thử.

## Phạm vi

| # | Việc | Vì sao | Cách kiểm tra xong |
|---|---|---|---|
| A | Routine tránh thành phần khách đã báo dị ứng | mục 4 kế hoạch 18/11; chatbot đã nhớ dị ứng (`UserFact kind=allergy`) nhưng routine phân tích da chưa dùng | test tích hợp: khách có ghi nhớ dị ứng Niacinamide -> không sản phẩm nào trong routine chứa Niacinamide, có dòng lưu ý nêu rõ đã tránh gì |
| B | Chatbot gọi đúng tên "Phân tích da", vẫn hiểu "soi da" | tên mới chỉ mới đổi trên giao diện; con số 200/200 của bộ câu hỏi là của bản trước | chạy lại nhóm câu hỏi phân tích da của bộ 200 câu bằng Gemini thật; báo số thật |
| C | Quét qua QR xong, điện thoại cũng hiện kết quả | đã chốt "kết quả trên cả hai máy" | test API + thử trình duyệt: điện thoại hiện loại da, vấn đề, routine sau khi máy tính trả lời câu hỏi |
| D | Thư viện ảnh ba góc trong Hành trình da | mục 4.3 kế hoạch 18/11 | thử trình duyệt: mỗi lần phân tích hiện đủ ảnh đã lưu |
| E | Nhận xét tiến triển ở Hành trình da (Gemini viết từ số liệu) | mục 4.6 kế hoạch 18/11 | test đơn vị (không gọi Gemini) + một lần gọi thật; lỗi thì dùng câu mẫu |
| F | Chặn khung hình mờ ngay trên máy khi quét | hiện ảnh mờ chỉ bị từ chối sau khi quét xong cả ba góc | test đơn vị phép đo độ nét; thử trình duyệt vẫn quét được |
| G | Dựng lại, thử toàn bộ, cập nhật tài liệu + PDF, thêm ảnh chụp màn hình phần Phân tích da | bản sửa "dọn thư mục rỗng" chưa lên; hướng dẫn chưa có ảnh của phần này | bộ test đầy đủ qua; các kịch bản trình duyệt qua trên container |

Ngoài phạm vi (đang chờ chủ dự án hoặc việc khác): video hướng dẫn (chờ duyệt kịch bản), phân loại loại nốt mụn (chờ quyết
định), dữ liệu Roboflow (đang kiểm tra), thử trên điện thoại thật (chỉ chủ dự án làm được).

## Thiết kế

### A. Dị ứng
- Nguồn: `(:Customer)-[:HAS_EPISODE]->(:Episode)-[:MENTIONS]->(f:UserFact {kind:'allergy'})-[:ABOUT]->(:Ingredient)`, còn hiệu lực
  (`valid_to IS NULL`). Chỉ lấy đích là `Ingredient` (dị ứng ghi về một sản phẩm / thương hiệu không suy ra được thành phần).
- `store.finalize_analysis`: khách đã đăng nhập -> đọc danh sách -> `build_skin_routine(..., avoid_ingredients=[...])`: thêm vào
  `avoid` của MỌI bước (kể cả bước rửa trôi), bỏ khỏi danh sách hoạt chất ưu tiên. Khách vãng lai: không có ghi nhớ.
- Kết quả: `routine.avoided = [...]` + một dòng trong `routine.notes`: "Đã bỏ qua sản phẩm có X vì bạn từng báo dị ứng."
- Không tìm ra sản phẩm cho một bước sau khi tránh -> bước đó bị bỏ (như hành vi hiện tại khi không có ứng viên), không nới điều kiện.
- Giới hạn ghi rõ: chỉ tránh được thành phần có trong bảng thành phần đã biết của sản phẩm.

### B. Chatbot
- `agent/prompts.py`, `agent/tools/skin.py`: nhãn link và lời mời đổi thành "Phân tích da bằng AI"; giữ nguyên các cách nói của
  khách ("soi da", "phân tích da", "da tôi thế nào"). Đặt lịch tại cửa hàng vẫn là "soi da 1:1".
- Chạy lại các câu của nhóm phân tích da trong `evals/datasets/questions_200.py` (tham số `--only`), ghi kết quả vào tài liệu.

### C. Kết quả trên điện thoại
- `GET /skin/sessions/{token}/result` (không cần JWT; token phiên là quyền đọc, chỉ khi phiên đã `analyzed`): trả
  `{status: "draft" | "final", display_type, concerns: [{label, level, where}], text, routine: [{part, title, product}]}`.
  KHÔNG trả ảnh, mã khách hay mã phân tích. Hết hạn phiên -> 410.
- Khi phiên chuyển `analyzed`: kéo dài thời gian sống của phiên lên 30 phút để điện thoại kịp nhận kết quả.
- Trang điện thoại: sau "Đã quét xong" hỏi lại mỗi 3 giây (tối đa 30 phút); bản nháp -> "Trả lời ba câu hỏi trên máy tính";
  hoàn tất -> thẻ kết quả gọn.

### D. Thư viện ảnh
- `GET /skin/analyses` đã trả `photos` cho từng lần. Hành trình da thêm mục "Ảnh đã lưu": mỗi lần một hàng (ngày + 1–3 ảnh),
  bấm vào mở trang kết quả. Ảnh tải qua proxy có xác thực như hiện nay, `loading="lazy"`.

### E. Nhận xét tiến triển
- `skin/progress.py`: `facts` = danh sách các lần (ngày, loại da, mức mụn, các vấn đề + mức) cũ -> mới; câu mẫu tất định so lần
  đầu với lần gần nhất; Gemini viết 2–4 câu từ `facts` với cùng cơ chế `explain` (hạn chờ chung, lỗi thì dùng câu mẫu).
- `GET /skin/analyses/progress` -> `{text, source: "gemini" | "template"}`; cần >= 2 lần hoàn tất, nếu không trả `text: null`.
  Lưu đệm trong Redis theo (chủ thể, mã lần gần nhất) 24 giờ để mỗi lần mở trang không gọi Gemini lại.
- Hành trình da hiện đoạn này phía trên biểu đồ.

### F. Độ nét
- `lib/skin/scan.ts`: `laplacianVariance(gray, w, h)` — cùng công thức với `quality.laplacian_variance` của backend, đo trên
  khung mặt thu về bề rộng 512 px. Khung hình dưới ngưỡng 30 (máy chủ: 25) không được nhận; gợi ý "Giữ máy yên hơn một chút".

### G. Hoàn tất
- Dựng lại API + web; chạy bộ test backend đầy đủ, test frontend, các kịch bản trình duyệt (quét QR + kết quả trên điện thoại,
  quét trên máy, tải ảnh, khách vãng lai -> đăng nhập, Hành trình da).
- Cập nhật `docs/api.md`, mục 5.7 tài liệu công nghệ, mục 7 hướng dẫn sử dụng (thêm ảnh màn hình quét và trang kết quả), dựng PDF.

## Thứ tự
A -> B (sửa chữ) -> C -> E -> D -> F -> G; chạy lại nhóm câu hỏi của B sau khi dựng xong ở G.

## Rủi ro
- B gọi Gemini thật (khoảng 10 câu): có thể gặp quá tải; khi đó báo số câu chạy được, không suy diễn.
- E thêm một lần gọi Gemini cho mỗi (khách, lần phân tích mới); đã có lưu đệm và câu mẫu.
- Ảnh chụp màn hình dùng khuôn mặt từ bộ FFHQ (ảnh có giấy phép CC, phi thương mại) — chỉ dùng trong tài liệu nội bộ của đồ án.

## Điều chỉnh sau khi rà soát kế hoạch
- **A.** Có dị ứng thì chỉ chọn sản phẩm ĐÃ BIẾT bảng thành phần (sản phẩm không có bảng thành phần lọt qua bộ lọc một cách vô
  nghĩa) và không nới điều kiện khi thiếu ứng viên. Dị ứng ghi về một SẢN PHẨM -> loại đúng sản phẩm đó. Dị ứng không gắn được
  vào thành phần / sản phẩm nào -> hiện dòng "chưa lọc được theo ...". Khách vãng lai đăng nhập -> dựng lại routine theo dị ứng
  của tài khoản ngay trong `claim()`. Test kiểm cả sản phẩm chính lẫn lựa chọn khác.
- **B.** Khách vãng lai hỏi chatbot "phân tích da cho mình" phải được chỉ tới trang Phân tích da (họ dùng được mà không cần đăng
  nhập). Kiểm tra cách bộ câu hỏi tạo dòng `SA-EVAL-*` có còn chạy với cột `owner` mới. Báo "nhóm phân tích da x/N", không ghi lại 200/200.
- **C.** `/sessions/{token}/info` hiện trả 410 khi phiên đã `analyzed` -> điện thoại tải lại trang sẽ thấy "hết hạn" thay vì kết
  quả: trang phải chuyển sang trạng thái kết quả. Tìm lần phân tích theo MÃ lưu trong phiên (chủ sở hữu đổi sau khi đăng nhập);
  bản nháp đã bị xoá -> trả "chưa có kết quả", không lỗi 500.
- **E.** Chỉ so sánh các lần CÙNG phiên bản mô hình và cùng kiểu lấy hình (mô hình cũ chỉ tìm ~9 % số nốt; lần quét chấm theo
  khung nhiều nốt nhất); không có mốc so sánh được thì nói rõ. Chỉ nói xu hướng mụn và loại da (đỏ, nếp nhăn đổi theo ánh sáng,
  biểu cảm). Route `/analyses/progress` khai báo trước `/analyses/{id}`. Dùng chung công tắc `skin_explain` để test không gọi
  Gemini. Trang tải nhận xét phía trình duyệt (không chặn trang tới 12 giây). Khoá lưu đệm = băm của dữ liệu đầu vào.
- **F.** KHÔNG chặn cứng theo ngưỡng (không thử được trên camera thật, có thể làm kẹt màn hình quét). Thay vào đó: trong khoảng
  thời gian giữ yên, lấy khung hình NÉT NHẤT. So giá trị đo trên trình duyệt với `quality.sharpness` của máy chủ trên cùng khung hình.
- **G.** Ảnh chụp màn hình trong hướng dẫn không dùng khuôn mặt người thật kèm kết luận về da: làm mờ khuôn mặt. Test mới chỉ
  đụng dữ liệu do chính nó tạo.

## Kết quả (19/11/2026)
- A–F đã làm và có test; bộ test backend đầy đủ: 547 qua (trước khi sửa ngày giờ ở E; sau đó chạy lại phần liên quan). Test frontend: 13 qua.
- B: nhóm câu hỏi phân tích da của bộ 200 câu chạy lại bằng Gemini thật: 10/10; 190 câu khác không chạy lại.
- Thử trình duyệt trên container (camera giả lập): quét qua QR + kết quả trên điện thoại (kể cả tải lại trang), quét trên máy,
  Hành trình da (nhận xét + ảnh). Chưa thử trên điện thoại thật.
- Triển khai: API + web dựng lại lúc ~03:20; bản sửa ngày giờ của E được chép thẳng vào container (Docker Hub chập chờn, chưa dựng
  lại image được) — lần dựng tiếp theo sẽ tự có.
- Giới hạn còn lại: biểu đồ mụn và xu hướng chatbot đọc vẫn gộp các lần đo bằng mô hình khác nhau.
