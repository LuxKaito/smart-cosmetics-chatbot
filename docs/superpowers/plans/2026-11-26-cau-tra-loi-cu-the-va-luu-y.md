# Kế hoạch 26/11/2026: công dụng cụ thể, mục "Lưu ý" có căn cứ, ba model đã chốt

## 1. Yêu cầu của user (26/11)

- Giữ cách trình bày của Gemini 3.5 Flash-Lite (tên in đậm, các gạch đầu dòng Giá / Đánh giá / Thành phần chính / Công dụng).
- Dòng "Công dụng" phải cụ thể cho từng sản phẩm (như câu của DeepSeek), không chép dãy nhãn chung.
- Có "Lưu ý" khi cần (ví dụ toner có BHA / PHA cho da nhạy cảm).
- Đúng dữ liệu, đúng quy trình nghiệp vụ, nhanh nhất có thể; xoá phần thừa.
- Model: chính `google/gemini-3.5-flash-lite`, Evaluator `google/gemini-3.1-flash-lite`, dự phòng `deepseek/deepseek-v4.1-flash-1017`
  (đều qua Beeknoee). Chưa nạp tiền: chưa chạy thử bằng model trả tiền, user nạp xong sẽ báo.

## 2. Hiện trạng đã rà (số liệu thật)

- `filter_products` trả mỗi sản phẩm: tên, giá, đánh giá, dung tích, loại, hãng, phân khúc, 6 thành phần, nhãn công dụng chuẩn, lượt mua.
  KHÔNG có điểm nổi bật, KHÔNG có loại da. `search_products_semantic` trả đoạn văn 900 ký tự có "Điểm nổi bật" và "Hướng dẫn dùng".
- Lời dặn cấm nêu công dụng ngoài dữ liệu của chính sản phẩm và ghi "`highlights` chỉ có ở get_product_details" -> Gemini chép nhãn.
- Câu toner không cồn (A-004): cả ba model gọi `filter_products` cùng tham số, nhận cùng 3.294 ký tự; lưu ý của DeepSeek / Haiku là
  kiến thức riêng của model. Câu thâm mụn (A-013): DeepSeek / Haiku tìm theo nghĩa nên có điểm nổi bật.
- Đồ thị: 2.288 sản phẩm, 1.998 có điểm nổi bật (số giữa 5 điểm, mỗi điểm 75 ký tự, p90 151), 2.033 có hướng dẫn dùng.
  Sản phẩm còn hàng có hoạt chất mạnh: AHA 84, BHA 83, PHA 36, Retinol 35. Trường `warnings` của nguồn: 11 / 2.318, không dùng được.
- Hướng dẫn dùng của nhà bán lẫn nhiều câu quảng cáo; chỉ một phần có câu tần suất / chống nắng / tránh vùng mắt rõ ràng.
- Bảng quy tắc hoạt chất trong `skin/routine.py` (STRONG_ACTIVES, PHOTOSENSITIZING, "thử 24 giờ", "1–2 lần/tuần") chưa ghi nguồn.
- Lượt đo 21 câu: Evaluator trả bản nháp của Gemini về 3 lần (mỗi lần thêm một lượt gọi model chính, khoảng 6–10 giây). Hàng của
  `filter_products` không ghi loại da nên câu "hợp da nhạy cảm" không có căn cứ trong dữ liệu đưa cho Evaluator (một giám khảo
  chặt đã bắt đúng điểm này ở phép thử vai Evaluator).
- Memory-writer và giải thích soi da chỉ chuyển model dự phòng khi lỗi quá tải; lỗi của key (402 hết tiền) thì dừng luôn.

## 3. Thay đổi

### 3.1 Dữ liệu công cụ trả về (làm trước, không phụ thuộc model)

1. `FILTER_PRODUCTS` chỉ trả thêm `skin_types`. Điểm nổi bật, thành phần, hướng dẫn dùng lấy bằng MỘT truy vấn theo tên sản phẩm
   trong `agent/tools/_notes.py`, dùng chung cho mọi công cụ gợi ý:
   - `highlights`: tối đa 2 điểm liên quan nhất tới câu khách + tham số công dụng (đếm chữ chung; hoà thì giữ thứ tự nguồn), mỗi điểm
     cắt 160 ký tự, bỏ phần lặp lại tên sản phẩm;
   - hướng dẫn dùng thô không đưa cho model (chỉ dùng để rút câu lưu ý ở 3.2).
