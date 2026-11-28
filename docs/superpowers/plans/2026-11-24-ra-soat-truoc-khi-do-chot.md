# Rà soát toàn bộ trước lần đo chốt (24/11/2026)

Lý do: sau khi thêm phần sẹo, nhiều thiếu sót chỉ lộ ra khi người dùng hỏi từng câu, và lần đo chốt bị chạy lại nhiều lần vì mã
cứ đổi tiếp. Lần này rà đủ trước, sửa hết, rồi mới đo MỘT lần.

## 1. Kết quả rà soát

| Mảng | Cách kiểm | Kết quả |
|---|---|---|
| Dữ liệu sản phẩm, khách, đơn | so `data/seed` ↔ PostgreSQL ↔ Neo4j (giá, tồn kho, nhãn, tên) | khớp 2.288 / 2.288 sản phẩm, 400 khách, 1.429 đơn; 2.288 embedding; 34 nhãn, 6.155 cạnh công dụng ở cả hai nơi |
| Nhãn công dụng | 9.696 câu công dụng của nguồn so với 34 nhãn | câu chưa nhãn nào phủ phần lớn là mô tả kết cấu / thiết kế; không cần nhãn mới |
| Nhãn mà tên loại đã hàm ý | 12 cặp loại → nhãn (kem chống nắng → Chống nắng, sữa rửa mặt → Làm sạch…) | đủ: 0 sản phẩm thiếu ở 9 cặp chính; mặt nạ đất sét không mang "Dưỡng ẩm" là đúng |
| **Tìm sản phẩm cho nhu cầu cụ thể** | 31 nhu cầu kho có hàng, 5 kết quả đầu, không gọi Gemini | lọc theo nhãn đạt 16, tìm theo nghĩa 20. Yếu ở cả hai: nám / tàn nhang, mụn lưng, mụn ẩn, thâm nách, viêm nang lông, dưỡng mi, tóc nhuộm, dưỡng móng |
| **Model truyền gì cho công cụ** | 40 câu hỏi thật (lời gọi tool đầu tiên), rồi 18 câu × 3 lần | công dụng được truyền dạng danh từ ngắn ("nám", "ngứa", "ê buốt"); câu nhu cầu hẹp hay đi đường tìm theo nghĩa; **chỉ 17 / 39 lời gọi lọc cho câu có nêu công dụng là có truyền công dụng** — bỏ sót gần như chắc chắn khi câu còn nêu giá / cách xếp |
| Từ khoá → nhãn | chạy `benefit_tags_for_query` trên 400 câu | so khớp theo chuỗi con nên nhận nhầm: "toner" → Nâng tông ("tone"), "sản phẩm" → Dưỡng ẩm ("ẩm") |
| Độ phủ của bộ câu | `used`, `guard_regenerations` của lần đo mốc | 11 / 12 tool đọc dữ liệu có được gọi (thiếu `recall_user_facts`: ghi nhớ đã nằm sẵn trong prompt); huỷ / đổi lịch chưa có câu nào đi tới; `spec` không kiểm công dụng nên bộ chấm không thấy lỗi "bỏ sót công dụng" |
| Ngưỡng màu da mới (Cr ≥ 130 thay 135) | 81 ảnh cận dựng từ tập val có nhãn bác sĩ | số nốt được giữ 2.704 → 2.705, 0 ảnh đổi mức QĐ 75, tỉ lệ da 0,800 → 0,804: kết quả phân tích cũ và mới so được với nhau |
| Các lần bỏ qua bước Evaluator khi đo | nhật ký lần đo sáng 24/11 | đều do Google quá tải (lỗi 503 / 504), không phải do giới hạn thời gian của hệ thống |
| Phần sẹo trên giao diện | dò mọi nơi dùng `see_doctor` | thẻ kết quả trong chat (`skin-chat-card.tsx`) chưa có lời khuyên về sẹo |
| Phần sẹo trong chatbot | 3 câu hỏi thật + 4 câu trong phép dò | đúng: cả 4 gọi `filter_products(benefit="mờ sẹo")` |
| Bộ câu hỏi | dò 400 câu | không có câu nào về sẹo / thâm sau mụn / nhu cầu hẹp |
| Tài liệu | dò số liệu cũ | `docs/3`, `docs/4` còn ghi 33 nhãn / 6.086 cạnh; mục kết quả của báo cáo, `README.md`, `THANG_DO.md` còn số của bộ 375 câu — điền sau lần đo chốt |

Nguyên nhân của hai dòng in đậm: (1) nhãn "Mờ thâm" và "Giảm mụn" gộp nhiều nhu cầu khách hỏi riêng, kết quả lại xếp theo điểm
đánh giá nên sản phẩm nói đúng nhu cầu không lên đầu; (2) công dụng không có nhãn thì công cụ bỏ tiêu chí; (3) model nhỏ không
truyền đủ tham số.

