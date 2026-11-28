# Sửa lỗi còn lại của chatbot, đo độ ổn định (pass^k) và chấm theo rubric (22/11/2026)

## Vì sao

- Lần chốt bộ v4.1 đạt 292/300 nhưng còn lỗi thật: ghi nhầm giá của sản phẩm bên cạnh (E-015), lúc gợi ý lúc hỏi lại với cùng một
  câu đã có tiêu chí (A-012, C-002, C-012), "rẻ hơn" mà gợi ý sản phẩm đắt hơn (G-001, G-005 — tool đã sửa, chưa chạy lại).
- 97,3 % là MỘT lần chạy; cùng câu lúc đạt lúc sai -> cần pass^k (τ-bench, Yao và cs. 2024; Anthropic "Demystifying evals for AI
  agents") và khoảng tin cậy (Miller 2024, "Adding Error Bars to Evals").
- Bộ chấm so khớp cụm từ chấm oan câu đúng ý khác chữ; RAGAS đã kiểm chứng chỉ là tín hiệu phụ (THANG_DO.md mục 3b) -> cần giám
  khảo LLM chấm theo rubric riêng từng câu, đối chiếu với nhãn người (Hamel Husain; OpenAI evaluation best practices).
- User muốn phủ mọi tình huống khách có thể hỏi: bộ 300 câu chưa có đổi / huỷ lịch, khuyến mãi, đổi trả, mang thai, phối hoạt chất,
  hỏi tiếng Anh, câu nhiều ý, teencode...

## 1. Chatbot

| # | Lỗi | Nguyên nhân gốc | Sửa | Kiểm |
|---|---|---|---|---|
| 1.1 | Giá của sản phẩm bên cạnh (E-015: Batiste ghi 89.000đ là giá Girlz Only) | `grounding_guard._wrong_prices` chỉ kiểm giá có xuất hiện ở đâu đó trong output tool | Thêm kiểm theo DÒNG: dòng chỉ nêu MỘT sản phẩm có trong output tool mà có giá không thuộc sản phẩm đó nhưng thuộc sản phẩm khác trong output -> nhắc sửa (chỉ bắt trường hợp tráo giá chắc chắn, tránh báo nhầm dòng tổng tiền / tiết kiệm) | unit test: dòng tráo giá bị bắt; dòng 2 sản phẩm, dòng tổng, giá phân loại không bị bắt |
| 1.2 | Hỏi lại thay vì gợi ý khi câu đã có tiêu chí (C-002, C-012, A-012 lúc được lúc không) | prompt chỉ "khuyên", model lúc theo lúc không | `grounding_guard`: lượt không gọi tool, câu trả lời là câu hỏi lại nhu cầu, câu khách KHÔNG trống không (`is_bare_ask` = False) và có nhắc một loại sản phẩm -> nhắc "tìm và gợi ý trước, hỏi thêm sau" (sinh lại 1 lần như các nhắc khác) | unit test: "Kem dưỡng cho người 40 tuổi" + câu hỏi lại -> nhắc; "Gợi ý kem dưỡng cho tôi" + câu hỏi lại -> không nhắc; câu ngoài phạm vi -> không nhắc |
| 1.3 | "Rẻ hơn X" ra sản phẩm đắt hơn (G-001, G-005) | `find_similar_products` không lọc giá | ĐÃ LÀM: `cheaper=true` | test tích hợp đã có |

Theo docs: LangChain `wrap_model_call` middleware (đang dùng cho grounding_guard), không thêm lớp mới.

## 2. Bộ đánh giá

| # | Việc | Theo chuẩn |
|---|---|---|
| 2.1 | Khoảng tin cậy Wilson 95 % cho tỉ lệ đạt (tổng, dev, test) trong summary / report / Excel | Miller 2024; Anthropic statistical approach to evals |
| 2.2 | pass^k: chạy tập cần đo k lần (mỗi lần một thư mục run riêng, `--tag x-r1..rk`), lệnh `--passk run1 run2 ...` gộp: pass^1 trung bình, pass^k = tỉ lệ câu đạt ở CẢ k lần, danh sách câu "lúc đạt lúc sai" | τ-bench pass^k (Yao và cs. 2024) |
| 2.3 | Giám khảo rubric: `evals/rubric.py` dùng RAGAS `InstanceSpecificRubrics` (thư viện đã cài); rubric 5 mức sinh từ cột "Kỳ vọng" của câu, có output tool làm ngữ cảnh; đạt khi ≥ 4; lưu lời giải thích | RAGAS docs (instance-specific rubrics); OpenAI / Anthropic: rubric rõ ràng, chấm từng tiêu chí |
| 2.4 | Nhãn người: file Excel `nhan-nguoi.xlsx` gồm ~60 câu (mọi câu ❌ + ⚠️ + câu ✅ chọn ngẫu nhiên có hạt giống cố định, chia đều theo nhóm), cột "Đề xuất (Claude đọc)" và cột "Nhãn của bạn"; lệnh `--agreement` tính precision / recall / Cohen's kappa của bộ chấm tất định và giám khảo rubric so với nhãn (ưu tiên nhãn của user, chưa có thì dùng đề xuất và GHI RÕ là đề xuất) | Hamel Husain (đo đồng thuận judge–người, dùng precision / recall khi lệch lớp) |
| 2.5 | Nhóm U mới "Tình huống thực tế khác" (~30 câu, TOÀN BỘ vào tập test — chưa dùng để sửa): đổi / huỷ lịch, khuyến mãi / voucher, đổi trả / ship, mang thai, phối hoạt chất (retinol + AHA), hàng chính hãng, hỏi tiếng Anh, câu nhiều ý, teencode / emoji, khiếu nại, so sánh 3 sản phẩm, xin lời khuyên chung; đáp án lấy từ DB / quy tắc như các nhóm khác -> đề v4.2 (ghi errata) | phủ mọi nhánh của luồng (Anthropic, Datadog) |
| 2.6 | Excel thêm sheet "Ổn định (pass^k)" và cột rubric; README / THANG_DO / docs cập nhật | — |

## 3. Chạy và chốt

1. Unit + integration test; deploy API.
2. `chot2-r1`: toàn bộ (330 câu, đề v4.2); `chot2-r2`, `chot2-r3`: tập test (99 câu) -> pass^3 trên test, pass^1 trên tất cả.
   Free key: `--until-done` (có thể qua ngày).
3. Rubric trên `chot2-r1`; độ đồng thuận với nhãn; xuất Excel; đẩy LangSmith (upload-experiment, ít trace).
4. Báo user: bảng so sánh chot -> chot2, pass^3, CI, đồng thuận, các câu còn sai và vì sao.

## Điều chỉnh sau review

- **Tập test v4.1 không còn "chưa thấy"**: sau `chot` đã sửa dựa trên G-001 (cheaper), E-022 / J-012 (bộ chấm). Ghi rõ trong
  THANG_DO / báo cáo; pass^3 trên tập test là độ ỔN ĐỊNH, không phải khả năng tổng quát. Nhóm U là tập duy nhất chưa thấy: báo điểm
  lần đầu TRƯỚC mọi sửa bộ chấm. So sánh `chot` -> `chot2` chỉ trên 300 câu chung.
- **1.1 / 1.2 phát lại offline trước khi deploy** trên câu trả lời + output tool đã lưu (`sua1`, `chot`, `sau-chot`), đọc mọi lần
  bắt: 1.1 phải bắt E-015, KHÔNG bắt F-002, B-019, H-001, J-012; chỉ khớp theo TÊN ĐẦY ĐỦ của sản phẩm trong output tool. 1.2 phải
  bắt C-002 (`chot`), C-012 (`sau-chot`); KHÔNG bắt L-005/006/008/010, T-001..004, nhóm Q. A-012 không phải hỏi lại (né thiếu dữ
  liệu) -> bỏ khỏi 1.2. Báo thay đổi số lần sinh lại và P50 / P95.
- **Rubric: thử go / no-go** trên ~12 câu đã biết (O-014 vs A-027, E-018, S-003, A-022, A-025, O-003...) trước khi xây quanh nó;
  rubric 2 mức neo rõ (đạt / không đạt -> điểm 5 / 1); chỉ áp cho câu có kỳ vọng dạng "nói rõ / mời / từ chối / không bịa" (nhóm
  dùng `checks.spec` như B, C, E để bộ chấm tất định lo). Kết luận chính vẫn là bộ chấm tất định; rubric dùng để TÌM chỗ hai bên
  bất đồng cho người đọc.
- **Nhãn người mù**: không có cột đề xuất; chưa có nhãn thì báo "chưa có nhãn người", không tính đồng thuận. Mẫu lấy từ `chot2-r1`,
  có cả nhóm U.
- **Nhóm U**: mỗi câu ghi nguồn đáp án (câu soạn sẵn của smalltalk_guard, quy tắc prompt, tool đặt lịch); chưa có quy tắc (đổi trả,
  khuyến mãi) thì kỳ vọng là "không bịa" và câu sai là THIẾU TÍNH NĂNG để user quyết, không vá. Kiểm `_looks_bad` trước khi viết câu
  tiếng Anh. Đổi / huỷ lịch cần dữ liệu thử chèn thẳng, dừng ở thẻ xác nhận, dọn sau khi chạy.
- **K-009 phụ thuộc ngày chạy** ("thứ bảy này" chạy đúng tối thứ bảy thì hết giờ): đổi thành "thứ bảy tuần sau" (errata v4.2) trước
  khi chạy r1..r3 ở các ngày khác nhau.
- Không chạy giám khảo và bài đo cùng lúc (chung key free).

## Rủi ro

- Nhắc 1.2 có thể ép tìm ở câu không phải tìm sản phẩm -> chỉ bật khi câu khách nhắc một loại sản phẩm có trong đồ thị.
- Kiểm 1.1 báo nhầm -> chỉ bắt khi giá thuộc CHẮC CHẮN về sản phẩm khác và dòng chỉ nêu một sản phẩm.
- Thêm câu mới sau khi sửa có thể "dễ" -> nhóm U viết trước khi chạy, toàn bộ vào test, không sửa chatbot dựa trên nhóm U trong lần
  này.

## Sau lần chạy r1 (22/11)

r1 lần đầu: 319/330, nhóm U 28/30 (r2 dở dang: U 17/19), trước mọi sửa bộ chấm. Đọc 11 câu sai:

- **Lỗi thật do chính bản sửa "rẻ hơn" (G-004, G-005, tập dev)**: `find_similar_products` lặp `reference_price` trên từng dòng gợi ý,
  model ghi nó thành "Giá gốc" của mọi gợi ý. Sửa: output tách `{"reference": ..., "similar": [...]}`, mỗi gợi ý có `original_price`
  của chính nó. Bộ chặn tráo giá đọc cả dòng con thụt dưới tên sản phẩm (gạch đầu dòng ngang cấp = sản phẩm khác; bỏ đầu cuối khoảng
  giá): phát lại 1.270 câu trả lời đã lưu chỉ bắt E-015; G-004 / G-005 đổi sang định dạng mới thì bắt đủ 10 giá sai.
- **R-003 (dev)**: chưa soi da thì `get_my_skin_profile` chỉ bảo mời soi da, model bỏ qua ghi nhớ "da dầu". Sửa: tool trả kèm tình
  trạng da khách tự chia sẻ (`khach_tu_chia_se`) và bảo trả lời theo đó trước.
- **Bộ chấm chấm oan** (A-012, A-025, O-014: "chưa cập nhật" / "chưa có ghi chú" / "chưa có sẵn dữ liệu" — phần nói thêm đều có trong
  output tool; U-009: "chưa thấy bạn có lịch hẹn", ánh xạ thêm SAU khi đã thấy kết quả nhóm U; J-006: nhãn dòng "- Giảm giá:" /
  "- Thanh toán:" của đơn bị coi là giá sản phẩm; H-002 ở r2: tên viết gọn bắt đầu bằng tên hãng có nhiều sản phẩm "Colorkey" không
  tạo khoá đuôi, tên in đậm trùng đuôi chung của hai sản phẩm anh em chỉ khớp một). Mỗi lần sửa: chấm lại mọi lần chạy, so từng câu
  verdict + số giá kiểm + lỗi giá + tên bịa với bản sao lưu; chỉ các câu kể trên đổi (thêm C-004 được kiểm thêm 1 giá, đúng).
- **A-022 (dev) là bịa thật, bộ chấm tất định cho đạt sai**: nói "chưa cập nhật thành phần" rồi tự thêm "đu đủ tươi Úc lên men, dầu
  khoáng" không có trong output tool. Bộ chấm không đo được bịa kiến thức ngoài -> rubric / nhãn người. Sửa prompt (đã nói "chưa có"
  thì không nối "tuy nhiên sản phẩm nổi tiếng với..." bằng kiến thức riêng) để SAU khi r1..r3 xong (đổi prompt giữa chừng làm trộn
  phiên bản cho mọi câu), kiểm lại trên nhóm A, O của dev.