2. Một hàm dùng chung `product_notes` (module mới `agent/tools/_notes.py`) cho mọi công cụ gợi ý sản phẩm: `filter_products`,
   `search_products_semantic`, `recommend_for_me`, `suggest_complementary_products`, `find_similar_products`. Các công cụ không đi qua
   `FILTER_PRODUCTS` lấy `highlights` / thành phần / hướng dẫn dùng bằng MỘT truy vấn theo tên sản phẩm.
   `get_product_details` đã có đủ dữ liệu, chỉ thêm dòng lưu ý. `build_my_routine` đã có `notes` riêng: không đụng.

### 3.2 "Lưu ý" tất định (công cụ tính, model nhắc lại)

- Nguồn 1 — câu của nhà bán: rút từ hướng dẫn dùng CHỈ các câu khớp mẫu chặt (tần suất "N–M lần/tuần", "chống nắng", "tránh vùng mắt",
  "không dùng cho … da nhạy cảm / vùng da tổn thương / phụ nữ mang thai", "ngưng dùng khi kích ứng", dòng bắt đầu "Lưu ý"); tối đa 1 câu,
  160 ký tự. Phải soát bằng mắt một mẫu kết quả trên dữ liệu thật trước khi bật; nhiễu thì thu hẹp mẫu.
- Nguồn 2 — quy tắc theo hoạt chất, CHỈ những ý có nguồn da liễu chính thống (đang tra: Bộ Y tế, BV Da liễu, AAD, FDA): sản phẩm có
  BHA / AHA / PHA / Retinol -> nêu tên hoạt chất + câu khuyến cáo. Câu nào nguồn không ủng hộ thì KHÔNG đưa vào (kể cả "thử 24 giờ" và
  danh sách PHOTOSENSITIZING hiện có; nếu nguồn nói khác thì sửa luôn bảng trong `skin/routine.py` cho thống nhất).
- Khi nào hiện: (a) khách nêu da nhạy cảm / dễ kích ứng (tham số `skin_type` hoặc câu khách) và sản phẩm có hoạt chất mạnh; (b) sản phẩm có
  Retinol hoặc AHA / BHA -> ý chống nắng (nếu nguồn ủng hộ). Câu của nhà bán có tần suất thì ưu tiên câu đó, không chèn tần suất chung
  mâu thuẫn với nó.
- Dạng trả về: một dòng ghi chú đầu kết quả `(LƯU Ý cho khách — nêu ở cuối câu trả lời: …)` liệt kê theo sản phẩm, giống cách SCAR_NOTE /
  FREE_OF_NOTE đang làm. Evaluator thấy dòng này trong dữ liệu công cụ nên mục Lưu ý có căn cứ.

### 3.3 Lời dặn (sửa dòng cũ, không thêm đoạn dài)

- Dòng về căn cứ công dụng: `highlights` nay có ở các công cụ gợi ý; "Công dụng" viết MỘT câu sản phẩm giúp gì cho đúng nhu cầu khách,
  ghép từ `highlights` + `ingredients` của chính sản phẩm; không chép nguyên dãy `benefits`; không có `highlights` thì dùng `benefits`.
- Dòng về trình bày: mỗi sản phẩm = tên in đậm + các gạch đầu dòng Giá (kèm dung tích / phân loại) · Đánh giá; Thành phần chính; Công dụng.
- Công cụ trả dòng LƯU Ý -> cuối câu trả lời có mục **Lưu ý:** nêu đúng nội dung đó, đặt trước câu hỏi cuối; không tự thêm lưu ý khác.

### 3.4 Model và dự phòng

- `.env` KHÔNG đổi cho tới khi user nạp tiền (đã hứa với user); cấu hình dưới đây ghi trong `.env.example`.
- `GEMINI_FALLBACK_MODEL` nhận danh sách cách nhau dấu phẩy. Cấu hình: chính `beeknoee:google/gemini-3.5-flash-lite`; dự phòng
  `beeknoee:deepseek/deepseek-v4.1-flash-1017,gemini-3.5-flash-lite` (bậc cuối là Gemini 3.5 qua key Google miễn phí: khi Beeknoee hết
  tiền / hỏng thì chatbot vẫn trả lời); Evaluator `beeknoee:google/gemini-3.1-flash-lite`.
- Memory-writer và giải thích soi da: lỗi của key cũng chuyển sang model kế tiếp (không chỉ lỗi quá tải).
- `evals/judge.py`: dùng tên model Google trần (bỏ tiền tố tuyến) vì ragas gọi thẳng Google.
- Ghi vào `.env` + `.env.example`. Key Beeknoee bị đánh dấu "bị từ chối" tới khi khởi động lại tiến trình -> nạp tiền xong phải khởi động lại.

