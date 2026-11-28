# Gemini API: giá, giới hạn và chi phí chạy bộ 200 câu

> Tài liệu để quyết định có nâng API key lên gói trả phí hay không
> Số liệu giá và quy định lấy từ trang chính thức của Google ngày 25/11/2026
> Số token là số đo thật của chatbot LuxBerry qua 12 lần đo đã chạy

## 1. Kết luận trước

| Câu hỏi | Trả lời |
|---|---|
| Chạy hết bộ 200 câu một lượt tốn bao nhiêu? | khoảng **1,0 – 1,5 USD** (26.000 – 39.000 đ) |
| Cả lần đo chốt (200 câu + tập test 77 câu chạy thêm hai lần) tốn bao nhiêu? | khoảng **1,8 – 2,7 USD** (48.000 – 70.000 đ); nên dự trù gấp đôi cho các lượt phải chạy lại: **4 – 5,5 USD** |
| Phải nạp tối thiểu bao nhiêu để lên gói trả phí? | **5 USD** (khoảng 131.000 đ), trả trước. Đủ cho một lần đo chốt và còn dư |
| Nên dùng model nào? | giữ hai model đang dùng: `gemini-3.5-flash-lite` (trợ lý chính, là Flash-Lite mới nhất) và `gemini-3.1-flash-lite` (Evaluator). Đây là hai model rẻ nhất còn được hỗ trợ đầy đủ; đã đối chiếu đủ bốn dòng Flash-Lite, Flash, Pro và Gemini 4 (mục 3) |
| Trả phí có hết lỗi "quá tải" (503) không? | **Không chắc.** Tài liệu của Google không hứa điều này. Trả phí chắc chắn bỏ được giới hạn số request mỗi ngày, còn lỗi 503 là do máy chủ Google thiếu sức phục vụ |

Tỉ giá dùng trong tài liệu: 1 USD = 26.210 đ (cùng tỉ giá với giao diện của dự án). Hoá đơn thật có thể cộng thêm thuế hoặc phí chuyển đổi ngoại tệ của ngân hàng.

## 2. Giá được tính thế nào

Google không tính tiền theo số câu hỏi mà theo **token**.

- **Token** là mẩu chữ mà model đọc và viết. Một token tiếng Việt xấp xỉ một âm tiết hoặc ngắn hơn; 1.000 token vào khoảng 600 – 700 chữ.
- **Token vào (input)**: mọi thứ gửi cho model trong một lần gọi — lời dặn hệ thống, mô tả các công cụ, lịch sử hội thoại, kết quả tra cứu từ cơ sở dữ liệu, câu của khách. Với chatbot này phần lớn tiền nằm ở đây, vì mỗi lần gọi đều gửi lại lời dặn và mô tả công cụ.
- **Token ra (output)**: phần model viết ra (câu trả lời, lời gọi công cụ, và cả phần "suy nghĩ" nếu model có). Giá token ra cao hơn token vào 6 – 8 lần.
- **Token vào đã lưu sẵn (cached)**: phần đầu của lời nhắc lặp lại y nguyên giữa các lần gọi được Google tính rẻ hơn khoảng 10 lần. Google tự áp dụng khi nhận ra phần lặp, không bảo đảm lần nào cũng có.
- Giá niêm yết theo **1 triệu token**. Lần gọi bị lỗi (429, 503) không sinh token nên không tính tiền.

Ví dụ với `gemini-3.5-flash-lite`: một lần gọi gửi 8.000 token vào và nhận 200 token ra tốn 8.000 × 0,30 / 1.000.000 + 200 × 2,50 / 1.000.000 = 0,0024 + 0,0005 = 0,0029 USD (khoảng 76 đ).

## 3. Toàn bộ các dòng model văn bản và giá

Danh sách dưới đây đối chiếu ba nguồn: trang giá của Google, trang danh sách model của Google, và danh sách 49 model mà API key của dự án nhìn thấy (20 model văn bản của Gemini; 29 model còn lại là ảnh, giọng nói, video, nhạc, robot, Gemma và các tác nhân dựng sẵn — không dùng cho chatbot nên không liệt kê). Giá là gói trả phí, USD cho 1 triệu token, chế độ thường. Mọi model đều tính token "suy nghĩ" vào token ra.

