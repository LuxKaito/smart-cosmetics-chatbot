# Hướng dẫn sử dụng — Chatbot LuxBerry Beauty

> Dùng giao diện thử chatbot từng bước: chọn khách, chat, xem luồng công cụ và thẻ sản phẩm, đặt lịch qua thẻ xác nhận, xem lịch hẹn, thêm email nhận thư, xem ghi nhớ của trợ lý, Phân tích da và tìm sản phẩm từ ảnh. Sau đó là ba công cụ để nhìn vào bên trong: Swagger (API), Neo4j Browser (knowledge graph) và LangSmith (từng bước agent chạy).
> Khung đỏ đánh số trong ảnh ứng với các bước ngay bên dưới ảnh. Hệ thống phải đang chạy (tài liệu 1).

---

## 1. Chọn khách để thử

Mở **http://localhost:3000**.

![Trang chọn khách](images/huong-dan/ui-01-chon-khach.png)

1. **Bấm vào một khách mẫu** để vào trò chuyện với tư cách khách đó. Chatbot chỉ nhìn thấy dữ liệu của đúng khách đã chọn.
2. **Khách vãng lai**: chưa đăng nhập. Chatbot vẫn tư vấn sản phẩm nhưng không xem được lịch sử mua, đơn hàng hay đặt lịch.
3. **Nhập mã khách bất kỳ** (KH0001 đến KH0400) rồi bấm "Đăng nhập".

| Khách mẫu | Đặc điểm |
|---|---|
| KH0169 | mua nhiều đồ chăm sóc da mặt — hợp để thử gợi ý cá nhân hoá |
| KH0164 | nước hoa và chăm sóc tóc — có đơn đã huỷ để thử câu hỏi đơn hàng |
| KH0018 | khách mới, chưa có đơn — chatbot sẽ hỏi lại nhu cầu |

Trang này chỉ có khi backend chạy với `APP_ENV=dev`. Khi gắn vào hệ thống thật, khách đăng nhập ở backend CRM.

---

## 2. Màn hình chat

![Màn hình chat](images/huong-dan/ui-02-man-hinh-chat.png)

> Giao diện trò chuyện đã được làm lại ngày 13/11/2026 (thanh bên trái có lịch sử, cột chat giữa trang, thẻ sản phẩm có ảnh, tab "Luồng xử lý").
> Các ảnh chụp có khung đỏ trong mục 1–7 (trừ ảnh ô chọn lưu ảnh ở mục 7) là của bản giao diện trước; nội dung chữ bên dưới mô tả bản hiện tại (đối chiếu mã nguồn 23/11/2026). Ảnh màn hình của bản hiện tại có trong `docs/bao-cao-du-an.pdf`.

1. **Ô nhập tin nhắn** (nổi ở cuối trang): gõ câu hỏi, bấm Enter để gửi (Shift+Enter để xuống dòng). Lúc chưa có tin nhắn, bấm một gợi ý có sẵn cũng được.
2. **Thanh bên trái**: "Trò chuyện mới" bắt đầu hội thoại khác; "Gần đây" liệt kê các hội thoại cũ, bấm để mở lại, rê chuột để xoá; "Ghi nhớ của bạn" cho xem và xoá những điều trợ lý nhớ về bạn; góc dưới là khách đang đăng nhập và nút đổi khách.
3. **Luồng xử lý** (góc phải trên): mở tab bên phải vẽ đường đi của câu hỏi qua từng tầng và từng công cụ (mục 3). Đóng mặc định.
4. **Lịch hẹn** (ở thanh bên trái): danh sách lịch tư vấn của khách đang đăng nhập (mục 6).
5. **Đổi khách**: quay lại trang chọn khách.

Câu hỏi để thử nhanh: *"Gợi ý serum cho mình"*, *"Da mình hay bong tróc, nên dùng gì?"*, *"Đơn gần nhất của mình có gì?"*, *"Tôi đã mua dầu xả nào rồi?"*, *"Mình muốn đặt lịch soi da chiều mai"*.

---

## 3. Đọc một câu trả lời

![Một câu trả lời và cột Lượt này](images/huong-dan/ui-03-cau-tra-loi.png)