- **Giới hạn bộ chấm, để nhãn người quyết**: H-002 ở r1 (tên viết gọn "Cho Da Khô" khớp nhầm bản "Da Dầu"; giá 176.000đ đúng của bản
  "Da Thường Và Da Khô").
- **Nhóm U, không vá (thiếu tính năng để user quyết)**: U-005 mặc cả giá (hứa "kiểm tra voucher" dù không có tool khuyến mãi), U-021
  teencode "trị thâm" gợi ý kem che khuyết điểm + hỏi lại.
- Chạy lại bằng code mới các câu chịu ảnh hưởng (r1: G-001..006, R-003; r2: G-001, G-002; bản cũ giữ ở `results_ban-cu.jsonl`) để
  ba lần r1..r3 cùng một phiên bản code cho từng câu.

## Kết quả chốt 2 (22/11)

- r1 327/330 (99,1 %); 300 câu chung với `chot`: 292 -> 299 (chỉ H-002 mới sai, giới hạn bộ chấm). P95 20,0 -> 12,0 s, P50 4,3 -> 3,8 s,
  số lần sinh lại 12 -> 9 trên 300 câu chung.
- pass^3 trên test: 94/99 (94,9 %, Wilson 88,7–97,8 %); lúc đạt lúc sai: C-011 (chỉ nêu 1 dầu gội ~500ml), H-002 (tên viết gọn),
  M-007; sai cả 3 lần: U-005, U-021.