### 3.5 Tốc độ

- `skin_types` trong hàng + dòng lưu ý có trong dữ liệu -> bớt các lần Evaluator trả bản nháp về (mỗi lần 6–10 giây).
- Model dự phòng khác hãng -> Google chậm / quá tải thì chuyển sau `GEMINI_TIMEOUT` thay vì chờ.
- Không thêm lượt gọi model nào; thêm tối đa một truy vấn Neo4j nhỏ ở các công cụ cá nhân hoá.
- Chi phí token: mỗi hàng `filter_products` dài thêm khoảng 250–350 ký tự (2 điểm nổi bật + loại da), tức khoảng +500 token mỗi lần gọi.

### 3.6 Xoá phần thừa

- Chỉ xoá mã thật sự không còn được gọi (rà bằng công cụ tìm mã chết rồi kiểm từng mục); bảng / hằng trong `skin/routine.py` bị quy tắc có
  nguồn thay thế thì xoá. Không xoá dữ liệu sao lưu, bộ đề v4, judge / rubric (báo cáo đồ án còn dẫn tới).

## 4. Kiểm thử (không gọi model trả tiền)

- Unit: chọn điểm nổi bật, rút câu của nhà bán (ca nhiễu thật), quy tắc hoạt chất, danh sách model dự phòng, chuyển model khi lỗi key.
- Integration (đồ thị thật): hàng của từng công cụ có `highlights` / `skin_types`; dòng LƯU Ý xuất hiện đúng điều kiện; câu A-004, A-013.
- `evals.rule_sweep` (phát lại lớp luật, không gọi model) và cả bộ test của dự án.
- Vài câu với Gemini 3.5 qua key Google miễn phí (không tốn tiền, nếu key gọi được): xem câu trả lời có đúng khung, Công dụng cụ thể, Lưu ý.
- Sau khi user nạp tiền: đo tập dev (123 câu) với cấu hình mới trước lần đo chốt.

## 5. Tài liệu

- Báo cáo đồ án (mục công cụ, lời dặn, lớp dự phòng, nguồn da liễu), docs 3 / 4, README, `.env.example`, evals README; ghi nhớ dự án.

## 6. Rủi ro

- Sửa lời dặn có thể làm lệch câu đang đạt (lần sửa 24/11 đã phải hoàn lại) -> chỉ sửa 3 dòng, và phải đo tập dev trước lần đo chốt.
- Câu của nhà bán nhiễu -> mẫu chặt + soát mẫu; không chắc thì bỏ nguồn 1, chỉ giữ nguồn 2.
- Đường DeepSeek dự phòng và đường 402 chưa chạy thật trong chatbot -> chờ nạp tiền để thử; trước đó chỉ có bài kiểm thử với lỗi giả.

## 7. Đã làm và kết quả kiểm (26/11/2026)

- Nguồn da liễu tra được: không nguồn nào nêu "mấy lần/tuần" cho AHA / BHA / PHA; BHA làm da nhạy nắng chỉ là khuyến cáo phòng ngừa
  của FDA; Vitamin C không làm da nhạy nắng; thời gian thử sản phẩm mới mỗi nguồn một khác. Khuyến cáo chung chỉ giữ các ý được ủng
  hộ; `skin/routine.py` bỏ Vitamin C khỏi nhóm nhạy nắng, bỏ câu "không thoa chung một lúc" và con số giờ thử.
- Lưu ý chỉ áp cho sản phẩm da mặt lưu trên da (bỏ sữa rửa mặt, tẩy trang) có hoạt chất mạnh trong thành phần chính; sản phẩm cửa
  hàng ghi hợp da nhạy cảm không bị cảnh báo; tần suất cụ thể chỉ lấy từ câu của nhà bán (38 / 128 sản phẩm có).
- Kết quả `filter_products` dài thêm khoảng 48 % (số giữa 2.661 -> 3.947 ký tự trên 16 lần gọi đã ghi); không câu nào vượt ngân sách
  12.000 ký tự của Evaluator.
- Thử với Gemini 3.5 qua key Google miễn phí (Evaluator không chạy được vì Gemini 3.1 miễn phí quá tải): 21 câu đạt 21/21, sau khi
  siết lời dặn 11 câu gợi ý sản phẩm ra đúng khung; lộ lỗi `find_similar_products` chọn nhầm sản phẩm gốc (E-002), đã sửa.
- Chưa chạy được: Evaluator trên khung mới, DeepSeek dự phòng, đường 402, memory-writer và giải thích soi da qua Beeknoee
  (chờ user nạp tiền).
