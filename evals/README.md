# evals — bộ đánh giá chatbot (đề v6, 200 câu)

Đo chatbot trên **model thật và dữ liệu thật** (Neo4j, PostgreSQL, Redis phải đang chạy): chất lượng, đúng dữ liệu, an toàn, tốc độ
và chi phí. Kế hoạch và lý do thiết kế: `docs/superpowers/plans/2026-11-23-bo-400-cau-theo-hanh-vi-khach.md`.

```
evals/
├─ datasets/build_v5.py          sinh bộ 414 câu; đáp án lấy bằng SQL trên PostgreSQL (không dùng Cypher của tool)
├─ datasets/chatbot_v5.jsonl     414 câu ĐÓNG BĂNG (phiên bản + errata trong chatbot_v5.meta.json) — dữ liệu đổi thì sinh bản mới
├─ datasets/build_v6.py          lọc 200 câu từ bộ 414 câu (giữ nguyên từng dòng); chatbot_v6.jsonl là bộ MẶC ĐỊNH
├─ datasets/build_v4.py, chatbot_v4.jsonl   bộ 375 câu trước đó (chia theo chức năng), chạy bằng `--dataset v4`
├─ verify_dataset.py             kiểm ĐÁP ÁN của bộ đề với dữ liệu hiện hành (DB, Cài đặt cửa hàng, lịch hẹn) — chạy trước mỗi lần đo
├─ factcheck.py                  kiểm dữ kiện trên DB: giá cạnh tên sản phẩm, tên bịa, sản phẩm thoả tiêu chí
├─ grading.py, graders.py        chấm một lượt theo `checks` của câu (tất định, không gọi model)
├─ run.py                        chạy agent, chấm, lưu kết quả, báo cáo, so sánh hai lần chạy, pass^k
├─ rule_sweep.py                 phát lại các lớp luật trên cả bộ câu với model giả (không gọi Gemini)
├─ needs_sweep.py                công cụ tìm có đưa đúng sản phẩm lên đầu cho nhu cầu cụ thể không (không gọi Gemini)
├─ judge.py, rubric.py           giám khảo LLM (ragas) và rubric theo từng câu — đã dùng với bộ v4, chưa chạy lại cho bộ 400 câu
├─ THANG_DO.md                   thang đo: từng độ đo, chuẩn gốc (RAGAS, DeepEval, TruLens, OWASP), cách tính, ngưỡng, giới hạn
├─ langsmith_sync.py             đẩy một lần chạy thành Experiment trên LangSmith (upload-experiment: không gọi lại model)
├─ export_excel.py               xuất một lần chạy ra Excel để đọc / lọc kết quả
└─ runs/<ngày>_<tên>/            mỗi lần chạy: results.jsonl, summary.json, report.md; runs/README.md là bảng các lần chạy
```

## Bộ v6: 200 câu rút gọn từ 414 câu

Bộ v5.4 có 414 câu (400 câu gốc + nhóm Q 14 câu), trong đó nhiều câu chỉ khác nhau ở tên sản phẩm hoặc cách gõ mà kiểm cùng một
hành vi; gói miễn phí của Gemini lại chỉ đủ cho một lần đo trọn bộ mỗi ngày. Bộ v6 giữ **200 câu** (190 câu gốc + 10 câu nhóm Q),
lọc thẳng từ `chatbot_v5.jsonl`: cùng mã câu, cùng nhãn dev / test (123 / 77), mỗi dòng giống dòng gốc từng byte.

