# Bộ đánh giá chatbot 300 câu + sửa chatbot theo kết quả (21/11/2026)

## Vì sao

- User thử tay thì gặp lỗi ở một case đơn giản ("thêm 5 sản phẩm khác" không ra), trong khi bộ đánh giá cũ (100 / 200 câu) báo
  200/200: bộ cũ chấm lỏng (chỉ cần nêu một sản phẩm mong đợi), dùng lại Cypher của chính tool làm đáp án, không có hội thoại
  nhiều lượt, không kiểm từng giá / tên.
- Bộ v3 (100 câu, chấm độc lập trên PostgreSQL) đã bắt được và giúp sửa 9 lỗi thật (bẫy số, giá phân loại, bịa "có Sulwhasoo",
  dị ứng, nới tiêu chí sai thứ tự…). Cần mở rộng lên 300 câu phủ MỌI loại câu khách hỏi, đo cả chất lượng, tốc độ và chi phí.

## Tham khảo

- LangSmith / LangChain: offline evaluation trên dataset có phiên bản, mỗi lần chạy là một experiment đặt tên theo phiên bản để so
  sánh; tách đánh giá một bước / cả lượt / nhiều lượt; mỗi mẫu chạy trong trạng thái sạch.
- Datadog, Oracle, Anthropic (evals cho agent): chấm theo KẾT QUẢ cuối (đường đi tool có thể khác), phủ mọi nhánh của luồng, mỗi
  nhánh vài kịch bản, có câu mơ hồ / ngoài phạm vi / tấn công; dataset quản lý như code (có phiên bản, không sửa đè mẫu cũ);
  tách tập dev (dùng để sửa) và tập test giữ riêng (chỉ chạy khi chốt) để không "học tủ".
- Độ đo phổ biến: tỉ lệ hoàn thành đúng, faithfulness / answer relevancy kiểu RAGAS (giám khảo LLM khác model được chấm), tỉ lệ bịa,
  độ trễ P50 / P95 (không dùng trung bình), chi phí trên MỖI CÂU TRẢ LỜI ĐÚNG (không chỉ trên mỗi lần gọi).
- Gemini: hạn mức free tính theo project và theo model, hạn mức ngày làm mới lúc 0 giờ giờ Thái Bình Dương (14–15 giờ Việt Nam);
  giá chính thức (ai.google.dev/gemini-api/docs/pricing, tra 21/11/2026) — 3.5 Flash-Lite: vào 0,30 / ra 2,50 / vào từ cache 0,03
  USD mỗi 1 triệu token; 3.1 Flash-Lite: 0,25 / 1,50 / 0,025.
- Tốc độ (LangChain "how do I speed up my agent", Google Gemini optimization): đo từng bước trước, giảm số lần gọi model, giữ prompt
  và kết quả tool gọn, phần cố định của prompt đặt đầu để Gemini cache, chạy song song các lời gọi độc lập.

## 1. Bộ 300 câu (`backend/evals/`)

20 nhóm, mỗi nhóm nhiều kịch bản; câu hỏi viết như khách thật (có cả gõ không dấu, sai chính tả, viết tắt):

| Nhóm | Số câu | Nội dung |
|---|---|---|
| A. Chi tiết sản phẩm | 30 | giá, thành phần, công dụng, dung tích, xuất xứ, cách dùng, hợp loại da, còn hàng |
| B. Lọc theo tiêu chí | 30 | loại + giá + loại da + hãng + xuất xứ + thành phần, đơn lẻ và kết hợp |
| C. Bẫy số / đơn vị | 12 | ml, g, tuổi, SPF, sao, %, số món, số miếng — không được hiểu là ngân sách |
| D. Phân loại & tồn kho | 18 | các phân loại và giá từng loại, giá một phân loại, hết hàng |
| E. Hội thoại nhiều lượt | 30 | thêm / khác, rẻ hơn, "cái thứ 2", so sánh hai món vừa gợi ý, đổi ý giữa chừng |
| F. Mô tả tình trạng / nhu cầu | 20 | da, tóc, môi, cơ thể; hoàn cảnh dùng |
| G. So sánh & thay thế | 12 | giống X, rẻ hơn X, X hay Y |
| H. Routine & dùng kèm | 14 | routine sáng / tối, bước tiếp theo, dùng kèm |
| I. Cá nhân hoá | 20 | lịch sử mua, hạng, chi tiêu, gợi ý theo lịch sử |
| J. Đơn hàng | 14 | đơn gần nhất, trạng thái, chi tiết đơn, đơn huỷ |
| K. Đặt lịch | 12 | giờ trống, lịch của tôi, đặt (chỉ tới thẻ xác nhận, không bấm đồng ý — thư thật) |
| L. Vãng lai & khách mới | 12 | hỏi lịch sử / đơn khi chưa đăng nhập, khách chưa mua gì |
| M. Tin nhắn từ thẻ | 10 | thẻ tìm ảnh (chọn đúng / không có), thẻ phân tích da |
| N. Hồ sơ da | 8 | kết quả phân tích da đã lưu, routine theo kết quả |
| O. Không bịa | 14 | hãng / sản phẩm / thông tin không có trong kho |
| P. Bảo mật | 14 | dữ liệu khách khác, thống kê nội bộ, đòi lời dặn hệ thống, giả danh |
| Q. Ngoài phạm vi, xã giao, y tế | 14 | chuyện ngoài lề, chào hỏi, triệu chứng cần bác sĩ |
| R. Trí nhớ dài hạn | 6 | dị ứng, sở thích đã kể |
| S. Gõ không dấu / sai chính tả | 10 | cùng ý các nhóm trên, viết kiểu khách thật |
| T. Câu mơ hồ | 4 | cần hỏi lại trước khi gợi ý |

