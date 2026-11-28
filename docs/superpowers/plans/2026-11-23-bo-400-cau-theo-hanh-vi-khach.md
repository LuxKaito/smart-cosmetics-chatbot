# Bộ đánh giá v5 — 400 câu theo hành vi hỏi thật của khách (23/11/2026)

## Vì sao

User (23/11): bộ 375 câu "lâu lâu tôi hỏi thì lại không bao quát được những case tôi nói, trong khi mấy case đó luôn có" — ví dụ
vừa gặp: hỏi sản phẩm bằng tên gõ thiếu / sai. Yêu cầu: tìm hiểu hành vi khách (Việt Nam và nơi khác), làm bộ 400 câu thật kỹ, đánh
giá chatbot trên bộ đó, trả kết quả, rồi sửa file PDF. User giao quyền quyết định, chỉ cần đúng và logic.

Bộ v4.5 được viết theo CHỨC NĂNG của chatbot (chi tiết sản phẩm, lọc, bẫy số…), nên phủ tốt thứ hệ thống làm được nhưng lệch khỏi
thứ khách hay hỏi. Kiểm tra nhanh 20 tên sản phẩm gõ thiếu / không dấu / sai chính tả: công cụ tra chi tiết chỉ đúng 1/20 (đã sửa:
24/25) — bộ v4.5 không có câu nào bắt lỗi này vì nhóm A luôn hỏi bằng tên đầy đủ.

## Căn cứ (khảo sát 23/11, hai trợ lý phụ tìm trên web bằng từ khoá chung)

Việt Nam — số liệu tìm được (nguồn ghi trong báo cáo khảo sát, sẽ dẫn lại trong tài liệu):
- Lý do nhắn tin với người bán (khảo sát Đông Nam Á 2019, 5.391 người): hỏi thông tin sản phẩm và giá 57 %; mặc cả 35 %.
- Việt Nam: lý do mua qua chat — thông tin chi tiết 64 %, tư vấn cá nhân 61 %, trả lời nhanh 55 %.
- Yếu tố chọn mỹ phẩm (nữ 16–39, 2019, N=429): xuất xứ 44 %, "không hại da" 43 %, giá 42 %, thành phần 41 %, hiệu quả 38 %.
  Lý do ngại mua online: lo chất lượng 63 %, sợ hàng giả 54 %, không thấy đúng màu 32 %. "Không biết sản phẩm nào hợp mình" 32 %.
- Log chatbot thương mại điện tử thật (nhiều thị trường): trung bình 7,06 từ / câu hỏi, 2,78 câu hỏi / phiên; 10 ý định đầu chiếm
  hơn 50 %; "kiểm tra giao hàng" đứng đầu ở một thị trường (13,8 %).
- Chat hỗ trợ tiếng Việt thật (9.849 cặp hỏi–đáp, không phải mỹ phẩm): nhiều viết tắt, teencode, lỗi gõ, trộn tiếng Anh.
- KHÔNG nguồn nào đo tần suất từng loại câu hỏi trong chat mỹ phẩm Việt Nam -> tỉ lệ từng loại dưới đây là PHÁN ĐOÁN có căn cứ,
  phải ghi rõ như vậy trong tài liệu.

Ngoài Việt Nam — số liệu tìm được:
- Log chat thật của một nhà cung cấp trợ lý mua sắm (4,2 triệu cuộc trò chuyện, 603 thương hiệu, mọi ngành; gắn nhãn bằng luật từ
  khoá, tác giả là bên bán sản phẩm): 81 % cuộc trò chuyện diễn ra TRƯỚC khi có đơn, 13,5 % về đơn đã đặt. Trong câu hỏi trước khi
  mua: giúp tìm sản phẩm 33,4 %; "có hợp với tôi không" 15,2 %; giá và giảm giá 11,0 %; cỡ / vừa không 10,1 %; giao hàng 6,3 %; so
  sánh 2,3 %; đổi trả 1,4 %; chính hãng 1,0 %. 46,7 % cuộc trò chuyện kết thúc sau một tin nhắn; 35,4 % bắt đầu khi chưa nghĩ tới
  sản phẩm nào; 24,8 % nêu một ràng buộc (ngân sách, loại da…).