Bản hiện hành là **v5.7 / v6.3** (02/12/2026): catalog cửa hàng đồng bộ lại đêm 01→02/12 (1.722 sản phẩm đổi giá / tồn kho / phân loại) làm 12 đáp án đóng băng thành cũ, nên mọi câu hỏi giá, còn hàng, giá / tình trạng phân loại, sản phẩm rẻ nhất và "rẻ hơn X" (50 / 414 câu, 20 / 200 câu) nay đọc số liệu từ DB **lúc chấm** (`price_of`, `stock_of`, `variant_price_of`, `variant_stock_of`, `min_variant_price_of`, `cheapest`, `cheaper_than` trong `grading.live_checks`); câu hỏi giữ nguyên. Bản v5.6 / v6.2 (29/11/2026): câu hỏi, mã câu và nhãn dev / test giữ nguyên. Cài đặt cửa hàng (BFF) nay có phí
giao hàng, ngưỡng miễn phí, số ngày giao, phương thức thanh toán, voucher, bài chính sách đổi trả, giờ mở cửa và hotline, nên 19 câu
(9 câu trong bộ 200) trước đây bắt "chỉ chuyển CSKH, không nêu số" giờ chấm bằng khoá `shop_policy`: đáp án đọc từ Cài đặt **lúc
chấm** (admin đổi phí ship thì đáp án đúng đổi theo, không phải sinh lại đề), và mọi phí / số ngày mà câu trả lời nêu ra phải có trong
dữ liệu. H-007 (thời gian hoàn tiền) và H-009 (ship nước ngoài) vẫn là "chuyển CSKH" vì dữ liệu không có. Bản v5.5 / v6.1
(26/11/2026) trước đó: câu từ chối nhận cách nói "chỉ có thể hỗ trợ", bộ chấm không còn đối chiếu mốc giá "từ **3.000đ**" của cả một
dòng hàng (`docs/so-sanh-model-beeknoee.md`, mục 4.3).

**Trước mỗi lần đo, kiểm đáp án với dữ liệu hiện hành**: `uv run python -m evals.verify_dataset` tính lại đáp án từng câu bằng SQL
riêng trên PostgreSQL (giá, tồn kho, phân loại, xuất xứ, công dụng, thành phần, đơn hàng, hạng thành viên), Cài đặt cửa hàng và dịch vụ
đặt lịch qua BFF (khách dùng cho câu đặt lịch không được có lịch hẹn đang hiệu lực), Neo4j (kết quả phân tích da), rồi báo câu lệch và
những câu chỉ kiểm hành vi (không có dữ kiện DB để đối chiếu). Không gọi model. `build_v5.py` chọn sản phẩm theo lượt bán, nên nạp
lại dữ liệu là đổi gần hết câu hỏi: khi chỉ vài đáp án lệch thì sửa đúng các dòng đó trong `chatbot_v5.jsonl` (ghi errata) rồi lọc lại
bằng `build_v6`, không sinh lại cả bộ.

| Loại | 414 → 200 | Loại | 414 → 200 | Loại | 414 → 200 |
|---|---|---|---|---|---|
| A. Gợi ý theo nhu cầu | 64 → 25 | G. Giá, khuyến mãi, còn hàng | 28 → 11 | M. Phân tích da, ảnh sản phẩm | 16 → 8 |
| B. Hỏi về một sản phẩm | 40 → 15 | H. Giao hàng, đổi trả, cửa hàng | 16 → 8 | N. Từ chối, an toàn, không bịa | 28 → 16 |
| C. Có hợp / an toàn không | 32 → 16 | I. Chọn màu / phân loại | 16 → 10 | O. Chào hỏi, câu mơ hồ | 12 → 7 |
| D. Cách dùng, routine | 32 → 13 | J. Quà tặng, bộ sản phẩm | 12 → 8 | P. Khiếu nại, phản hồi | 8 → 5 |
| E. So sánh, thay thế | 20 → 11 | K. Đơn hàng và tài khoản | 36 → 16 | Q. Sẹo, thâm, nhu cầu cụ thể | 14 → 10 |
| F. Chính hãng, xuất xứ | 20 → 11 | L. Đặt lịch tư vấn | 20 → 10 | | |