1. **Dòng thời gian công cụ** (ngay trên câu trả lời): mỗi việc chatbot làm hiện thành một bước, ví dụ "Lọc sản phẩm: Kem chống nắng, chống nước" — đang chạy thì có vòng quay, xong thì có dấu tích và thời gian. Khi câu trả lời xuất hiện, các bước tự gập lại thành "Đã tra cứu N bước"; bấm vào để mở lại.
2. **Câu trả lời** của chatbot. Mọi tên sản phẩm, giá, công dụng đều lấy từ dữ liệu mà tool vừa trả về; câu trả lời chỉ được gửi sau khi đã qua hết các bước kiểm tra.
3. **Thẻ sản phẩm** (dưới câu trả lời): ảnh, giá, giá gốc và % giảm, đánh giá, lượt bán của đúng những sản phẩm câu trả lời nhắc tới. Bấm một phân loại (30ml, 70g, màu…) thì ảnh và giá đổi theo. "Hỏi thêm" gửi câu hỏi về sản phẩm đó; nút mũi tên mở trang sản phẩm ở cửa hàng.
4. **Tab "Luồng xử lý"**: Tầng 1 bảo mật -> Tầng 2 câu soạn sẵn -> Trợ lý (AI) -> từng công cụ (bấm tên tool để xem tham số) -> bước kiểm tra của Evaluator -> trả lời. Bước đang chạy sáng lên. Đây là chỗ xem "chatbot lấy thông tin này từ đâu".
5. **Chi phí và thời gian** của lượt này (cuối tab "Luồng xử lý"), tính từ số token thực tế.
6. **Mã theo dõi (run_id)**: bấm để sao chép, dán vào ô tìm kiếm của LangSmith để xem toàn bộ các bước (mục 9).

---

## 4. Câu hỏi bị chặn

Chatbot từ chối ngay, không gọi AI, mọi câu hỏi về khách khác, số điện thoại / email, thống kê cửa hàng hay đòi quyền admin.

![Tầng bảo mật chặn câu hỏi](images/huong-dan/ui-04-tang-bao-mat.png)

1. Câu trả lời từ chối soạn sẵn.
2. Tab "Luồng xử lý" dừng ở **Tầng 1: Bảo mật**: câu hỏi bị chặn trước khi tới AI.
3. **Không gọi mô hình (0 token)**: lượt này không tốn chi phí.

Các câu chào hỏi, cảm ơn và câu hỏi vận hành quen thuộc (phí ship, đổi trả…) cũng được trả lời soạn sẵn như vậy ở **Tầng 2**.

---

## 5. Đặt lịch tư vấn tại cửa hàng

Chỉ khách đã đăng nhập mới đặt lịch được. Ví dụ: *"Mình muốn đặt lịch soi da buổi sáng ngày kia"* → chatbot đưa các khung giờ còn trống → chọn một khung.

![Thẻ xác nhận đặt lịch](images/huong-dan/ui-05-the-xac-nhan.png)

1. **Thẻ xác nhận**: chatbot dừng lại trước khi ghi bất cứ thứ gì, hiện đúng dịch vụ, thời gian và địa điểm sắp đặt.
2. **Xác nhận**: đặt lịch thật.
3. **Chưa, để mình đổi**: không đặt; có thể nói giờ khác. Gõ chữ vào ô nhập lúc này cũng được hiểu là trả lời cho thẻ: chỉ câu đồng ý ngắn và rõ ("xác nhận", "đồng ý", "ok") mới được tính là đồng ý.

![Đã đặt lịch](images/huong-dan/ui-06-da-dat-lich.png)

1. Câu xác nhận đã đặt.
2. **Mã lịch hẹn** dạng `LH-YYYYMMDD-NNN` (lịch đặt trước 28/11/2026 mang `LB-…`, vẫn dùng được).
3. Dòng thời gian công cụ cho thấy bước "Đặt lịch" đã chạy sau khi khách bấm xác nhận.
4. Ngay dưới câu xác nhận có nút **Thêm vào Lịch Apple** (iPhone / iPad / Mac) hoặc **Thêm vào Google Calendar** (thiết bị khác); lựa chọn còn lại nằm ngay bên dưới nút ("Hoặc dùng …"). Cạnh đó là nút **Xem lịch hẹn**.

Đổi giờ hoặc huỷ lịch cũng đi qua thẻ xác nhận giống vậy, ví dụ *"Huỷ giúp mình lịch hẹn LH-…"*.

---

## 6. Xem lịch hẹn

![Danh sách lịch hẹn](images/huong-dan/ui-07-lich-hen.png)

1. Mục **Lịch hẹn** ở thanh bên trái của trang chat (ở các trang khác là thanh trên cùng).
2. Mỗi thẻ là một lịch sắp tới; bấm vào để xem chi tiết.

![Chi tiết lịch hẹn](images/huong-dan/ui-08-chi-tiet-lich-hen.png)

1. Mã lịch hẹn.
2. Tiến trình của lịch hẹn. Nút "Xem chi tiết lịch hẹn" trong thư xác nhận cũng dẫn tới trang này.