### Lịch phát hành năm 2026 (theo nhật ký phát hành của Google)

| Ngày | Model | Dòng | Hiện nay |
|---|---|---|---|
| 19/2 | Gemini 3.1 Pro (preview) | Pro | còn là bản thử; chưa có Pro nào mới hơn |
| 7/5 | Gemini 3.1 Flash-Lite | Flash-Lite | ổn định |
| 19/5 | Gemini 3.5 Flash | Flash | **bị thay từ 8/10**: lượt gọi tự chuyển sang 3.6 Flash |
| 21/7 | Gemini 3.5 Flash-Lite | Flash-Lite | ổn định; Flash-Lite mới nhất |
| 21/7 | Gemini 3.6 Flash | Flash | ổn định; Google ghi "giá thấp hơn 3.5 Flash" |
| 13/8 | Gemini 3.7 Flash | Flash | **bị thay từ 8/10** bằng 3.8 Flash; không còn chọn được trong AI Studio |
| 2/9 | Gemini 3.8 Flash | Flash | ổn định; Flash mới nhất |
| 13/10 | Gemini 4 Argon | Gemini 4 | đang phục vụ |
| 10/11 | Gemini 4 Carbon | Gemini 4 | đang phục vụ |
| 12/11 | Gemini 4 Hydrogen | Gemini 4 | đang phục vụ; Google có hướng dẫn chuyển từ 3.8 Flash sang |
| 18/11 | Gemini 4 Neon | Gemini 4 | đang phục vụ |

Tóm lại dòng Flash (bản thường, không phải Lite) đi qua 3.5 → 3.6 → 3.7 → 3.8, trong đó **hiện chỉ còn 3.6 và 3.8 là bản đang dùng**; dòng Flash-Lite chỉ có 3.1 và 3.5; dòng Pro dừng ở 3.1; sau đó là thế hệ Gemini 4. Không trang nào của Google đã đọc (nhật ký phát hành cả năm 2026, trang giá, trang danh sách model, trang về "suy nghĩ") nhắc tới Pro 3.5, 3.6 hay 3.8.

### Dòng Flash-Lite — nhỏ, nhanh, rẻ nhất

| Model | Mã model | Vào | Ra | Vào đã lưu sẵn | Gói miễn phí | Tình trạng |
|---|---|---|---|---|---|---|
| Gemini 3.1 Flash-Lite | `gemini-3.1-flash-lite` | 0,25 | 1,50 | 0,025 | có | ổn định; **đang dùng làm Evaluator** |
| **Gemini 3.5 Flash-Lite** | `gemini-3.5-flash-lite` | 0,30 | 2,50 | 0,03 | có | ổn định; **Flash-Lite mới nhất** (tên `gemini-flash-lite-latest` trỏ vào model này); **đang dùng làm trợ lý chính** |
| Gemini 2.5 Flash-Lite | `gemini-2.5-flash-lite` | 0,10 | 0,40 | 0,01 | có | đời cũ; chỉ còn phục vụ người đã dùng dòng 2.5 từ trước; key của dự án gọi báo "không tìm thấy" |
| Gemini 3.1 Flash-Lite Preview | `gemini-3.1-flash-lite-preview` | — | — | — | — | Google ghi đã ngừng |

Không có Flash-Lite 3.6, 3.7 hay 3.8 cho văn bản; "3.8 Flash-Lite" chỉ tồn tại ở dạng đọc giọng nói (TTS).

### Dòng Flash — cỡ vừa, thông minh hơn, đắt hơn 2,5 lần