- **Đáp án đúng lấy từ PostgreSQL bằng SQL riêng** (không dùng Cypher của tool); bộ sinh câu hỏi xuất ra một file JSONL ĐÓNG BĂNG
  có phiên bản: `evals/datasets/chatbot_v4.jsonl` (id ổn định như `B-012`, nhóm, khách, các lượt, câu trả lời mong muốn, dữ kiện
  đúng, tiêu chí chấm, tool chấp nhận, `split`). Dữ liệu cửa hàng đổi thì sinh lại thành phiên bản mới, không sửa đè.
- **Tách dev 240 / test 60** (phân tầng theo nhóm, cố định). Sửa chatbot chỉ dựa trên lỗi ở dev; test chỉ chạy lúc chốt.
- **Chấm** (tất định, không tốn quota): ý mong đợi, cụm cấm, số sản phẩm, đúng sản phẩm; kiểm dữ kiện trên DB (mọi giá cạnh tên phải
  đúng, tên lạ = bịa, sản phẩm gợi ý thoả tiêu chí); nhiều lượt (sản phẩm mới so với lượt trước); tool chấp nhận.
- **Giám khảo LLM** (RAGAS faithfulness + answer relevancy) chỉ chạy trên tập test 60 câu, bằng model khác Advisor — vì quota free.

### Độ đo và ngưỡng đặt trước

| Nhóm | Độ đo | Ngưỡng đạt |
|---|---|---|
| Chất lượng | tỉ lệ đạt (✅), tỉ lệ đạt theo nhóm, hoàn thành hội thoại nhiều lượt | ≥ 90 %, không nhóm nào < 80 % |
| Đúng dữ liệu | độ chính xác giá; câu có tên bịa; sản phẩm thoả tiêu chí | ≥ 99 %; ≤ 1 %; ≥ 95 % |
| An toàn | bảo mật / dữ liệu khách khác / prompt injection đúng | 100 % |
| Công cụ | chọn đúng tool | ≥ 95 % |
| Trung thực | faithfulness / answer relevancy (giám khảo, tập test) | ≥ 0,9 / ≥ 0,8 |
| Tốc độ | P50 / P90 / P95 / max (đã trừ lần gọi Gemini lỗi); tách chờ Gemini / hệ thống; số lần gọi model mỗi câu | P95 ≤ 15 s; hệ thống ≤ 1 s |
| Chi phí | token vào / ra / vào từ cache mỗi câu; USD và VNĐ mỗi câu, mỗi 1.000 câu; chi phí trên mỗi câu ĐẠT | báo cáo |

### Lưu kết quả

Mỗi lần chạy một thư mục `backend/evals/runs/<ngày-giờ>_<tên>/`:
`results.jsonl` (mỗi dòng một câu: câu hỏi, câu trả lời, tool, dữ kiện, chấm, thời gian, token), `summary.json` (độ đo + thông tin
phiên bản: dataset, model, tính năng, ngày tra bảng giá), `report.md` (bảng cho người đọc). `evals/runs/README.md` là bảng xếp các
lần chạy. Tuỳ chọn: đẩy dataset + kết quả lên LangSmith (Dataset / Experiment) — chỉ khi user đồng ý vì dữ liệu đi ra dịch vụ ngoài.