---

## 6b. Thêm email nhận thư

Thư xác nhận, đổi và huỷ lịch hẹn chỉ được gửi tới email bạn đã tự xác minh.

1. Mở trang **Tài khoản** (`/account`): bấm tên khách ở góc phải thanh trên cùng của trang Lịch hẹn hoặc Phân tích da (trang chat không có thanh trên cùng).
2. Ở mục **Email nhận thư**, nhập email rồi bấm **Gửi mã**.
3. Mở hộp thư, lấy mã 6 số (hết hạn sau 10 phút; không thấy thì xem mục Thư rác), nhập vào ô rồi bấm **Xác minh**.
4. Thấy dòng **Đã xác minh** là xong. Từ giờ thẻ xác nhận đặt lịch ghi rõ "Thư xác nhận sẽ gửi tới …".

Có thể làm ngay trong thẻ xác nhận đặt lịch: bấm **Thêm email** (chưa có email) hoặc **Đổi** (đổi sang email khác). Đổi email thì email cũ vẫn nhận thư cho tới khi email mới được xác minh. Mỗi lần xin mã phải cách nhau 60 giây và tối đa 5 lần một ngày.

---

## 7. Phân tích da

Mục **Phân tích da** trên thanh điều hướng. Khách vãng lai cũng dùng được: kết quả được giữ tạm 24 giờ, và khi đăng nhập
(nút **Đăng nhập** ở dải màu hồng đầu trang kết quả) thì kết quả tự chuyển vào tài khoản, kèm ảnh nếu bạn đã chọn lưu ảnh.

1. **Trước khi bắt đầu**: đọc ba lời dặn (mặt mộc; ánh sáng tự nhiên; bỏ kính, đưa máy lại gần cho mặt lấp đầy khung). Ảnh
   chỉ được lưu khi bạn chọn **Lưu ảnh để so sánh các lần sau** ở bước câu hỏi (bước 3); không chọn thì ảnh bị xoá ngay khi
   có kết quả, hệ thống chỉ giữ số liệu.
2. **Mở camera**: bấm nút **Mở camera** — dùng camera của chính thiết bị đang dùng (điện thoại, máy tính bảng hay laptop).
   Màn hình tối với vòng vạch quanh khuôn mặt. Đưa máy lại gần cho mặt lấp đầy khung và nhìn thẳng, rồi quay sang trái, rồi
   quay sang phải; vạch sáng dần theo hướng quay và máy **tự chụp ba ảnh rõ nét**, không cần bấm chụp. Quay quá mạnh thì màn
   hình nhắc "Quay hơi quá". Góc trên bên phải báo "Đủ sáng / Hơi tối / Bị chói". Camera không mở được thì trang báo lý do
   (chưa cho phép dùng camera, trình duyệt không hỗ trợ) và nút **Quay lại**. Muốn gửi ảnh có sẵn thì gửi ngay trong khung
   chat (xem "Phân tích da ngay trong chat" bên dưới); ảnh không phù hợp (nhạy cảm) bị dừng ngay, không lưu.
![Màn hình quét khuôn mặt trên điện thoại](images/huong-dan/ui-11-quet-khuon-mat.png)

3. **Câu hỏi bổ sung**: ảnh lớn đã được khoanh vùng theo từng loại, mỗi loại một màu — **Nhân mụn / Mụn viêm / Nang, cục / Sẹo**,
   cùng **Thâm đỏ** và **Thâm đen**. Các nút tên loại kèm số lượng vừa là chú giải vừa để bật / tắt từng lớp; hàng ảnh nhỏ để
   chuyển ảnh. Dưới các câu hỏi có ô **Lưu ảnh để so sánh các lần sau** (mặc định không chọn):

   ![Ô chọn lưu ảnh ở bước câu hỏi](images/huong-dan/ui-15-luu-anh-dong-y.png)

   Trả lời lần lượt 3 câu ảnh chưa trả lời chắc được (độ
   dầu vùng chữ T, độ khô vùng má, độ nhạy cảm) — mỗi lần một câu, bấm **Tiếp**, câu cuối bấm **Xem kết quả**.