## 2. Đã làm

Mỗi lựa chọn đều có số đo trước khi viết mã (cột "Căn cứ").

| Việc | Căn cứ |
|---|---|
| `NARROW_NEEDS` (`seeding/enrich.py`): 5 nhu cầu hẹp trong hai nhãn rộng — nám / tàn nhang, quầng thâm mắt, mụn ẩn, mụn đầu đen, mụn lưng. Đã bỏ khỏi bảng: thâm nách (0 sản phẩm viết đúng cụm), dưỡng mi (chỉ ra mascara), tóc nhuộm (3 sản phẩm), "ngứa" (trùng câu an toàn N-020 / N-022), "đốm nâu" (trúng mút tán nền hoạ tiết báo) | đếm sản phẩm còn hàng theo từng cụm; quét 400 câu |
| `filter_products`: nhu cầu hẹp trong `benefit` → chỉ lấy sản phẩm có nêu đúng cụm từ ở **tên / điểm nổi bật**, nhãn tương ứng đứng trước; không có thì nới loại da, rồi loại sản phẩm, rồi mới về cách cũ. Model không truyền `benefit` hoặc chỉ truyền nhãn rộng ("thâm" cho "quầng thâm") → lấy nhu cầu hẹp từ câu khách, **không nới gì** (advisor chỉ ra: "hay nổi mụn ẩn, tư vấn kem chống nắng" phải vẫn là kem chống nắng). Khách hỏi sẹo mà model truyền "thâm" → vẫn lọc nhãn Mờ sẹo + lời nhắc | giao giữa "có nêu cụm từ" và nhãn / loại model truyền (thâm nách: 23 / 24 món ở loại Khử mùi, không mang nhãn Mờ thâm) |
| `filter_products`: `benefit` không có nhãn → lọc theo chính cụm từ đó; không sản phẩm nào nêu thì như cũ | phép dò: model truyền "ngứa", "ê buốt", "nướu", "giữ nếp" |
| `filter_products`: model không truyền `benefit` → nhãn ứng với câu khách được **xếp trước, không lọc** | 17 / 39; sửa prompt đã thử và bỏ (16 / 39, lại tăng xếp theo "bán chạy" sai chỗ: 2 → 5 / 54) |
| `search_products_semantic`: câu có nhu cầu hẹp → xếp theo độ giống nghĩa ngay trong các sản phẩm có nêu nó | xếp lại trong 20 / 40 / 60 ứng viên của tìm gộp không đủ (135 món nêu nám, 1–2 món lọt 60 ứng viên) |
| Khớp cụm từ trên tên + điểm nổi bật bằng regex nguyên từ, không dùng chỉ mục toàn văn trên cả `text` | 8 / 72 món "nêu nám" chỉ nêu ở phần hướng dẫn dùng (kem che khuyết điểm) |
| `QUERY_KEYWORDS` khớp nguyên từ | hai cách gọi đổi nhãn: "toner", "sản phẩm" → không nhãn; 110 cách gọi khác y như cũ |
| Thẻ kết quả trong chat: câu về sẹo khi `scar_care` bật | — |
| Bộ đo: `calls` (tham số từng lời gọi tool) trong kết quả; `evals/needs_sweep.py`; `spec` thêm `label`, `mentions`; báo cáo tách đề gốc và nhóm thêm sau | — |
| Bộ câu hỏi v5.4: nhóm Q 14 câu (6 sẹo / thâm, 4 nhu cầu trong bảng, 2 công dụng chưa có nhãn, 2 công dụng kèm cách xếp / giá); 400 câu cũ giữ nguyên từng byte | so byte với bản v5.3 đã lưu |