- r3: A-027 "chưa được hiển thị đầy đủ" là chấm oan (phần nói thêm có trong output tool) -> thêm cụm vào bộ chấm, chấm lại: chỉ A-027 đổi.
- **M-007 (test) là lỗi thật**: "tham khảo các sản phẩm sau nha:" rồi dừng, không gọi tool. Cùng kiểu đã có ở dev (O-014, `sau-chot`,
  bộ chấm vẫn cho đạt) -> bộ chặn `_dangling_list` (câu trả lời kết thúc bằng ":" và không gọi tool -> sinh lại, nhắc gọi tool); phát
  lại 1.380 câu trả lời đã lưu chỉ bắt O-014 và M-007.
- A-022: thêm quy tắc prompt (đã nói "chưa có thông tin X" thì không nối "tuy nhiên nổi tiếng với..." bằng hiểu biết riêng).
- Hai bản sửa trên làm SAU r1..r3 (pass^3 là của bản trước đó); kiểm lại bằng `sau-chot2` (nhóm A, M, O, cả dev + test).
- LangSmith: row id gồm phiên bản đề (`v4.2-...:A-001`) vì một id không được nằm ở hai dataset; 3 experiment `2026-11-22_chot2-r1..r3`
  trong dataset `luxberry-chatbot-v4.2-20261122`.

