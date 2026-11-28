# Chatbot nhanh hơn, trả lời đúng dữ liệu + bộ đánh giá v3 (20/11/2026)

## Vì sao làm

- Khách hỏi "5 sản phẩm khác" thì bot nói "không còn", trong khi kho còn nhiều (đã sửa: `exclude_shown`).
- Một lượt bình thường mất 6–8 giây; lượt bị bộ kiểm bắt viết lại mất 12–15 giây; hội thoại càng dài càng chậm (lượt 5 gửi
  38.000 ký tự, lượt 1 gửi 13.000).
- Rà code tìm ra các lỗi làm bot trả lời SAI dữ liệu (đã chạy thử xác nhận): hiểu "30ml", "30 tuổi", "SPF trên 50", "đánh giá
  trên 4.5" thành ngân sách; giá theo phân loại (144.000đ) bị coi là giá sai; câu "chưa có thông tin / chưa đăng nhập" bị ép tìm
  sản phẩm; hai ghi nhớ trong cùng một tin nhắn tự đóng nhau; câu tiếng Anh "Model call limits exceeded" lọt ra; bộ kiểm chỉ đọc
  12.000 ký tự đầu của dữ liệu nên có thể bắt lỗi oan.
- Bộ đánh giá cũ đạt 200/200 nhưng không bắt được lỗi nào ở trên: chấm "có nêu sản phẩm mong đợi" mà không kiểm từng dữ kiện câu
  trả lời đưa ra, và đáp án chuẩn dùng lại chính câu Cypher của tool.

## Giữ nguyên

Luồng hiển thị: kiểm xong mới hiện câu trả lời (user chọn). Gemini không nhìn ảnh.

## Việc làm (thứ tự)

1. **Bộ đánh giá v3 — 100 câu, chấm độc lập** (`backend/evals/`):
   - Kiểm dữ kiện trực tiếp trên PostgreSQL: mọi tên sản phẩm câu trả lời nêu phải có thật; mọi giá nêu cạnh tên phải bằng giá bán
     hoặc giá một phân loại của sản phẩm đó; sản phẩm gợi ý phải thoả tiêu chí khách nêu (loại, giá, thương hiệu…).
   - Nhóm câu mới: hội thoại nhiều lượt ("thêm / khác"), bẫy số (ml, tuổi, SPF, sao), giá phân loại, khách vãng lai hỏi lịch sử,
     tin nhắn do thẻ tìm ảnh / phân tích da gửi, sản phẩm không có trong kho, bảo mật, ngoài phạm vi, y tế.
   - Độ đo: tỉ lệ đạt theo nhóm; độ chính xác dữ kiện (tên, giá); tỉ lệ bịa; tỉ lệ thoả tiêu chí; chọn đúng tool; thời gian
     p50 / p95 / max; số lần gọi Gemini, token, số lần bộ kiểm bắt viết lại.
   - Chạy trên code HIỆN TẠI trước (điểm gốc) — các lỗi đã biết phải hiện là ❌.
2. **Sửa lỗi trả lời sai**: bộ đọc ngân sách bỏ số có đơn vị không phải tiền (ml, g, tuổi, SPF, sao, %, món…) nhưng giữ "dưới
   300" = 300k; kiểm giá nhận giá phân loại dạng "144.000đ"; miễn ép tìm sản phẩm cho câu mời đăng nhập / chưa có lịch sử / hỏi
   lại nhu cầu (giữ guard cho câu "shop không có X" khi chưa tra); ghi nhớ cùng tin nhắn không đóng nhau; câu tiếng Việt khi chạm
   giới hạn; bộ kiểm ưu tiên dữ liệu của lượt hiện tại.
3. **Làm nhanh**: ghi nhớ khách đưa thẳng vào lời dặn đầu lượt (bỏ bước gọi `recall_user_facts` + model embedding; bộ kiểm cũng
   nhận ghi nhớ làm căn cứ); kết quả tool của các lượt TRƯỚC chỉ bị thay bằng chỗ trống trong bản gửi model (theo
   `ContextEditingMiddleware` của LangChain — state không đổi, thẻ sản phẩm và `exclude_shown` vẫn đọc được); bộ ghi nhớ dùng
   model riêng; phần cố định của prompt đứng trước để Gemini cache ngầm.
4. Chạy lại cả 100 câu, báo cáo trước / sau bằng số liệu lần chạy đầu (không chạy lại riêng câu sai rồi báo 100/100).

## Tham khảo

- LangChain `ContextEditingMiddleware` / `ClearToolUsesEdit` (docs.langchain.com, middleware built-in, context editing).
- Gemini implicit caching: phần đầu giống nhau được cache, tối thiểu 4.096 token với Gemini 3.5 Flash (ai.google.dev/gemini-api/docs/caching).
- Độ đo: faithfulness tách khỏi correctness (arXiv 2407.13193); tool accuracy, task success, p95 thay vì trung bình.