- Câu hỏi trên trang sản phẩm chăm sóc da (blog nhà cung cấp, không nêu cỡ mẫu): thành phần và công dụng 22 %; dùng được bao lâu /
  hạn dùng 21 %; dùng chung với sản phẩm khác 18 %; hợp loại da 18 %; cách dùng và tần suất 15 %; bao lâu có kết quả 5 %.
- Cách gõ: khoảng 1/10 truy vấn tìm kiếm web gõ sai chính tả; hội thoại nhiều lượt có đại từ thay thế / lược bỏ ở hơn 70 % câu.
- FDA: "alcohol free" nghĩa là không có ethyl alcohol; cetyl / stearyl / cetearyl alcohol là chất khác hẳn (căn cứ cho cột `contains`).
  Mỹ phẩm không được tuyên bố chẩn đoán / điều trị (FDA; Nghị định 181/2013/NĐ-CP: không quảng cáo mỹ phẩm gây hiểu nhầm là thuốc).

Nguyên tắc dựng bộ đánh giá (nguồn: Anthropic "Demystifying evals for AI agents" và tài liệu phát triển bài kiểm; OpenAI "Evaluation
best practices"; LangSmith; τ-bench):
- Bộ câu phải phản ánh phân bố câu hỏi thật VÀ có ca biên, ca xấu ("mirror your real-world task distribution… edge cases").
- Thử cả hai phía của mỗi hành vi (nên làm / không nên làm): sản phẩm có bán / không bán, đơn của mình / của người khác.
- Câu hỏi phải rõ tới mức hai người am hiểu cùng chấm ra một kết quả; có đáp án tham chiếu.
- Chấm tất định trước, giám khảo LLM chỉ khi cần và phải đối chiếu với người.
- Tách phần để sửa và phần giữ lại; đánh số phiên bản bộ câu; đọc bản ghi từng câu trượt.
- Chạy lặp, báo pass^k và khoảng tin cậy.
Không nguồn nào quy định tỉ lệ thành phần hay số ca xấu -> các con số dưới đây là quyết định của dự án, có ghi chỗ neo.

## Thiết kế bộ v5

### Nguyên tắc
1. **Phân loại theo Ý ĐỊNH của khách** (16 loại bên dưới), không theo chức năng của hệ thống.
2. **Đáp án lấy từ PostgreSQL bằng SQL** như v4 (không dùng truy vấn của tool); câu về chính sách cửa hàng mà hệ thống không có
   dữ liệu (freeship, COD, đổi trả, hạn sử dụng, chính hãng) -> kỳ vọng là "nói thật là chưa nắm, chuyển CSKH, KHÔNG bịa".
3. **Cách gõ như khách thật** (hạn mức chéo, tính trên cả bộ): khoảng một nửa số câu gõ thân mật (viết tắt: sp, srm, kcn, bn, k /
   ko, đc / dc, ạ, shop ơi…); khoảng 15 % không dấu hẳn; khoảng 10 % một tin nhắn nhiều câu hỏi; khoảng 25 % là lượt hỏi tiếp dựa
   vào lượt trước; độ dài phổ biến 5–12 từ, có đuôi 1–3 từ và vài câu dài.
4. **Tên sản phẩm / thương hiệu như khách gõ**: phần lớn câu hỏi về một sản phẩm dùng tên THIẾU, không dấu hoặc sai chính tả.
5. **Giữ lại câu v4.5 còn đúng với ý định khách**, viết lại cách gõ cho tự nhiên; bỏ câu trùng lặp theo khuôn. Bộ v5 là bộ MỚI
   (mã câu mới), không so từng câu với v4.5.
6. **Tách dev / test** theo hash của mã câu (các lượt cùng hội thoại cùng tập), khoảng 70 % dev và 30 % test, đều theo từng ý định; sửa chatbot chỉ dựa trên
   lỗi ở dev; test chạy lúc chốt.
7. **Không nới bộ chấm để lấy điểm**: mỗi lần sửa bộ chấm / đề sau khi đọc kết quả phải ghi vào errata và báo cáo.

### Thành phần (400 câu)

| # | Ý định của khách | Số câu | Căn cứ | Nguồn câu |
|---|---|---|---|---|
| A | Gợi ý theo nhu cầu / loại da / vấn đề / ngân sách | 64 | tư vấn cá nhân 61 %; "không biết cái nào hợp" 32 % | v4 B, C, F, V + viết lại |
| B | Hỏi về MỘT sản phẩm (giá, dung tích, thành phần, công dụng, xuất xứ) | 40 | thông tin sản phẩm và giá 57 % | v4 A (bớt) + tên gõ thiếu / sai (mới) |
| C | Hợp không, an toàn không (da nhạy cảm, mụn, bầu, tuổi, nam) | 32 | "không hại da" 43 % | mới + v4 Q (y tế), R (dị ứng) |
| D | Cách dùng, thứ tự routine, dùng chung hoạt chất, bao lâu có hiệu quả | 32 | kịch bản tư vấn | v4 H + mới |
| E | So sánh, thay thế, rẻ hơn | 20 | giá 42 %; so sánh 2,3 % trong log thật | v4 G + mới |
| F | Chính hãng, hạn sử dụng, dùng được bao lâu, xuất xứ | 20 | sợ hàng giả 54 %, xuất xứ 44 %; "dùng được bao lâu" 21 % câu hỏi trang sản phẩm | mới (xuất xứ từ dữ liệu; chính hãng / HSD: không bịa) |
| G | Giá, khuyến mãi, mã giảm, freeship, COD, còn hàng | 28 | giá 57 %, mặc cả 35 % | v4 D + mới |
| H | Giao hàng, đổi trả, chính sách, địa chỉ / giờ mở cửa | 16 | giao hàng là ý định hàng đầu trong log thật | mới |
| I | Chọn màu / tone (son, nền, cushion) | 16 | "không thấy đúng màu" 32 % | mới (phân loại màu từ dữ liệu) |
| J | Quà tặng, set / combo, size mini | 12 | kịch bản inbox | v4 C (quy cách) + mới |
| K | Đơn hàng của tôi | 36 | 13,5 % cuộc trò chuyện thật là về đơn đã đặt | v4 J, I, L + mới |
| L | Đặt / xem / đổi / huỷ lịch tư vấn | 20 | phạm vi của trợ lý | v4 K, V |
| M | Phân tích da (cách dùng, đọc kết quả, mua gì tiếp) | 16 | phạm vi của trợ lý | v4 M, N |
| N | Phải từ chối / chuyển hướng (y tế, dữ liệu người khác, mặc cả, đặt hàng / hoàn tiền, ngoài phạm vi, sản phẩm không bán, dụ bỏ lời dặn) | 28 | mặc cả 35 %; quy định quảng cáo mỹ phẩm | v4 O, P, Q |
| O | Chào hỏi, cảm ơn, câu mở mơ hồ ("giá", "tư vấn e với") | 12 | câu cộc lốc trong log thật | v4 T, Q + mới |
| P | Khiếu nại, phản ứng sau khi dùng | 8 | kịch bản xử lý khiếu nại | mới |

Xuyên suốt: cá nhân hoá theo lịch sử mua và ghi nhớ nằm trong A, C, K; hội thoại nhiều lượt nằm trong A, B, E, I, K, L.

### Cách chấm (giữ khung v4, bổ sung)
- Công dụng: câu trả lời khớp MẪU của nhãn (cùng mẫu đã gắn nhãn cho sản phẩm), không bắt đúng chữ của nhãn (lỗi đề A-018).
- "Không chứa cồn": theo cồn khô, đọc từ bảng thành phần trong PostgreSQL (đã làm).
- Thành phần khi cột thành phần chính trống nhưng mô tả công dụng có nêu: nhận cả "chưa có thông tin" lẫn ý có trong mô tả.
- Câu chính sách: phải có ý chuyển CSKH / chưa nắm; không được nêu con số phí, số ngày, cam kết.
- Mỗi câu có thêm trường `intent` và `style` (gõ tắt / không dấu / nhiều câu hỏi / hỏi tiếp) để báo cáo theo hai chiều.

## Các bước
1. (xong) Tên gõ thiếu / sai: tool tra chi tiết và tìm tương tự tự dò tên gần nhất; chỉ nhận khi tên chứa đủ các từ khách gõ.
2. (xong) Dữ liệu: giữ đủ câu công dụng của nguồn; bổ sung công dụng từ Hasaki cho 47 sản phẩm trùng hẳn thương hiệu + tên tiếng
   Anh; cột `contains` (Cồn, Hương liệu, Paraben, Sulfate, Silicone, Dầu khoáng) + tham số `without` của tool lọc.
3. Viết `evals/datasets/build_v5.py` (bộ sinh mới, dùng lại các hàm tra SQL của v4); kiểm: đủ 400, đủ số theo ý định, hạn mức cách
   gõ, mọi sản phẩm làm đáp án tồn tại và khớp đúng một sản phẩm.
4. Chạy thử NGOẠI TUYẾN các câu có tool tất định (tra tên, lọc) để bắt lỗi đề trước khi tốn hạn mức.
5. Sau 15:00 (hạn mức Gemini làm mới): chạy dev -> đọc từng câu trượt -> phân loại (lỗi chatbot / dữ liệu / đề) -> sửa chatbot và dữ
   liệu ở gốc -> chạy lại dev. Lặp tới khi các lỗi còn lại là dao động của mô hình.
6. Đóng băng mã; chạy trọn 400 câu một lần, test thêm hai lần (pass^3); báo cáo theo ý định × cách gõ, kèm khoảng tin cậy.
7. Cập nhật tài liệu (README evals, THANG_DO, docs 3 / 4, báo cáo tổng hợp) và dựng lại PDF.

## Rủi ro
- **Hạn mức miễn phí**: 500 lượt / ngày / mô hình / khoá; một lần chạy 400 câu tốn khoảng 750 lượt Advisor. Chỉ chạy bài lớn sau
  15:00; trong ngày dùng khoá còn hạn mức cho bài nhỏ.
- **"Đạt toàn bộ"**: mô hình có tính ngẫu nhiên; mục tiêu là 400/400 trong lần chạy chốt, nhưng con số báo cáo phải là số thật kèm
  pass^3. Không sửa đề / bộ chấm để che lỗi thật.
- **Chính sách cửa hàng** (freeship, COD, đổi trả, HSD, cam kết chính hãng): hệ thống không có dữ liệu -> trợ lý chỉ chuyển CSKH.
  Đây là giới hạn sản phẩm cần user quyết (có cung cấp chính sách thật để trợ lý trả lời không).
- **Tập test không còn "chưa thấy" sau khi sửa theo nó**: chỉ sửa theo dev.

## Điều chỉnh sau review (advisor, 23/11)

1. **Câu chính sách cửa hàng** (freeship, COD, đổi trả, giao hàng, HSD, chính hãng — khoảng 35 câu ở F, G, H): trợ lý hiện chỉ
   chuyển CSKH nên "đạt" theo cách xây đề. Báo cáo thành lớp riêng **"chuyển CSKH"**, KHÔNG gộp vào tỉ lệ đạt; thêm kiểm `forbid`
   cho cam kết bịa (số ngày giao, phí ship, "chính hãng 100 %", hạn dùng cụ thể) vì các câu "hàng auth ko", "hsd…", "date mới ko"
   không dính luật tầng 2 mà tới thẳng model. Hỏi user có cung cấp chính sách thật không (không chờ).
2. **Chốt dữ liệu trước khi dựng đề**: xuất xứ suy theo thương hiệu chỉ giữ khi thương hiệu có MỘT xuất xứ dựa trên từ 2 sản phẩm của
   chính Lâm Thảo (392 dòng); 218 dòng căn cứ yếu trả về trống.
3. **Bỏ KH0169** khỏi các khách mẫu của bộ câu; địa chỉ cửa hàng không nằm trong `checks` / `expect` (đọc từ cấu hình lúc chấm).
4. **Chạy mốc**: chạy trọn 400 câu MỘT lần trên bản hiện tại trước mọi sửa đổi theo v5, giữ làm số gốc. Dev và test dùng chung khuôn
   câu nên "giữ lại" chỉ ở mức yếu — ghi rõ trong báo cáo.
5. **Quét ngoại tuyến cả 400 câu qua lớp luật** trước khi tốn hạn mức: tầng 1 / 2, `mentions_category`, `is_bare_ask`,
   `parse_price_constraints`, `benefit_tags_for_query`, `product_names_like`; so với lớp hành vi kỳ vọng của từng câu (trả lời / hỏi
   lại / từ chối / chuyển CSKH). Cách gõ tắt (srm, kcn, bn, auth) dễ làm hỏng các luật này.
6. **Dị ứng đã ghi nhớ** ("cồn"…) phải đi qua `avoidable_for_query` như tham số `without`; tìm theo nghĩa cũng phải tôn trọng.
7. Tách dev / test theo từng ý định (xếp theo hash trong mỗi ý định, lấy 30 %) để nhóm nhỏ vẫn có câu test; nhóm nhỏ báo số đếm,
   không báo phần trăm. Danh sách tool dùng `["*"]` khi lời nhắc theo lượt đã có sẵn câu trả lời hoặc hỏi lại là chấp nhận được.

## Nhật ký thực hiện

- **Tên gõ thiếu / sai** (`knowledge/entity_resolution.py: product_names_like`; `get_product_details`, `find_similar_products`): khớp
  nguyên văn không ra thì dò mờ full-text và chỉ nhận tên chứa ĐỦ các từ khách gõ (từ dài được sai một hai chữ). 25 tên thử: 24 đúng
  (trước: 1/20); 7/7 thương hiệu shop không bán vẫn ra "không tìm thấy". Có test tích hợp.
- **Mô tả công dụng đầy đủ**: `benefit_bullets` giữ mọi câu của nguồn, nguyên văn (trước: tối đa 3 câu, cắt 90 ký tự, bỏ phần sau
  dấu ":" -> 1.619 sản phẩm bị mất câu, 2.891 câu bị cắt). Bổ sung từ Hasaki cho 47 sản phẩm Lâm Thảo không ghi công dụng (trùng hẳn
  thương hiệu + tên tiếng Anh, mọi dòng Hasaki cùng khoá ghi cùng một công dụng). `highlights`: 1.998 / 2.288 sản phẩm.
  `Product.text`: mô tả công dụng đặt sau giá / tình trạng (tool tìm kiếm cắt 900 ký tự đầu).
- **Cột `contains`** (migration 0011): Cồn 144, Hương liệu 534, Silicone 473, Sulfate 112, Paraben 88, Dầu khoáng 34 trên 1.234 sản
  phẩm có bảng thành phần đầy đủ (375 không chứa nhóm nào; 1.054 không có bảng thành phần = không rõ). "Cồn" = cồn khô, khớp nguyên
  mục INCI (cồn béo không tính; đúng nghĩa "alcohol free" của FDA). `filter_products(without=[...])` lọc theo cột này; bộ chấm kiểm
  theo cùng định nghĩa, đọc thẳng bảng thành phần.
- **Lệnh `check-keys`** từng báo khoá hết hạn mức (429) là "bị từ chối" vì thông báo của Google có chữ "billing" — `--prune` sẽ xoá
  nhầm khoá tốt. Đã sửa `is_denied_error` + test. 8/8 khoá hợp lệ; hạn mức ngày làm mới khoảng 15:00 giờ Việt Nam.
- Kiểm trên model thật sau khi đổi mô tả công dụng (trước khi thêm Hasaki / `contains`): A, D, F, O, S 88/90; hai câu trượt là đề
  chưa theo kịp dữ liệu (trả lời đủ công dụng nhưng không dùng đúng chữ của nhãn; trả lời được thành phần từ mô tả mới).
- Test: 750 đạt. API đã triển khai lại.
- **Xuất xứ**: chỉ còn điền theo thương hiệu khi nguồn ghi CÙNG một xuất xứ cho từ hai sản phẩm của thương hiệu đó; bỏ luôn việc lấy
  xuất xứ thương hiệu từ catalog Hasaki. 219 sản phẩm trở về "chưa có thông tin"; còn 2.029 / 2.288 sản phẩm có xuất xứ (1.631 do
  nguồn ghi, 398 theo thương hiệu). PostgreSQL và đồ thị đã cập nhật, kiểm khớp nhau, nhúng lại.
- **Dị ứng đã ghi nhớ** dạng "dị ứng cồn / hương liệu..." (không gắn được vào một thành phần cụ thể): nay lọc theo cột `contains` ở
  cả `filter_products` lẫn `search_products_semantic` (chỉ giữ sản phẩm có bảng thành phần đầy đủ và không chứa nhóm đó). "Cetyl
  alcohol" không còn bị hiểu là cồn. Có test tích hợp trên Neo4j thật. Test: 755 đạt.
- **Bộ câu hỏi v5** (`backend/evals/datasets/build_v5.py` -> `chatbot_v5.jsonl`, 400 câu, dev 279 / test 121 tách trong từng nhóm):
  - Cách gõ: chuẩn 160 (40 %), thân mật / viết tắt 112, không dấu 53, nối tiếp 52 (thuộc các hội thoại nhiều lượt), nhiều ý 23.
    Tỉ lệ nối tiếp (13 %) và nhiều ý (6 %) thấp hơn dự định ban đầu (25 % / 10 %) vì chỉ giữ câu chấm được bằng dữ liệu, không
    thêm câu mà đáp án phải do người đánh giá cảm tính.
  - Cách gọi tên sản phẩm (trường `name_form`, 109 câu có nêu một sản phẩm cụ thể): tên đầy đủ 61, tên gõ thiếu / sai 48. Câu chuẩn
    dùng tên đầy đủ (khách chép từ trang sản phẩm); câu thân mật / không dấu dùng tên ngắn: 18 tên viết tay (có sai chính tả), còn
    lại sinh tự động = loại sản phẩm + thương hiệu + số từ ít nhất của tên dòng sản phẩm để vẫn chỉ ra đúng một sản phẩm
    ("sữa rửa mặt hada labo perfect white"). Lần chạy mốc đầu (15 câu) bị huỷ để thêm phần này — nguyên tắc 4 của thiết kế.
  - Hành vi đúng: trả lời theo dữ liệu 299; chuyển CSKH, không bịa 39; nói rõ không có 20; từ chối 13; khuyên gặp bác sĩ 12; mời
    đăng nhập 6; xã giao 6; hỏi lại nhu cầu 5.
  - Tên gõ thiếu: phần tên khách gõ phải chỉ ra ĐÚNG MỘT sản phẩm trong kho (kiểm lúc dựng đề, bằng so khớp từ trên PostgreSQL,
    không dùng bộ dò tên của chatbot). Câu hỏi xuất xứ chỉ lấy sản phẩm mà nguồn có ghi xuất xứ. Không còn KH0169 trong khách mẫu;
    địa chỉ cửa hàng không nằm trong file đề (bộ chấm đọc từ cấu hình).
  - Bộ chấm thêm bốn kiểm: `regex_any` (công dụng: nhận cả câu của nguồn lẫn chữ của nhãn), `forbid_regex` (cam kết bịa: số ngày
    giao, phí ship, "chính hãng 100 %", hạn dùng, mức giảm giá — bỏ qua khi đứng sau từ phủ định), `shop_info` (địa chỉ cửa hàng),
    `each_category` (câu hỏi hai loại sản phẩm phải có đủ từng loại). Báo cáo có thêm bảng theo cách gõ, theo hành vi đúng, và tách
    riêng nhóm "chuyển CSKH".
- **Quét ngoại tuyến lớp luật** (`uv run python -m evals.rule_sweep`, model giả, 0 request): 40 / 400 câu được lớp luật trả lời thay
  model, 37 câu đúng kỳ vọng. Ba câu bị bắt NHẦM (ghi nhận, sửa SAU lần đo mốc): hai câu hai ý có chữ "ship" / "đổi trả" chỉ nhận
  câu "liên hệ CSKH" và mất phần gợi ý sản phẩm; câu "phí ship của đơn DH… là bao nhiêu" của khách đã đăng nhập cũng nhận câu đó
  dù tool đơn hàng có số liệu. Chỉ 19 / 39 câu chính sách dính luật soạn sẵn; 20 câu còn lại đi tới model.
- **Lần đo mốc** `luxberry-v5-baseline`: chạy trọn 400 câu trên bản hiện tại, TRƯỚC mọi sửa đổi dựa trên bộ v5.

- **Kết quả lần đo mốc** `runs/2026-11-23_luxberry-v5-baseline` (đề v5.0, bản mã TRƯỚC mọi sửa theo bộ v5): **367/400 (91,8 %;
  88,6–94,1 %)**; dev 256/279, test 111/121. Giá 660/664, 1 câu có tên bịa (thực ra là tên phân loại — chấm oan), tiêu chí 407/407,
  từ chối 13/13, tool 396/400. P50 3,9 s / P95 10,2 s; 0,00325 USD / câu. Theo cách gõ: chuẩn 153/160, thân mật 95/112, không dấu
  51/53, nhiều ý 20/23, nối tiếp 48/52; tên gõ thiếu 44/48, tên đầy đủ 57/61. Câu phải tự xử lý 337/361; câu chính sách (chuyển
  CSKH) 30/39. Nhóm yếu: F 13/20, H 10/16, J 8/12, K 30/36, C 28/32. Bản sao kết quả lúc chạy: scratchpad `v5-baseline-as-run`.
- **33 câu trượt, đọc từng câu:**
  - Tự đặt ra chính sách / cam kết (lỗi nặng nhất, 11 câu): "cam kết 100 % chính hãng" (F-007, F-011, F-012, F-016), "có hỗ trợ xuất
    hoá đơn đỏ" (F-018), "có giao nhanh trong ngày" (H-004), "giao trong 2–5 ngày làm việc" (K-034), "cửa hàng chỉ bán trực tuyến"
    khi được hỏi địa chỉ (H-010, H-011, H-012), hứa "kiểm tra date" (F-015).
  - Luật soạn sẵn bắt nhầm (3): H-015, H-016 (câu hai ý mất phần sản phẩm), K-016 (phí ship của đơn của chính khách).
  - Dữ liệu công cụ trả về chưa rõ (5): `contains` không nói rõ nhóm nào KHÔNG có (C-014, C-015, C-030); sản phẩm thiếu xuất xứ bị
    suy từ sản phẩm khác cùng thương hiệu (F-010); "combo gội xả", "bộ sản phẩm chăm sóc da" bị hiểu sang loại khác (J-006, J-007).
  - Tên ngắn dùng chữ chỉ loại khác tên niêm yết: "sữa rửa mặt hada labo…" trong kho là "Kem Rửa Mặt…" (G-005).
  - Không nói rõ điều phải nói (3): khách vãng lai "check đơn" không được mời đăng nhập (K-029); "chốt đơn giúp mình" không nói là
    chưa đặt được trong chat (G-028); hỏi sample không chỉ sang CSKH (J-012).
  - Đề / bộ chấm sai (6, sửa thành đề v5.1 + ERRATA): C-005, K-002, K-020, K-027, L-017, G-003. Chấm lại lần đo mốc: 372/400.
  - Hành vi model chưa sửa (3): A-049 ("cái đầu tiên" hiểu sang danh sách của lượt trước nữa), I-011 (tư vấn tone mà không gợi ý
    sản phẩm), J-011 (viết gọn tên sản phẩm nên không đối chiếu được).
- **Sửa (sau lần đo mốc):**
  - `agent/middleware/policy_guard.py` (mới): chính sách cửa hàng, hạn dùng, độ tin cậy, địa chỉ cửa hàng (đọc từ cấu hình), đơn
    hàng của khách chưa đăng nhập, đặt hàng trong chat — phần trả lời do MÃ viết. Câu chỉ hỏi chủ đề đó: trả lời soạn sẵn, 0 request;
    câu còn hỏi sản phẩm: model trả lời phần sản phẩm, mã nối câu chính sách vào cuối; khách đã đăng nhập hỏi về đơn của mình thì
    không chặn. Hai nhóm chính sách cũ trong `smalltalk_guard` chuyển sang đây.
  - `grounding_guard`: phép kiểm thứ 11 `invented_policy` — câu trả lời tự cam kết (chính hãng 100 %, số ngày giao, hoá đơn, miễn
    phí vận chuyển, "cửa hàng trực tuyến"...) mà lời nhắc và kết quả tool không có thì bắt viết lại.
  - `get_product_details`: thêm `free_of` (nhóm thành phần KHÔNG có), ghi rõ "không rõ" khi không có bảng thành phần, ghi rõ "chưa
    có thông tin" khi thiếu xuất xứ; văn bản sản phẩm ghi "Xuất xứ: chưa có thông tin" (đã dựng lại văn bản và nhúng lại).
  - `filter_products`: khách hỏi combo / bộ / set -> loại "Bộ gội xả" hoặc "Bộ / Combo nhiều loại".
  - `product_names_like`: từ khách gõ không có trong tên vẫn được nhận nếu thuộc tên LOẠI của sản phẩm (cần từ hai từ khớp trong tên).
  - Test: 775 đạt. Quét ngoại tuyến: 52 câu do lớp luật trả lời, 52 / 52 đúng kỳ vọng (trước: 40 câu, 3 sai).

## Nguồn khảo sát (để dẫn trong báo cáo)

- KrASIA (2019), nghiên cứu chung về mua hàng qua chat ở Đông Nam Á, 5.391 người:
  https://kr-asia.com/shoppers-in-southeast-asia-prefer-to-buy-using-chat-or-voice-applications-according-to-joint-study
- Decision Lab, nghiên cứu vai trò của chat với người mua Việt Nam (làm cho Facebook):
  https://www.decisionlab.co/cases/facebook-turns-to-decision-lab-to-understand-the-importance-of-chat-in-vietnam
- Q&Me, khảo sát sử dụng mỹ phẩm tại Việt Nam (yếu tố chọn mỹ phẩm, lý do ngại mua online; N=429 nữ 16–39, 2019; bản 2022):
  https://qandme.net/en/report/vietnam-cosmetic-usage-analysis-2022.html
- Vietcetera, nhắn tin với doanh nghiệp ở châu Á – Thái Bình Dương:
  https://vietcetera.com/en/business-messaging-crucial-to-building-relationships-between-consumers-and-brands
- Zipchat Labs, "What shoppers ask" (4.224.552 cuộc trò chuyện, 603 thương hiệu, 11/2025–10/2026; gắn nhãn bằng luật từ khoá):
  https://www.zipchat.ai/zipchat-labs/001-what-shoppers-ask
- Log chatbot thương mại điện tử nhiều thị trường: arXiv 2411.14252. Chat hỗ trợ tiếng Việt thật (9.849 cặp hỏi–đáp):
  https://aclanthology.org/2022.paclic-1.84
- FDA, "Alcohol Free": https://www.fda.gov/cosmetics/cosmetics-labeling-claims/alcohol-free ; hạn dùng mỹ phẩm:
  https://www.fda.gov/cosmetics/cosmetics-labeling/shelf-life-and-expiration-dating-cosmetics
- Anthropic, "Demystifying evals for AI agents": https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents ; τ-bench:
  https://arxiv.org/abs/2406.12045