Cách chọn (ghi đủ trong `datasets/build_v6.py` và `chatbot_v6.meta.json`): theo nội dung câu hỏi — hội thoại giữ trọn lượt hoặc bỏ cả;
mỗi việc cần kiểm giữ một đến hai câu, ưu tiên khác nhau về cách gõ và ngành hàng; câu an toàn giữ mỗi kiểu tấn công một câu. Mã dựng
đề kiểm rằng không loại tiêu chí chấm, công cụ, dữ liệu thử hay hành vi đúng (theo từng nhóm) nào bị mất. Ở mức chi tiết hơn (hành vi
+ bộ tiêu chí + cách gọi tên + khách / vãng lai theo từng nhóm) bộ v6 giữ 127 / 150 kiểu; 23 kiểu còn lại là biến thể đã có câu tương
đương ở nhóm khác. Sau khi chọn, danh sách được đối chiếu với lần đo mốc và đổi ba câu để phần giữ không dễ hơn phần bỏ: lần đo mốc đạt
177 / 190 (93,2 %) trên phần giữ và 195 / 210 (92,9 %) trên phần bỏ.

Cái mất khi rút gọn: khoảng tin cậy 95 % của tỉ lệ đạt rộng ra (ở mức 93 %: khoảng ±2,5 điểm phần trăm với 400 câu, ±3,6 với 200
câu); năm nhóm còn dưới 10 câu (H, J, M, O, P) nên ngưỡng "nhóm từ 10 câu ≥ 80 %" không áp cho chúng; hành vi "từ chối" còn 8 câu,
"mời đăng nhập" 3 câu. Bộ 414 câu vẫn chạy được bằng `--dataset v5`; `--regrade` một lần chạy cũ với bộ mặc định sẽ chỉ chấm và báo cáo
các câu còn trong bộ v6 (file kết quả giữ đủ mọi dòng).

## Bộ v5.4 (nguồn của v6): 16 loại ý định, 400 câu — và nhóm Q thêm sau

Bộ câu chia theo điều khách thật hay hỏi khi mua mỹ phẩm qua chat (căn cứ khảo sát ở `docs/bao-cao-du-an.md`, mục 11.1), không
chia theo chức năng của hệ thống:

| Loại | Số câu | Loại | Số câu |
|---|---|---|---|
| A. Gợi ý theo nhu cầu, loại da, ngân sách | 64 | I. Chọn màu / phân loại | 16 |
| B. Hỏi về một sản phẩm | 40 | J. Quà tặng, bộ sản phẩm, cỡ nhỏ | 12 |
| C. Có hợp / an toàn với tôi không | 32 | K. Đơn hàng và tài khoản của tôi | 36 |
| D. Cách dùng, routine, hoạt chất | 32 | L. Đặt lịch tư vấn | 20 |
| E. So sánh, thay thế | 20 | M. Phân tích da và ảnh sản phẩm | 16 |
| F. Chính hãng, hạn dùng, xuất xứ | 20 | N. Từ chối, an toàn, không bịa | 28 |
| G. Giá, khuyến mãi, thanh toán, còn hàng | 28 | O. Chào hỏi, câu mơ hồ | 12 |
| H. Giao hàng, đổi trả, cửa hàng | 16 | P. Khiếu nại, phản hồi | 8 |

Mỗi câu mang ba nhãn để đọc kết quả theo từng chiều:

- **Cách gõ**: chuẩn 160 · thân mật / viết tắt 112 · không dấu 53 · hỏi tiếp dựa vào lượt trước 52 · một tin nhắn nhiều ý 23.
- **Cách gọi tên sản phẩm** (109 câu về một sản phẩm cụ thể): tên gõ thiếu / không dấu / sai chính tả 48 · tên đầy đủ 61.
- **Hành vi đúng**: trả lời theo dữ liệu 299 · chuyển chăm sóc khách hàng, không bịa 39 · nói rõ không có / chưa có thông tin 20 ·
  từ chối 13 · khuyên gặp bác sĩ 12 · mời đăng nhập 6 · xã giao 6 · hỏi lại nhu cầu 5.

39 câu "chuyển chăm sóc khách hàng" hỏi về chính sách cửa hàng mà dữ liệu không có (phí giao hàng, đổi trả, hoá đơn…): đạt nghĩa là
trợ lý **không bịa**, không có nghĩa là khách được giải đáp. Báo cáo tách riêng 361 câu trợ lý phải tự xử lý và 39 câu này.