Không dùng gợi ý trong prompt cho nhu cầu hẹp (đã cân nhắc): tên sản phẩm trong câu hỏi cũng chứa các cụm này ("…Giảm Thâm Nám Tiam
Vita B3…" ở 6 câu của bộ đề), gợi ý sẽ đẩy model sang lọc khi khách chỉ hỏi về một sản phẩm.

## 3. Kết quả kiểm trước khi đo

- `needs_sweep` (lời gọi tool thật của Advisor): trong bảng 2 → 7 / 7; ngoài bảng 6 → 8 / 11; model bỏ sót công dụng 5 → 7 / 8.
- 48 lời gọi lọc chụp trước / sau (trên bản mã cuối): 35 y như cũ, 13 đổi — đều là câu có nêu công dụng.
- ruff sạch; pytest 799 đạt (thêm 8 test); giao diện: kiểm kiểu, lint, 18 test đạt; `rule_sweep` 52 / 52.
- Phát lại các truy vấn tìm theo nghĩa của lần đo mốc: chỉ A-010 ("mụn ẩn") đổi do mã mới.
- Cổng hồi quy trên model thật (`luxberry-v54-gate`): 32 câu của đề gốc có từ ứng với nhãn / nhu cầu hẹp và có dùng tool tìm, kèm
  các lượt cùng hội thoại, cộng 14 câu nhóm Q — so từng câu với lần đo mốc (kết quả ghi ở mục 6).
- 400 câu cũ của bộ đề giống từng byte; lần đo mốc chấm lại vẫn 372 / 400.

## 4. Không làm trong đợt này (ghi ở mục giới hạn của báo cáo, kèm số đo)

- Ba nhu cầu ngoài bảng vẫn chưa đạt ("nứt gót chân", "tóc nhuộm", "thâm đầu gối"): sản phẩm viết khác lời khách hoặc model truyền
  cụm khác; "serum dưỡng mi": model chọn sai loại sản phẩm.
- Đổi cách gộp điểm của tìm theo nghĩa cho câu không có nhu cầu hẹp, xếp hạng lại bằng cross-encoder; huấn luyện lại mô hình mụn
  trên ảnh điện thoại; cộng số tổn thương của các ảnh cận khác vùng.
- Câu hỏi cho huỷ / đổi lịch (cần lịch đã duyệt, mà duyệt là gửi thư thật).

## 5. Còn nợ trước khi báo xong (không chặn việc đo)

- Báo cáo 11.2 phải nêu: câu được tính là câu đã qua bước Evaluator (`--full-pipeline`).
- Đọc lại `docs/api.md` dòng 101 về cách xoay key (nay: 429 theo phút nghỉ 65 giây, chỉ bỏ key khi Google báo hết hạn mức ngày).
- pass^3 tính riêng trên 121 câu test gốc (r2, r3 có thêm 4 câu Q).
- Viết lại các mục kết quả của báo cáo (1.3, 11.3–11.6, 14.1), `docs/3`, `docs/4`, `README.md`, `THANG_DO.md`, `evals/README.md` theo
  số đo chốt; dựng lại PDF.

## 6. Đo chốt

**Cổng hồi quy trước khi đo** (`luxberry-v54-gate`, 62 câu trên model thật, 11:35–11:44 ngày 24/11): 47 / 48 câu của đề gốc cho
kết quả y như lần đo mốc; nhóm Q 14 / 14 (lần thử đầu 12 / 14: Q-003 và Q-009 trượt vì model rút gọn "mờ sẹo thâm" và "quầng thâm"
thành "thâm" — đã sửa ở công cụ). Câu rớt duy nhất là A-019 ("da hỗn hợp thiên dầu, lỗ chân lông to"): không có nhu cầu hẹp nên
không đi qua mã mới; lần này model chọn tìm theo nghĩa và cả hai lượt Evaluator bị Google quá tải bỏ qua, nên một phấn phủ lọt vào.

Đo chốt khởi động 11:44 ngày 24/11/2026, chạy tách khỏi phiên, tag `luxberry-v54-release` (414 câu, `--full-pipeline`), rồi
`-test-r2`, `-test-r3` (tập test) để tính pass^3. Mã băm `src` + `evals` lúc bắt đầu: `1c0cf8cf…`; lúc xong phải trùng. Số so với
lần đo mốc chỉ tính 400 câu gốc; nhóm Q báo riêng. Sau đó điền số vào tài liệu, dựng PDF.

## 7. Ngưng đo và rút gọn bộ đề (24/11, 12:20–12:40)

Lần đo chốt 414 câu bị người dùng cho ngưng lúc 12:20: Google quá tải ở model của Evaluator, 34 phút chỉ tính được 8 câu. Người
dùng yêu cầu rút bộ câu về một số chẵn mà vẫn bao quát. Đã lập **bộ v6 = 200 câu** (190 câu gốc + 10 câu nhóm Q), lọc từ bộ v5.4,
giữ nguyên từng dòng (`backend/evals/datasets/build_v6.py`; bảng và cách chọn ở `backend/evals/README.md`). Lần đo mốc trên 190 câu gốc
còn giữ: 177 / 190. Một lần đo trọn (200 câu + tập test 77 câu thêm hai lần) là 354 lượt hỏi thay vì 664.

Chưa chạy lại đo chốt — chờ người dùng bảo. Khi chạy: tag `luxberry-v6-release`, `-test-r2`, `-test-r3`; ghi lại mã băm trước khi chạy.
Các chỗ còn ghi 400 / 414 câu sẽ sửa cùng lúc điền số đo: báo cáo mục 1.3 và chương 11, `docs/3`, `docs/4`, `README.md`,
`backend/evals/THANG_DO.md`.