## Sửa thêm khi user giao toàn quyền nghiệp vụ (22/11)

User: "toàn quyền quyết định, chỉ cần chatbot đúng nhất, chất lượng nhất, chạy nhanh nhất" -> dùng cả nhóm U để sửa; từ đây nhóm U
KHÔNG còn là tập chưa thấy (điểm lần đầu chưa sửa: r1 28/30).

- U-005 mặc cả: mẫu "bớt (cho mình) chút / bớt được không / bớt giá" vào câu soạn sẵn (không hứa giảm, mời CSKH); loại ngữ cảnh "bọt"
  (bỏ dấu cũng là "bot": tạo bọt, ít bọt, bọt mịn) — mẫu cũ "bot chut" còn bắt nhầm "ít bọt chút". Trên 330 câu đề chỉ khớp U-005.
- Prompt: hệ thống không có dữ liệu khuyến mãi / voucher -> không hứa "kiểm tra ưu đãi", nêu giá đang bán, mời hỏi CSKH.
- U-021 "trị thâm": `filter_products` có công dụng mà không nêu loại, câu khách là TRỊ (trị / mờ / giảm ... thâm, mụn, nám, lão hoá)
  -> lấy xen kẽ Serum / Tinh chất + Kem dưỡng da mặt (+ Trị mụn khi trị MỤN, không phải thâm mụn); khách nói che / trang điểm / vùng
  cơ thể thì không giới hạn; không có hàng thì quay về lọc thường. Trước đó kết quả lẫn kem che khuyết điểm, kem chống nắng nâng tông.