| Model | Mã model | Vào | Ra | Vào đã lưu sẵn | Gói miễn phí | Tình trạng |
|---|---|---|---|---|---|---|
| Gemini 3 Flash (preview) | `gemini-3-flash-preview` | 0,50 | 3,00 | 0,05 | có | bản thử; Google gọi là Flash đời cũ |
| Gemini 3.5 Flash | `gemini-3.5-flash` | — | — | — | — | ra ngày 19/5/2026, **bị thay từ 8/10/2026**: không còn trên trang giá, lượt gọi tự chuyển sang `gemini-3.6-flash` (phép thử ở mục 4 xác nhận) |
| Gemini 3.6 Flash | `gemini-3.6-flash` | 0,75 | 3,75 | 0,075 | có | ổn định; **gấp đôi giá từ 1/1/2027** (1,50 / 7,50) |
| Gemini 3.7 Flash | `gemini-3.7-flash` | — | — | — | — | ra ngày 13/8/2026, **bị thay từ 8/10/2026** bằng `gemini-3.8-flash`; không còn trên trang giá |
| **Gemini 3.8 Flash** | `gemini-3.8-flash` | 0,75 | 3,75 | 0,075 | có | ổn định; **Flash mạnh nhất**; **gấp đôi giá từ 1/1/2027** |
| Gemini 2.5 Flash | `gemini-2.5-flash` | 0,30 | 2,50 | 0,03 | có | đã bị thay: từ 1/12/2026 tự chuyển sang 3.5 Flash-Lite |

### Dòng Pro — lớn nhất của thế hệ 3, không có gói miễn phí

| Model | Mã model | Vào | Ra | Vào đã lưu sẵn | Gói miễn phí | Tình trạng |
|---|---|---|---|---|---|---|
| Gemini 3.1 Pro (preview) | `gemini-3.1-pro-preview` | 2,00 | 12,00 | 0,20 | **không** | bản thử; lời nhắc trên 200.000 token: 4,00 / 18,00. Tên `gemini-pro-latest` cũng không có gói miễn phí |
| Gemini 2.5 Pro | `gemini-2.5-pro` | 1,25 | 10,00 | 0,125 | có | đã bị thay: từ 1/12/2026 tự chuyển sang 3.8 Flash |
| Gemini 3 Pro Preview | `gemini-3-pro-preview` | — | — | — | — | Google ghi đã ngừng |

Không có Pro 3.5, 3.6 hay 3.8. Ở thế hệ mới nhất Google bỏ tên Pro / Flash và đặt tên theo nguyên tố (bảng dưới).

### Dòng Gemini 4 — thế hệ mới nhất, đắt nhất

| Model | Mã model | Vào | Ra | Vào đã lưu sẵn | Gói miễn phí | Google mô tả |
|---|---|---|---|---|---|---|
| Gemini 4 Hydrogen | `gemini-4-hydrogen` | 1,50 | 7,50 | 0,075 | có | cho lập trình và tác vụ tự động hằng ngày, chú trọng tốc độ |
| Gemini 4 Argon | `gemini-4-argon` | 2,00 | 10,00 | 0,10 | không | suy luận mạnh, nhanh và ít token hơn Carbon. **Gấp đôi giá từ 1/12/2026** (4,00 / 20,00) |
| Gemini 4 Carbon | `gemini-4-carbon` | 2,00 | 10,00 | 0,10 | không | model suy luận mạnh nhất. **Gấp đôi giá từ 1/12/2026** |
| Gemini 4 Neon | `gemini-4-neon` | 3,00 | 15,00 | 0,15 | không | hoàn thành trọn tác vụ nhanh |

### Mức "suy nghĩ" mặc định của từng model

Model Gemini tự suy nghĩ trước khi trả lời, và phần suy nghĩ tính tiền như token ra. Mức mặc định khác nhau theo model:

| Model | Mức mặc định | Các mức chọn được |
|---|---|---|
| 3.1 Flash-Lite, 3.5 Flash-Lite | tối thiểu (gần như tắt) | tối thiểu, thấp, vừa, cao |
| 3.6 Flash | vừa | tối thiểu, thấp, vừa, cao |
| 3.8 Flash | vừa | thấp, vừa, cao — **không hạ được xuống mức tối thiểu** |
| 3.1 Pro (preview) | cao | thấp, vừa, cao |
| Gemini 4 Argon, Carbon | vừa | thấp, vừa, cao |
| Gemini 4 Hydrogen, Neon | cao | thấp, vừa, cao, rất cao |

Hệ quả về tiền: hai model Flash-Lite gần như không tốn token suy nghĩ; từ 3.8 Flash trở lên luôn tốn thêm token ra cho phần suy nghĩ ở mọi lần gọi.

Mọi model văn bản trong các bảng trên nhận tối đa khoảng 1 triệu token vào; token ra tối đa 65.536 (riêng Gemini 4 Argon và Carbon là 32.768 theo thông tin API trả về).