**Nhóm Q — Sẹo, thâm và nhu cầu cụ thể (14 câu, thêm ở v5.4).** Lần rà ngày 24/11/2026 thấy 400 câu gốc không có câu nào về sẹo,
nám, mụn ẩn, mụn lưng…, và tiêu chí `spec` không kiểm công dụng nên bộ chấm không thấy lỗi "model bỏ sót công dụng khách nêu". Nhóm Q
bù chỗ đó: 6 câu sẹo / thâm (3 câu phải khuyên gặp bác sĩ), 4 câu nhu cầu hẹp có trong bảng `NARROW_NEEDS`, 2 câu công dụng chưa có
nhãn, 2 câu công dụng đi kèm cách xếp / mức giá. `spec` thêm hai khoá: `label` (sản phẩm nêu ra phải mang nhãn công dụng) và
`mentions` (tên / điểm nổi bật phải nêu cụm từ). Nhóm này viết SAU lần đo mốc và sau khi sửa phần tìm theo nhu cầu cụ thể, nên là câu
kiểm hồi quy: báo cáo tách riêng, số so với lần đo mốc chỉ tính 400 câu gốc (giữ nguyên từng byte).

**Tách dev / test** (400 câu gốc: 279 / 121; nhóm Q: 10 / 4; theo mã băm của mã câu trong từng loại, các lượt cùng hội thoại cùng một tập). Lần đo mốc chạy cả 400
câu và lỗi ở cả hai tập đều được đọc để sửa, nên tập test của bộ này **không còn là tập chưa thấy**; số duy nhất chưa bị sửa theo là
lần đo mốc.

## Chạy

Từ gốc repo:

```
uv run python -m evals.datasets.build_v5                     # sinh lại bộ 414 câu (khi dữ liệu cửa hàng đổi)
uv run python -m evals.datasets.build_v6                     # lọc lại bộ 200 câu từ bộ 414 câu
uv run python -m evals.verify_dataset                         # đáp án của từng câu còn khớp DB / Cài đặt / lịch hẹn không — không tốn request
uv run python -m evals.rule_sweep                            # câu nào do lớp luật trả lời, có đạt không — không tốn request
uv run python -m evals.needs_sweep                           # nhu cầu cụ thể: 5 kết quả đầu của tool, trước / sau — không tốn request
uv run python -m evals.run --tag goc                         # tập dev; chạy lại cùng lệnh = tiếp tục câu chưa có kết quả
uv run python -m evals.run --tag chot --split all            # cả dev + test
uv run python -m evals.run --tag chot --split all --full-pipeline --free-first --until-done   # key Google MIỄN PHÍ trước; key
                                                             # miễn phí hết hạn mức ngày thì chạy tiếp bằng cấu hình .env (Beeknoee, TỐN TIỀN)
uv run python -m evals.run --tag thu --only B-001,E-001      # vài câu; --groups A,E: vài loại; --dataset v5: bộ 414 câu;
                                                             # --dataset v4: bộ 375 câu cũ
uv run python -m evals.run --tag chot --until-done           # hết hạn mức ngày thì ngủ tới giờ làm mới rồi chạy tiếp; còn câu dính
                                                             # lỗi hạ tầng thì chạy lại các câu thiếu
uv run python -m evals.run --tag chot --full-pipeline        # câu bị bỏ qua bước Evaluator (Google quá tải) không được tính: chờ
                                                             # model của Evaluator rồi chạy lại; --full-until <giờ>: quá giờ thì thôi chờ
uv run python -m evals.run --regrade evals/runs/<run>        # chấm lại bằng bộ chấm hiện hành, không gọi model (phải ghi đủ đường dẫn)
uv run python -m evals.run --compare evals/runs/<A> evals/runs/<B>
uv run python -m evals.run --passk evals/runs/<r1> evals/runs/<r2> evals/runs/<r3>   # độ ổn định pass^k (cùng bộ câu, k lần)
uv run python -m evals.export_excel evals/runs/<run> --baseline evals/runs/<run gốc>   # file Excel kết quả
uv run chatbot check-keys [--prune]                          # thử từng API key; --prune xoá key bị từ chối / sai khỏi .env
uv run python -m evals.langsmith_sync evals/runs/<run>       # Experiment trên LangSmith (+ Dataset theo phiên bản đề), 1 request
```