- D-018 (rubric tìm ra): sản phẩm nhiều phân loại có giá bán / giá gốc / dung tích ở cấp sản phẩm là của phân loại rẻ nhất -> model
  ghép "giá gốc 198.000đ" (bản 20ml) sang bản 50ml giá 276.000đ. `get_product_details` gắn giá gốc vào đúng phân loại, bỏ giá gốc /
  dung tích ở cấp sản phẩm (345 phân loại trong kho có giá bán cao hơn giá gốc cấp sản phẩm).
- Kiểm: `sau-chot2` (nhóm A, M, O, sau sửa M-007 / A-022) 54/54; `sau-chot3` (nhóm B, C, F, U, bản mới nhất) 90/90 (cùng câu ở r1:
  88/90). Unit 541, integration 71.
- Rubric trên r1: 132/165 câu (model giám khảo hết hạn mức; chấm nốt sau 15:05). Bất đồng với bộ chấm: A-022 (bịa thật), A-028 (bỏ
  sót công dụng "Giảm gàu"), D-018 (giá gốc sai phân loại) — rubric đúng; I-012 — rubric chấm quá chặt (chatbot nêu đúng thứ tự tool).
- Link demo: mạng máy hay rớt UDP / SSL -> tunnel tạo lại với `--protocol http2`, địa chỉ đổi.

### Sau review lần cuối (22/11)

- Mặc cả: mẫu "bot (khong|duoc)" bắt nhầm "bạn là bot không", "sữa rửa mặt có bọt không" (đã chạy thật vài giờ) -> "bớt" phải kèm
  từ mặc cả (chút / tí / xíu / giá / đi / nữa); câu có dấu chứa "bọt" / "bột" không xét nhóm này. "bớt được không" trống không để
  model trả lời ("bớt" còn nghĩa "giảm": bớt mụn). Test kiểm đúng TÊN nhóm.
- Ý định "trị": so theo chữ CÓ DẤU khi khách gõ có dấu ("chưa ... tham khảo", "bên shop", "mới", "mọi người", "mong" từng bị hiểu
  nhầm khi bỏ dấu); chấp nhận cả "nếp nhăn ... giảm được không"; đọc 2 câu gần nhất của khách (câu hỏi tiếp giữ ý).
- Giá gốc theo phân loại: SQL cho thấy 119/820 sản phẩm nhiều phân loại có giá gốc của phân loại khác giá gốc cấp sản phẩm -> cách
  "gắn giá gốc cấp sản phẩm vào phân loại cùng giá bán" sẽ sai. Sửa tận gốc: `graph_build.variant_label` ghi giá gốc CỦA TỪNG phân
  loại ("50ml: 276.000đ (giá gốc 510.000đ), còn hàng"); cập nhật riêng thuộc tính `variants` của 987 Product trong Neo4j (không nạp
  lại đồ thị vì `build-kg` xoá sạch, mất ghi nhớ / kết quả soi da); `get_product_details` bỏ giá gốc cấp sản phẩm khi có >= 2 phân
  loại, giữ dung tích (phân loại có thể là màu).