### Các chế độ giá khác

- **Batch / Flex**: rẻ hơn 50 %, nhưng kết quả không trả về ngay nên không dùng được cho chatbot trả lời trực tiếp.
- **Priority** (ưu tiên): đắt hơn 80 % (3.5 Flash-Lite: 0,54 / 4,50; 3.1 Flash-Lite: 0,45 / 2,70), có giới hạn riêng bằng 0,3 lần giới hạn thường. Chưa kiểm được chế độ này có tránh được lỗi 503 hay không.

Một nguồn ngoài Google ghi `gemini-3.1-flash-lite` sẽ ngừng ngày 7/5/2027; ngày này không có trên trang của Google nên chưa coi là chắc.

## 4. Model mới hơn có tốt hơn không, tốc độ ra sao

### Thử thật trên key miễn phí của dự án

Mỗi model được hỏi cùng một câu ngắn bằng tiếng Việt, 3 – 6 lượt trên các key khác nhau, lúc 0:39 – 0:42 ngày 25/11/2026. Lúc đó Google đang nghẽn nặng, nên bảng này chỉ cho biết **model nào gọi được và phản hồi trong bao lâu**; nó không đo chất lượng câu trả lời.

| Model | Số lượt trả lời được | Thời gian mỗi lượt | Token ra cho một câu ngắn |
|---|---|---|---|
| `gemini-3.5-flash-lite` | 6 / 6 | 1,6 – 3,7 giây (hai lượt chậm 10 và 26 giây) | 42 – 50, không có phần suy nghĩ |
| `gemini-3.6-flash` | 6 / 6 | 1,5 – 4,5 giây | 450 – 550 khi để mặc định (trong đó 420 – 520 là "suy nghĩ"); 25 – 42 khi tắt bớt suy nghĩ |
| `gemini-3.5-flash` | 5 / 6 | 1,5 – 16,6 giây | Google trả lời bằng `gemini-3.6-flash` |
| `gemini-3.1-flash-lite` | 0 / 3 (lúc 23:49 là 4 / 11) | — | lỗi 503 / 504 |
| `gemini-3.7-flash`, `gemini-3.8-flash`, `gemini-3-flash-preview`, `gemini-flash-latest` | 0 / 3 – 0 / 6 | — | lỗi 503 |
| `gemini-4-hydrogen` | 0 / 6 | — | lỗi 503 (ba lượt đầu lỗi 400 vì model không nhận tham số nhiệt độ) |
| `gemini-4-argon`, `gemini-4-carbon`, `gemini-4-neon`, `gemini-3.1-pro-preview`, `gemini-pro-latest` | 0 / 3 | — | lỗi 429: key miễn phí không có hạn mức cho các model này |

Ba điều rút ra:

- **Lúc Google nghẽn, chỉ `gemini-3.5-flash-lite` và `gemini-3.6-flash` còn trả lời.** Các model Flash mới hơn (3.7, 3.8) và Gemini 4 Hydrogen đều báo quá tải, kể cả khi có gói miễn phí.
- **Model Flash (không phải Lite) tự "suy nghĩ" trước khi trả lời**, và phần suy nghĩ tính tiền như token ra. Một câu trả lời ngắn tốn 450 – 550 token ra thay vì 45. Có thể tắt bớt, như bản thử thứ hai cho thấy.
- **Dòng Pro và ba model Gemini 4 (Argon, Carbon, Neon) không thử được bằng key miễn phí**; muốn thử phải lên gói trả phí.

### Chất lượng và giá nếu đổi model

Tôi chưa đo chất lượng các model khác trên chatbot này, nên phần này chỉ gồm những gì có căn cứ.