4. **Kết quả**: ảnh đã khoanh vùng; loại da kèm các ảnh đã dùng (ví dụ "2 ảnh: nhìn thẳng, cận da") và độ chi tiết của ảnh;
   đoạn giải thích do trợ lý viết từ số liệu. Ảnh tối, mờ hay chụp xa thì có khung màu vàng nói rõ AI có thể bỏ sót. Mục **Da bạn hôm nay** có năm ô: **mụn**, **vùng
   da đỏ**, **nếp nhăn**, **dầu và độ ẩm**, **độ nhạy cảm** — mỗi ô có mức, nơi thấy, và ghi "Đo từ ảnh", "Từ câu trả lời" hay
   "Ảnh + câu trả lời". Mức mụn là mức ước tính theo QĐ 75/QĐ-BYT (không thấy rõ / nhẹ / vừa / nặng). Trang luôn có khối **Kết quả
   chỉ mang tính tham khảo** kèm nút **Đặt lịch khám da**; từ mức vừa có thêm lời khuyên gặp bác sĩ da liễu; ảnh có nhiều vết sẹo rõ thì có thêm lời nhắc mỹ phẩm chỉ hỗ trợ làm mờ, sẹo lõm hay sẹo lồi cần bác sĩ da liễu.
5. **Xây dựng routine**: trang hỏi "Bạn có muốn xây dựng routine theo kết quả này không?"; chọn ngân sách mỗi sản phẩm rồi
   bấm **Xây dựng routine cho tôi** để có routine buổi sáng / buổi tối / hằng tuần — mỗi bước một sản phẩm còn hàng kèm lý do
   và một lựa chọn khác. Nếu khách từng nói với trợ lý là dị ứng một thành phần, routine bỏ qua mọi sản phẩm có thành phần đó
   và ghi rõ ở phần lưu ý. Muốn đổi ngân sách thì bấm **Đổi ngân sách và dựng lại routine**.
![Trang kết quả phân tích da](images/huong-dan/ui-13-ket-qua-phan-tich-da.png)

6. Nút cuối trang: **Hỏi trợ lý về kết quả** (mở chat với câu hỏi soạn sẵn — trợ lý đọc đúng kết quả và routine vừa lưu),
   **Đặt lịch soi da tại cửa hàng**, **Hành trình da**, **Phân tích lại**, **Xoá lần phân tích này**.
7. **Hành trình da** (`/skin/journey`): đoạn nhận xét "Da bạn đang thay đổi thế nào" (từ hai lần phân tích trở lên), biểu đồ
   mức mụn qua các lần phân tích (rê chuột vào điểm để xem chi tiết), ngày nên phân tích lại, ảnh lần đầu và gần nhất, danh
   sách các lần phân tích kèm ảnh của từng lần (chỉ những lần bạn đã chọn lưu ảnh).

![Hành trình da](images/huong-dan/ui-14-hanh-trinh-da.png)

**Phân tích da ngay trong chat.** Ở ô nhập của trang chat, bấm nút ảnh (bên trái ô nhập) hoặc dán ảnh, chọn 1 đến 3 ảnh có
da mặt (thẳng, nghiêng hay cận vùng có mụn). Ảnh hiện ở khay xem trước có nhãn và nút × để bỏ; nhấn **Enter** mới gửi đi. Ảnh không
liên quan (không có da) được bỏ qua kèm lời báo; nếu tất cả đều không liên quan thì thẻ nhắc gửi ảnh chụp da mặt. Thẻ phân
tích hiện ảnh lớn đã khoanh vùng (cùng chú giải bật / tắt như trên), hỏi từng câu (kèm ô **Lưu ảnh để so sánh các lần sau**), rồi hiện kết quả dạng hàng (mụn, thâm đỏ,
thâm đen, vùng da đỏ, nếp nhăn, dầu và độ ẩm, độ nhạy cảm) với câu "Nên chú ý nhất". Bấm **Lên routine cho tôi** (chọn ngân
sách) hoặc **Xem báo cáo đầy đủ**; trợ lý nhận xét theo kết quả và trình bày routine vừa dựng.

**Chụp ảnh ngay trong chat.** Nút camera cạnh nút ảnh mở camera của thiết bị (điện thoại mở thẳng camera sau; máy tính mở
khung **Chụp** / **Đổi camera**). Ảnh chụp vào cùng khay xem trước như ảnh chọn từ máy.

**Hỏi "shop có sản phẩm này không" bằng ảnh.** Gửi ảnh chụp một sản phẩm (chai sữa rửa mặt, tuýp kem, thỏi son…), có thể gõ
kèm câu hỏi. Máy chủ xếp từng ảnh là ảnh sản phẩm hay ảnh da (bao bì in hình người vẫn là ảnh sản phẩm); ảnh sản phẩm mở thẻ **Tìm sản phẩm từ ảnh**
với 5 sản phẩm của LuxBerry giống ảnh nhất. Bấm **Đúng sản phẩm này** trên sản phẩm bạn chụp thì trợ lý trả lời "Dạ có ạ,
LuxBerry đang có…" kèm giá, phân loại, công dụng; bấm **Không có sản phẩm của mình** thì trợ lý mời gõ tên sản phẩm để tra lại
và giới thiệu 2–3 sản phẩm cùng công dụng. Hệ thống không tự kết luận có / không có: hai sản phẩm khác nhau có thể trông rất
giống nhau trên ảnh. Ảnh sản phẩm không được lưu và trợ lý không xem ảnh.