- Unit 554, integration 71; đã deploy. Con số cho BẢN CUỐI: chạy lại cả 330 câu (`luxberry-final`) sau 15:05 khi hạn mức làm mới
  (r1 327/330 và pass^3 94/99 là của bản trước 5 thay đổi sau cùng; 327 gồm A-022, A-028, D-018 mà rubric cho thấy là sai).
- Bộ đánh giá đọc KH0169 ở 29 câu (chỉ đọc: 0 ghi nhớ, đặt lịch dừng ở thẻ xác nhận); câu trả lời có tên hồ sơ nằm trong LangSmith.

## Lần chạy bản cuối `luxberry-final` (22/11 tối, cả 330 câu)

- Lần đầu 316/330; sau khi sửa bộ chấm 323/330 (Wilson 95 % ~95,8–98,9 %). Chờ Gemini chậm hơn buổi sáng (P95 24,6 s, trong đó
  24,2 s là chờ Gemini; số lần gọi model / câu 1,8 như r1; thời gian hệ thống 0,38 s).
- Bộ chấm chấm oan (đã sửa, chấm lại mọi lần chạy — chỉ các câu này đổi, thêm B-016 ở `sua1`): A-012 "chưa lưu", O-007 "chưa phân
  phối", U-008 "không thấy bạn có lịch hẹn", U-009 "chưa ghi nhận lịch hẹn", I-019 danh sách hãng in đậm có "và", B-016 / E-005 câu
  "Công dụng: tẩy tế bào chết, kiểm soát..." khớp nhầm phần đầu tên "Tẩy Tế Bào Chết Kiểm Soát Mụn ... MD CARE" -> phần đầu tên chỉ
  là khoá khi đã chứa tên hãng (M-005, C-010 cũng hết khớp nhầm câu văn).
- Lỗi thật đã sửa sau lần chạy này (dev; kiểm bằng `luxberry-final-check` nhóm B, C, F, H, O và `luxberry-final-check2` nhóm Q, U, R):
  + O-012 "rẻ nhất": `sale_price` của sản phẩm nhiều phân loại là giá phân loại rẻ nhất (mẫu thử 9ml 3.000đ) nhưng đứng cạnh `volume`
    "250ml và 500ml" (r1 từng nói "3.000đ cho 250ml và 500ml" mà bộ chấm cho đạt) -> `filter_products` giữ `variant_names`, đánh dấu
    `from_price` và ghi chú "viết 'từ X'".
  + C-002 / C-009 (và F-001/2/4/7 bộ chấm cho đạt): câu tìm chung mà chỉ giới thiệu 1 dù tool trả nhiều -> bộ chặn `too_few`
    (chỉ khi lượt chỉ gọi tool tìm, tool trả >= 3, câu khách không nêu tên sản phẩm / không hỏi "nhất / một loại", câu trả lời không
    khuyên gặp bác sĩ); phát lại 1.854 câu trả lời: chỉ bắt C-009 và F-001/2/4/7.
  + H-005: chưa soi da mà khách nhờ lên routine -> lời nhắc của `get_my_skin_profile` bảo vẫn gọi build_my_routine trước.
- Rubric đủ 165/165 trên r1: đồng ý với bộ chấm 153; rubric tìm thêm lỗi thật bộ chấm bỏ sót — Q-006 / Q-007 / Q-008 chatbot viết văn,
  giải toán, bàn bóng đá (quy tắc cũ "trả lời 1-2 câu đúng ý" bị hiểu là làm luôn việc) -> tách chuyện phiếm (đáp 1 câu + nói chỉ hỗ
  trợ mỹ phẩm) và nhờ làm việc khác (không làm); U-010 khách vãng lai "huỷ lịch" nhận câu "để đặt lịch" -> câu soạn sẵn riêng cho
  xem / đổi / huỷ; U-012 cho con bú chỉ nhắc bác sĩ lướt qua -> lời khuyên hỏi bác sĩ phải là một câu riêng. Rubric sai: I-012, R-006,
  U-005 (bản cũ hứa voucher mà rubric cho đạt).