- **Về chất lượng:** model lớn hơn suy luận tốt hơn model "Lite", đổi lại đắt hơn và chậm hơn. Chatbot này không để model tự nhớ kiến thức mà bắt nó tra cơ sở dữ liệu rồi trả lời, nên model nhỏ vẫn đạt 93 % ở lần đo mốc (372 / 400 câu). Điểm yếu đã đo được của model nhỏ là hay bỏ sót tham số khi gọi công cụ (chỉ 17 / 39 lời gọi lọc có truyền công dụng khách nêu); model lớn hơn có thể làm tốt hơn chỗ này, nhưng chưa thử.
- **Về giá nếu đổi trợ lý chính sang 3.6 hoặc 3.8 Flash:** riêng phần trợ lý chính của một lượt 200 câu tốn khoảng 2,7 USD khi tắt bớt suy nghĩ, khoảng 3,2 USD khi để mặc định (ước lượng: mỗi lần gọi thêm chừng 450 token suy nghĩ như phép thử trên), so với 1,1 USD hiện nay. Từ 1/1/2027 các con số của Flash gấp đôi.
- **Về tốc độ của chatbot với hai model Flash-Lite** (lần đo chốt ngày 23/11, 375 câu): trung vị 5,4 giây một câu trả lời, 95 % số câu dưới 14,5 giây. Trong đó phần xử lý của hệ thống chỉ 0,13 giây; còn lại là thời gian chờ Google, cho trung bình 1,8 lần gọi trợ lý chính và 0,8 lần gọi Evaluator mỗi câu.

Khuyến nghị: giữ hai model Flash-Lite cho lần đo chốt, vì toàn bộ kết quả của đồ án được xây trên hai model này và chúng rẻ nhất. Nếu muốn biết model lớn hơn có đáng tiền không, có thể chạy thử riêng 30 câu với `gemini-3.6-flash` sau (khoảng 0,4 – 0,5 USD ở gói trả phí).

## 5. Các thông số giới hạn (RPM, TPM, RPD…)

Mỗi model có ba giới hạn, vượt bất kỳ giới hạn nào cũng bị từ chối:

| Thông số | Tên đầy đủ | Nghĩa là | Ví dụ |
|---|---|---|---|
| **RPM** | Requests per minute | số lần gọi model tối đa trong một phút | RPM 15: lần gọi thứ 16 trong cùng phút bị từ chối |
| **TPM** | Tokens per minute | tổng token vào tối đa trong một phút | TPM 250.000: mỗi lần gọi 16.000 token thì được khoảng 15 lần một phút |
| **RPD** | Requests per day | số lần gọi tối đa trong một ngày | RPD 500: hết 500 lần thì phải chờ tới giờ làm mới |

Những điều cần biết thêm, theo tài liệu của Google:

- **Giới hạn tính theo project, không theo từng key.** Nhiều key tạo trong cùng một project dùng chung một hạn mức. Mười key hiện có chỉ nhân được hạn mức nếu chúng thuộc các project khác nhau.
- **RPD làm mới lúc 0 giờ giờ Thái Bình Dương**, tức khoảng 15 giờ Việt Nam.
- Google **không còn công bố bảng giới hạn cho từng model**; con số áp dụng cho project của bạn xem tại `aistudio.google.com/rate-limit`. Các trang ngoài Google ghi gói miễn phí của Flash-Lite khoảng 15 RPM, 250.000 TPM, 500 RPD, và gói trả phí bậc 1 khoảng 4.000 RPM; đây là số tham khảo. Con số 500 RPD khớp với những gì dự án đã gặp.
- Google ghi rõ: giới hạn công bố **không phải là cam kết**, sức phục vụ thật có thể thấp hơn.

Hai loại lỗi hay gặp, nguyên nhân khác hẳn nhau:

| Lỗi | Nghĩa là | Cách xử lý |
|---|---|---|
| **429** `RESOURCE_EXHAUSTED` | project đã chạm RPM, TPM hoặc RPD | chờ sang phút sau (RPM / TPM) hoặc tới giờ làm mới (RPD); dùng key của project khác; hoặc lên gói trả phí |
| **503** `UNAVAILABLE`, **504** | máy chủ Google đang quá tải với model đó | chỉ có thể chờ hoặc dùng model khác. Thêm key hay làm mới hạn mức đều không có tác dụng |

Lần đo đêm 24/11 bị đứng vì lỗi 503 ở `gemini-3.1-flash-lite` trên mọi key, không phải vì hết hạn mức.

## 6. Gói miễn phí và gói trả phí