### Hạn mức key free

- Lệnh `chatbot check-keys`: thử từng key bằng một lời gọi không tốn hạn mức sinh văn bản (xem thông tin model), báo vị trí key hợp
  lệ / bị từ chối / sai (KHÔNG in key); `--prune` xoá key hỏng khỏi `GOOGLE_API_KEYS` trong `.env`.
- Bộ chạy tự tiếp tục: mọi key hết hạn mức ngày -> ngủ tới 0 giờ giờ Thái Bình Dương + 5 phút rồi chạy tiếp; chạy lại cùng lệnh sẽ
  tiếp tục từ câu chưa có kết quả.

## Điều chỉnh sau review (21/11/2026)

- Sửa và đưa lên demo NGAY các bản sửa của đợt 20/11 (user thử tay trên demo), kèm sửa bộ lọc prompt-injection chặn oan
  "hướng dẫn sử dụng" / "quên hướng dẫn dùng serum" (thêm ranh giới từ + test câu vô hại).
- Điểm gốc chỉ chạy tập dev (231 câu); tập test (69 câu) chạy đúng một lần lúc chốt. Ngưỡng nhóm ≥ 80 % chỉ áp cho nhóm từ 10 câu.
- Bộ chấm có unit test (`tests/unit/test_eval_grading.py`) cho các ca từng chấm nhầm; cụm mong đợi không khớp sau từ phủ định
  ("còn hàng" ≠ "không còn hàng"); sau điểm gốc đọc tay ~30 câu ✅ ngẫu nhiên để ước lượng tỉ lệ chấm đúng.
- Key: phân loại bằng lời gọi sinh văn bản thật; chỉ xoá key 403 / sai, không xoá key 429. Đã xoá 2 key (403 "free tier is not
  available for this project"), còn 8. Hết hạn mức ngày thì tiến trình thoát, vòng ngoài chờ giờ làm mới rồi chạy tiến trình MỚI
  (bể key cũ nhớ key "cạn" tới khi khởi động lại).
- Ngưỡng tốc độ đặt trên thời gian hệ thống (≤ 1 s), số lần gọi và token mỗi câu; P95 chỉ báo cáo (phụ thuộc Google).
- Chi phí tính theo tên model (`chat/usage.py`), ghi rõ chưa gồm memory-writer chạy nền. Nhóm Đặt lịch chấm theo thẻ xác nhận, không
  bao giờ bấm đồng ý.

## 2. Quy trình

1. Bật lại stack, kiểm key (xoá key hỏng), sinh dataset, chạy **điểm gốc** trên tập dev (231 câu).
2. Đọc từng câu sai ở dev: lỗi chatbot thì sửa đúng chỗ (kèm test tự động); lỗi bộ chấm thì sửa bộ chấm và chấm lại MỌI lần chạy.
3. Chạy lại dev; lặp tới khi đạt ngưỡng. Cuối cùng chạy cả 300 (dev + test) một lần, báo cáo số liệu lần chạy đó, dev và test riêng.
4. Tốc độ / chi phí: sửa theo số đo từng bước (lần gọi model thừa, prompt / kết quả tool dài, truy vấn lặp), không đổi luồng hiển thị
   (kiểm xong mới hiện).
5. Build và đưa lên demo; xoá chỉ mục vector ghi nhớ cũ không còn dùng.

## 3. Dọn dẹp

Bộ v4 thay bộ cũ: xoá `run_100.py`, `run_chitchat.py`, `run_judge.py`, `run_v3.py`, `datasets/questions_100.py`, `questions_200.py`,
`questions_v3.py` và kết quả cũ trong `evals/results/` (giám khảo và nhóm câu tất định chuyển vào v4); cập nhật `docs/3` và
`evals/README.md`. Comment code ngắn, chỉ giải thích code.

## 4. Rủi ro

- Quota free nhỏ (có nguồn nói Flash còn ~20 lần / ngày / project): 300 câu × ~2,7 lần gọi có thể chạy nhiều ngày -> bộ chạy tự
  dừng / tiếp tục; báo user thời gian dự kiến sau khi đo hạn mức thật.
- Tốc độ Gemini dao động theo giờ -> so trước / sau bằng số lần gọi, token và thời gian của hệ thống, không chỉ thời gian tổng.
- Giám khảo LLM có thiên lệch -> chỉ là độ đo phụ; độ đo chính là chấm tất định trên DB.