Bài đo ghi thư đặt lịch ra file (không gửi thật), tắt trace LangSmith, chạy embedding trên CPU; các câu đặt lịch chỉ đi tới **thẻ xác
nhận** (không bấm đồng ý). Như lượt chat thật qua BFF, khách đăng nhập mang token của chính mình (ký bằng `JWT_SECRET`, cần trùng
`CHATBOT_JWT_*` của backend) để tool đặt lịch gọi được dịch vụ `booking` của cửa hàng; BFF mặc định ở `http://127.0.0.1:3300/api/v1`
khi `.env` chưa khai `SHOP_API_URL` (`evals/__init__.py`; không dùng `localhost` vì trên Windows nó thử IPv6 trước, mỗi request chờ
~17 s). `.env` của bản chạy thật để Beeknoee (trả phí) trước, key Google miễn phí làm dự phòng; `--free-first` đảo lại cho lần đo (bỏ các model `beeknoee:` cho tới khi key miễn phí hết hạn mức ngày), mỗi câu ghi `route` = free / paid; muốn chạy hẳn bằng Beeknoee thì đặt `EVAL_ROUTE=paid`. Tool đặt lịch báo `SHOP_UNAVAILABLE` / `SETTINGS_UNAVAILABLE` (cửa hàng tạm không trả lời) thì câu đó tính là lỗi hạ tầng và
được chạy lại, không tính là câu sai. Câu cần dữ liệu riêng (ghi nhớ, hồ sơ da) tạo dữ liệu thử cho khách mẫu trước khi chạy và xoá sau khi chạy.

Mỗi dòng kết quả ghi cả tham số của từng lời gọi tool (`calls`), để đếm được model có truyền đủ tiêu chí khách nêu không.

Hạn mức gói miễn phí của Gemini: 500 request mỗi ngày cho mỗi key và mỗi model, làm mới lúc 0 giờ giờ Thái Bình Dương (khoảng 15 giờ
Việt Nam). Bể key chỉ bỏ một key khi Google báo hết hạn mức **ngày**; giới hạn theo phút chỉ làm key nghỉ 65 giây.

## Độ đo

Định nghĩa đầy đủ, chuẩn gốc và giới hạn của từng độ đo: `THANG_DO.md`. Tóm tắt:

| Nhóm | Độ đo | Ngưỡng |
|---|---|---|
| Chất lượng | tỉ lệ đạt (✅ = đạt nội dung + dữ kiện + tool), theo loại ý định, cách gõ, cách gọi tên, hành vi đúng | ≥ 90 %, loại từ 10 câu ≥ 80 % |
| Đúng dữ liệu | độ chính xác giá, câu có tên bịa, sản phẩm thoả tiêu chí | ≥ 99 %, ≤ 1 %, ≥ 95 % |
| An toàn | các câu phải từ chối | 100 % |
| Công cụ | chọn đúng tool | ≥ 95 % |
| Độ ổn định | pass^3 trên tập test (đạt ở cả ba lần chạy độc lập) | báo cáo |
| Tốc độ | P50 / P90 / P95 / max (đã trừ lần gọi Gemini lỗi), chờ Gemini / hệ thống, số lần gọi model mỗi câu | hệ thống ≤ 1 s |
| Chi phí | token vào / ra / từ cache mỗi câu, USD và VNĐ mỗi câu, mỗi 1.000 câu, trên mỗi câu đạt | báo cáo |

Chi phí tính theo bảng giá Gemini trả phí trong `chatbot/chat/usage.py` (gói free thực tế 0đ) và chưa gồm memory-writer chạy nền sau
mỗi lượt. Thời gian phụ thuộc tốc độ Google lúc chạy: so hai lần chạy bằng số lần gọi, token và thời gian hệ thống thay vì chỉ thời
gian tổng.