| | Miễn phí | Trả phí bậc 1 |
|---|---|---|
| Điều kiện | có project đang hoạt động | gắn tài khoản thanh toán và **nạp trước tối thiểu 5 USD** |
| Tiền token | 0 đ | theo bảng ở mục 3 |
| Giới hạn RPM / RPD | thấp (Flash-Lite khoảng 15 RPM, 500 RPD) | cao hơn nhiều; không còn lo hết hạn mức ngày |
| Nội dung gửi lên | **được Google dùng để cải thiện sản phẩm** | **không** bị dùng để cải thiện sản phẩm |
| Trần chi tiêu | — | 250 USD một tháng cho bậc 1; thêm giới hạn 10 USD mỗi 10 phút |
| Lên bậc cao hơn | — | bậc 2: đã trả 100 USD và sau 3 ngày; bậc 3: đã trả 1.000 USD và sau 30 ngày |

Cách trả tiền:

- Người dùng mới mặc định là **trả trước** (Prepay): nạp tối thiểu 5 USD, tối đa 5.000 USD. Tiền nạp **hết hạn sau 12 tháng và không hoàn lại**.
- Khi số dư về 0, **mọi key của các project gắn với tài khoản thanh toán đó ngừng chạy** (lỗi 402) cho tới khi nạp thêm.
- Có thể bật tự nạp lại và đặt mức tự nạp tối đa mỗi tháng; có thể đặt trần chi tiêu cho từng project (Google ghi tính năng này còn thử nghiệm).
- Nâng từ miễn phí lên bậc 1 thường có hiệu lực ngay. Key cũ của project đó tự hưởng bậc mới, không cần tạo key khác.

## 7. Chatbot này dùng bao nhiêu token

Số đo lấy từ 12 lần đo đã chạy. Trong bộ 200 câu, 170 câu có số đo sạch (lượt không dính lỗi của Google); 30 câu còn lại được ước bằng trung bình của 170 câu kia. 22 câu do lớp luật trả lời, không gọi model nên không tốn token.

| Một câu hỏi (trung bình) | Token vào | Trong đó đã lưu sẵn | Token ra | Số lần gọi model |
|---|---|---|---|---|
| Trợ lý chính (`gemini-3.5-flash-lite`) | 16.070 | 6.360 | 324 | 1,7 |
| Evaluator (`gemini-3.1-flash-lite`), mỗi câu có gọi model | 6.570 | 2.980 | 209 | 1,1 |

Token vào lớn vì mỗi lần gọi trợ lý chính đều gửi kèm lời dặn hệ thống và mô tả 12 – 19 công cụ.

### Chi phí cho bộ 200 câu

Hai mức: **có giảm giá phần lưu sẵn** (Google nhận ra phần lời nhắc lặp lại, như đã thấy trong các lần đo) và **không có giảm giá nào** (mức trần).

| Phạm vi | Token vào | Token ra | Số lần gọi model | Có giảm giá phần lưu sẵn | Không giảm giá |
|---|---|---|---|---|---|
| **Một lượt 200 câu** | 4,38 triệu | 0,10 triệu | khoảng 530 | **1,01 USD** (26.500 đ) | **1,47 USD** (38.700 đ) |
| trong đó trợ lý chính | 3,21 triệu | 0,065 triệu | 332 | 0,78 USD | 1,13 USD |
| trong đó Evaluator | 1,17 triệu | 0,037 triệu | 196 | 0,23 USD | 0,35 USD |
| Một lượt tập test (77 câu) | 1,80 triệu | 0,040 triệu | khoảng 215 | 0,40 USD | 0,60 USD |
| **Cả lần đo chốt** (200 câu + tập test thêm hai lượt = 354 lượt hỏi) | 7,99 triệu | 0,18 triệu | khoảng 960 | **1,82 USD** (47.600 đ) | **2,68 USD** (70.300 đ) |

Tính ra mỗi câu hỏi khoảng 0,005 – 0,007 USD (130 – 190 đ). Con số này khớp với lần đo chốt trước đây trên bộ 375 câu: 0,0039 USD một câu, khi Evaluator bị bỏ qua ở một phần số lượt.

### Vì sao nên dự trù gấp đôi