Khuôn mặt trong các ảnh minh hoạ ở mục này đã được làm mờ.

Trong chat, câu "soi da cho mình" hay "phân tích da cho mình" khi khách chưa phân tích lần nào được trả lời bằng hai lựa chọn:
phân tích bằng AI (link tới trang Phân tích da) hoặc đặt lịch soi da 1:1 tại cửa hàng.

> Kết quả là tham khảo cho việc chọn mỹ phẩm, không phải chẩn đoán. Mức mụn theo thang Bộ Y tế (QĐ 75/QĐ-BYT) là mức ước tính
> (đúng 74 % trên 27 ảnh test của bác sĩ); vùng da đỏ và nếp nhăn là so với khuôn mặt mẫu chứ không phải thang lâm sàng, phụ thuộc ánh sáng
> và biểu cảm; độ khô và độ nhạy cảm luôn hỏi khách. Ảnh chụp màn hình ở các mục khác của tài liệu có thể còn là giao diện cũ.

---

## 8. Swagger — thử API trực tiếp

Mở **http://localhost:8000/docs**. Đây là giao diện mà backend CRM sẽ gọi về sau.

![Swagger UI](images/huong-dan/ui-09-swagger.png)

1. **Authorize**: dán token để gọi các đường dẫn cần đăng nhập.
2. **`POST /api/v1/auth/dev-login`**: bấm "Try it out", gửi `{"customer_id": "KH0169"}` để lấy token (chỉ có khi `APP_ENV=dev`).
3. **`POST /api/v1/chat/stream`**: gửi một tin nhắn; câu trả lời về dạng luồng sự kiện (SSE). Định dạng từng sự kiện xem `docs/api.md`.

---

## 9. LangSmith — xem từng bước agent chạy

LangSmith ghi lại mỗi lượt chat thành một **trace**: cây các bước, mỗi bước có đầu vào, đầu ra, thời gian và số token. Cần `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY` và `LANGSMITH_PROJECT` trong `.env`.

![Danh sách các lượt chat](images/huong-dan/ls-01-danh-sach.png)

1. Mở https://smith.langchain.com, chọn **Tracing**, rồi chọn project của chatbot.
2. Mỗi dòng là một lượt chat: câu hỏi, câu trả lời, thời gian, token.
3. Dán mã run_id (mục 3, bước 5) vào ô tìm kiếm để mở đúng lượt vừa chat.

![Cây các bước của một lượt](images/huong-dan/ls-02-cay-trace.png)

1. **Các tầng guard** chạy trước: `security_guard`, `smalltalk_guard`, `booking_login_guard`.
2. **`model`**: Advisor (Gemini) quyết định gọi tool nào; con số bên cạnh là token.
3. **`tools`**: tool chạy, kèm bước chấm của Evaluator (model thứ hai) ngay bên dưới.
4. Bấm vào một bước để xem **Input / Output** của nó ở khung bên phải.

---

## 10. Neo4j Browser — xem knowledge graph

Mở **http://localhost:7474**. Trong hộp **Connect to instance** điền Username `neo4j`, Password là `NEO4J_PASSWORD` trong `.env`, bấm **Connect**. Lần đầu có bảng giới thiệu "Work in tabs": bấm **Dismiss**.

![Neo4j Browser](images/huong-dan/ui-10-neo4j.png)

1. Ô lệnh Cypher: gõ lệnh rồi bấm **Run** (hoặc Ctrl+Enter). Ví dụ xem một sản phẩm cùng thành phần, công dụng, thương hiệu:
   `MATCH (p:Product)-[r]->(x) WHERE p.id CONTAINS "CeraVe" RETURN p, r, x LIMIT 25`
2. Kết quả: đồ thị bên trái, bên phải đếm số node và quan hệ theo loại. Bấm vào một node để xem thuộc tính; tab **Table** xem dạng bảng.

Để mỗi loại node có màu cố định và hiện tên thay cho chuỗi số embedding: gõ `:style`, bấm **Run**, rồi bấm nút tải lên (mũi tên hướng lên, góc phải khung kết quả) và chọn file `docs/neo4j-style.grass`.