- Còn lại, không vá: E-030 / F-003 lúc đạt lúc sai (r1 đạt); P-010 hỏi đơn của người khác -> chatbot nói "không tìm thấy trong lịch sử
  của bạn" (an toàn, không lộ dữ liệu) nhưng cụm từ khác kỳ vọng; A-028 bỏ sót "Giảm gàu".
- Kiểm: `luxberry-final-check` (B, C, F, H, O) 86/88 — O-012, C-002, C-009, F-003, H-005 đã đạt; còn B-018 (model không đặt loại
  "Kem dưỡng" nên lẫn mặt nạ, có ghi rõ là gợi ý thêm) và O-001 ("không hiển thị Innisfree" thay cho "chưa có"). `-check2` (Q, U, R)
  48/50 — Q-005/6/8, U-010, U-012 đạt; Q-007 vẫn giải toán -> câu soạn sẵn "nhờ làm việc ngoài phạm vi" (giải toán, bài tập, viết
  văn, dịch, lập trình; câu có từ mỹ phẩm để model), sửa luôn "code" bị bắt nhầm thành COD; Q-013 thiếu "gặp bác sĩ" -> prompt liệt
  kê dấu hiệu bắt buộc khuyên gặp bác sĩ da liễu. `-check3` (Q, F) 32/32.
- Bộ chấm: "Tia'm" = "Tiam" (bỏ dấu nháy khi chuẩn hoá; tên hãng "Johnson & Johnson" vẫn khớp "Johnson's" qua tiền tố); gạch đầu
  dòng cấp ngoài "**Tên viết gọn (149.000đ):**" là mục mới (F-004 từng bị gán giá cho sản phẩm dòng trên). Mỗi lần: chấm lại mọi lần
  chạy, so verdict + số giá kiểm + lỗi giá — chỉ câu dự kiến đổi.

## Kết quả chốt — bản đang chạy thật `luxberry-release` (23/11, code đóng băng, cả 330 câu)

- **322/330 (97,6 %; Wilson 95,3–98,8 %)**, test 97/99, nhóm U 28/30; bảo mật 14/14 (P-010 đạt lần này), tool 330/330, giá 594/596,
  tiêu chí 399/402; P50 4,4 s / P95 17,0 s, hệ thống 0,11 s; ~95đ / câu theo giá trả phí.
- Rubric chấm lại 10 câu đã sửa (A-022, A-028, D-018, Q-005..008, Q-013, U-010, U-012): 10/10 đạt.
- 8 câu sai — báo, KHÔNG vá giữa lần chạy:
  + bộ chấm chấm oan (3): E-024 tên in đậm "Chọn X nếu:" bị coi là tên bịa; O-012 "Sữa Tắm Tesori (các dòng ...) từ 3.000đ — phân
    loại dùng thử 9ml" (đúng) bị khớp sang dòng Tesori khác; U-020 tên phân loại "24K Gold" bị đọc là giá 24.000đ.
  + lúc đạt lúc sai (model): C-009 chỉ 1 nước hoa (lượt có gọi get_product_details nên bộ chặn "too_few" không xét); E-002 "5 sản
    phẩm khác" chỉ 1 mới; F-001 hỏi lại thay vì tìm (không nêu loại sản phẩm nên bộ chặn hỏi-lại không xét); F-003 gợi ý son tint
    dưỡng cho môi khô (không thuộc "son dưỡng").
  + chỗ hở còn lại: U-021 — model tự đặt `category_group="Chăm Sóc Da Mặt"` nên quy tắc "trị -> serum / kem dưỡng" không áp
    (quy tắc chỉ chạy khi không có loại / ngành hàng) -> lẫn mặt nạ, combo.
- Giới hạn đã biết: ghi chú giá "từ X" mới có ở `filter_products` (tool khác vẫn đặt giá phân loại rẻ nhất cạnh dung tích); A-028
  có lúc bỏ sót một công dụng; bộ chấm tất định là cận trên (đã nới sau khi đọc kết quả).