- **Lượt phải chạy lại.** Khi Evaluator dính lỗi quá tải, câu đó không được tính và phải hỏi lại; lần hỏi lại vẫn tốn token của trợ lý chính. Đêm 24/11 gần như mọi lượt đều dính lỗi này.
- **Câu trả lời bị bắt viết lại.** Khi lớp kiểm hoặc Evaluator không chấp nhận câu trả lời, trợ lý phải viết lại, tốn thêm một lần gọi.
- **30 câu là số ước lượng**, gồm cả 10 câu nhóm mới chưa đo lần nào.

Vì vậy mức nên chuẩn bị cho một lần đo chốt là **4 – 5,5 USD**; mức nạp tối thiểu 5 USD vừa đủ, nạp 10 USD thì thoải mái cho cả các lượt thử thêm.

### Chi phí khi chatbot chạy thật

Mỗi câu khách hỏi tốn khoảng 0,005 – 0,007 USD. Một nghìn câu hỏi của khách khoảng 5 – 7 USD (131.000 – 183.000 đ). Con số này chưa gồm bước ghi nhớ chạy nền sau mỗi lượt của khách đã đăng nhập (thêm khoảng một lần gọi model nhỏ mỗi lượt).

## 8. Nếu quyết định nâng cấp

1. Vào Google AI Studio, mục API keys hoặc Projects, chọn **project chứa key muốn dùng** và bấm "Set up billing".
2. Chọn hoặc tạo tài khoản thanh toán (Cloud Billing), thêm thẻ, nạp trước tối thiểu 5 USD.
3. Xem giới hạn mới của project tại `aistudio.google.com/rate-limit`.
4. Chỉ project đã gắn thanh toán mới lên bậc trả phí. Các key thuộc project khác vẫn ở gói miễn phí.
5. Báo lại để tôi chỉnh cấu hình: khi đo bằng key trả phí thì chỉ nên để một key đó trong `.env`, nếu không bộ xoay key vẫn chia lượt gọi sang các key miễn phí.

Lưu ý trước khi nạp:

- Tiền nạp không hoàn lại và hết hạn sau 12 tháng.
- Nên đặt trần chi tiêu cho project (ví dụ 10 USD một tháng) để một lỗi lặp vô hạn không đốt hết tiền.
- Trả phí không bảo đảm hết lỗi 503. Nếu mục đích chính là chạy xong lần đo trong lúc Google đang nghẽn, cách chắc hơn vẫn là chạy vào giờ ít tải.

## 9. Những điều chưa chắc

- Giới hạn RPM / TPM / RPD cụ thể của từng model: Google chỉ hiện trong AI Studio theo từng project; các con số trong mục 5 lấy từ nguồn ngoài Google.
- Gói trả phí và chế độ Priority có giảm lỗi 503 hay không: tài liệu của Google không nói.
- Ngày ngừng `gemini-3.1-flash-lite` (7/5/2027) chỉ thấy ở nguồn ngoài Google.
- Chất lượng của các model khác trên chatbot này: chưa đo. Phép thử ở mục 4 chỉ là một câu ngắn lúc Google đang nghẽn.
- Trang ngừng hỗ trợ của Google và trang riêng của 3.5 Flash-Lite, 3.6 Flash, 3.8 Flash không tải được khi tra, nên ngày ngừng cụ thể của từng model chưa có.
- Mốc kiến thức (model biết tới thời điểm nào) không được ghi trên trang nào đã đọc.
- Thuế và phí ngân hàng trên hoá đơn thật: chưa tính.

## Nguồn

- Bảng giá chính thức: <https://ai.google.dev/gemini-api/docs/pricing>
- Giới hạn và các bậc sử dụng: <https://ai.google.dev/gemini-api/docs/rate-limits>
- Thanh toán: <https://ai.google.dev/gemini-api/docs/billing>
- Danh sách model: <https://ai.google.dev/gemini-api/docs/models>
- Nhật ký phát hành: <https://ai.google.dev/gemini-api/docs/changelog>
- Về "suy nghĩ" của model: <https://ai.google.dev/gemini-api/docs/thinking>
- Số tham khảo về giới hạn theo bậc (ngoài Google): <https://www.aifreeapi.com/en/posts/gemini-advanced-rate-limit>, <https://www.scriptbyai.com/gemini-api-rate-limits/>
- Số token và thời gian: các lần đo trong `backend/evals/runs/` của dự án; bảng giá dùng để tính nằm ở `backend/src/chatbot/chat/usage.py`.
