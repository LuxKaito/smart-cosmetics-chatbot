# Kế hoạch: phân loại tổn thương mụn và chấm mức độ theo chuẩn Bộ Y tế

Ngày 19/11/2026. Mục tiêu: Phân tích da nhận ra **từng loại mụn** và chấm **mức độ mụn trứng cá đúng hướng dẫn của Bộ Y tế**,
dùng thuật ngữ da liễu Việt Nam. Mô hình hiện tại chỉ có một lớp "mụn" nên không chấm đúng được.

## 1. Vì sao phải làm lại

- Mức độ trứng cá **phụ thuộc loại tổn thương**, không chỉ số lượng. Ví dụ: chỉ cần **trên 5 nang / cục** là mức **nặng**, dù tổng
  số nốt ít. Mô hình hiện tại không tách nhân mụn / sẩn / mụn mủ / nang nên không áp được luật này.
- Đếm chung một lớp rồi so với ngưỡng (đang làm) sẽ chấm sai ở hai phía: nhiều nhân mụn nhỏ bị đẩy lên cao, vài nang sưng to bị
  xếp nhẹ.
- Bài báo và trang y tế cho ta **luật chấm và thuật ngữ**. Mô hình chỉ học được từ **ảnh có bác sĩ đánh dấu từng loại tổn
  thương**, nên dữ liệu là việc quyết định.

## 2. Chuẩn y khoa áp dụng

**Nguồn chính:** QĐ 75/QĐ-BYT (13/01/2015), "Hướng dẫn chẩn đoán và điều trị các bệnh da liễu", mục Trứng cá. Bản mới hơn:
QĐ 4416/QĐ-BYT (06/12/2023). Bản 4416 là PDF scan nên chưa đọc được mục trứng cá; **bước 1 là đọc (OCR) và xác nhận** ngưỡng
có đổi hay không.

Thang QĐ 75, nguyên văn:
- Nhẹ: "dưới 20 tổn thương không viêm, hoặc dưới 15 tổn thương viêm hoặc tổng số lượng tổn thương dưới 30".
- Vừa: "có 20-100 tổn thương không viêm hoặc 15- 50 tổn thương viêm, hoặc 20-125 tổng tổn thương".
- Nặng: "trên 5 nang, cục hoặc trên 100 tổn thương không viêm, hoặc tổng tổn thương viêm trên 50 hoặc trên 125 tổng tổn thương".

Văn bản ghi mức nhẹ "tổng dưới 30" nhưng mức vừa "20–125 tổng". **Cách đọc áp dụng**: chạm bất kỳ điều kiện nào của mức cao
hơn là lên mức đó; vừa khi tổng từ 30 (cho khớp mức nhẹ). Văn bản không nói đếm cả mặt hay nửa mặt; ta đếm trên ảnh thấy
nhiều nhất (cận dưới của cả mặt).

| Mức | Nhân mụn (không viêm) | Tổn thương viêm (sẩn, mụn mủ) | Nang / cục | Tổng |
|---|---|---|---|---|
| Nhẹ | < 20 | < 15 | ≤ 5 | < 30 |
| Vừa | 20–100 | 15–50 | ≤ 5 | 30–125 |
| Nặng | > 100 | > 50 | > 5 | > 125 |

**Thang phụ (đối chiếu):** GAGS, được dùng trong nghiên cứu tại Việt Nam (Tạp chí Y Dược lâm sàng 108; Bệnh viện Da liễu Cần
Thơ, Bệnh viện Da liễu Trung ương). Điểm là tổng của hệ số từng vùng nhân với loại tổn thương nặng nhất ở vùng đó: nhẹ 1–18,
trung bình 19–30, nặng 31–38, rất nặng từ 39. Ta đã có sẵn vùng mặt (trán, má, mũi, cằm) nên tính được để kiểm chứng.

**Thuật ngữ** (theo QĐ 75, Tâm Anh, Vinmec, Bệnh viện Da liễu TP.HCM):

| Hiển thị cho khách | Thuật ngữ chuyên môn |
|---|---|
| Mụn đầu đen, mụn đầu trắng | nhân mụn (comedon) |
| Mụn viêm (nốt đỏ) | sẩn viêm |
| Mụn mủ | mụn mủ |
| Mụn sưng to, đau / mụn bọc | cục, nang |
| Thâm đỏ | hồng ban sau mụn |
| Thâm nâu, thâm đen | tăng sắc tố sau viêm |
| Sẹo rỗ (đáy nhọn, đáy vuông, đáy tròn) / sẹo lồi | sẹo lõm / sẹo lồi |
| Loại da | 5 loại: da thường, da khô, da dầu, da hỗn hợp, da nhạy cảm. Mụn là **tình trạng**, không phải loại da |

## 3. Mô hình cần nhận ra những gì

Một mô hình phát hiện nhiều lớp (YOLO11, đầu vào 1280, cùng cách chạy với mô hình hiện tại):
1. nhân mụn: đầu đen và đầu trắng (gộp hoặc tách tuỳ nhãn của dữ liệu),
2. sẩn viêm,
3. mụn mủ,
4. nang / cục,
5. nếu dữ liệu có nhãn thì thêm: sẹo lõm, sẹo lồi, tăng sắc tố sau viêm, hồng ban sau mụn.

## 4. Dữ liệu

| Nguồn | Có gì | Trạng thái | Dùng thế nào |
|---|---|---|---|
| **AcneSCU** (Zhang et al., JBHI 2023) | 275 ảnh mặt nhìn thẳng (máy VISIA), mỗi ảnh một người; nhãn đa giác: nhân mụn đóng 5.874, nhân mụn mở 3.293, sẩn 5.539, mụn mủ 1.267, **nang / cục 209**, sẹo lõm 8.732, sẹo lồi 765, nám 3.945, nốt ruồi 1.450; 6 bác sĩ | thư xin bản chính thức đã soạn (19/11, chưa xác nhận đã gửi); **user đồng ý dùng bản tải lại trên Roboflow cho đồ án, phi thương mại** (có sẵn ở `ml/skin/data/roboflow/detect-4fwbi__acnescu__v1`) | dữ liệu chính để huấn luyện nhiều lớp |
| **Skin Detective / AcneDet** (Huynh et al., Diagnostics 2022) | 1.572 **ảnh selfie người Việt**, 41.859 ô, 4 loại mụn, 4 bác sĩ | không công bố; cần liên hệ tác giả | đúng nhất với khách thật, nên xin |
| **ACNE04 + Acne04-v2** | 1.204 ảnh, 32.443 nốt, một lớp | đang dùng | huấn luyện trước (đếm nốt), không chấm loại |
| **Ảnh của chính LuxBerry** | ảnh khách đã đồng ý, bác sĩ da liễu của cửa hàng gán nhãn | chưa có | tập kiểm tra cuối cùng trên ảnh thật; về lâu dài là nguồn huấn luyện |

Không dùng các bộ Roboflow / Kaggle không rõ nguồn và người gán nhãn (đã kiểm tra, xem `ml/skin/DATASETS.md`).

**Quy trình gán nhãn ảnh LuxBerry** (khi có): khách đồng ý bằng văn bản → hai bác sĩ gán nhãn độc lập trên Label Studio theo
đúng các lớp ở mục 3 → đo độ đồng thuận giữa hai người (Cohen's kappa) → chỗ lệch thì thống nhất lại → chia theo người chụp
(không để ảnh của một người ở cả tập huấn luyện và tập kiểm tra).

## 5. Huấn luyện và đo

1. Huấn luyện YOLO11 nhiều lớp trên AcneSCU. Chia theo người chụp; ngưỡng từng lớp chọn trên tập val.
2. Đo **từng lớp** (AP, recall, precision), quan trọng nhất là recall của **nang / cục**, vì lớp này quyết định mức nặng.
3. Đo **độ khớp mức độ**: mức QĐ 75 do mô hình chấm so với mức tính từ nhãn bác sĩ: tỉ lệ đúng mức, và tỉ lệ chấm **thấp hơn**
   bác sĩ (lỗi nguy hiểm hơn chấm cao).
4. Đo trên ảnh selfie (Skin Detective hoặc ảnh LuxBerry) để biết mất bao nhiêu độ chính xác khi chuyển từ ảnh máy soi da sang ảnh
   điện thoại.
5. **Điều kiện đưa lên sản phẩm** (đề xuất, chốt cùng user): recall nang / cục ≥ 0,7 trên ảnh selfie; chấm thấp hơn bác sĩ ≤ 10 %.
   Chưa đạt thì giao diện không hiện mức độ (xem mục 7).

## 6. Chấm mức độ và hiển thị

- Áp **đúng bảng QĐ 75** trên số đếm THÔ theo từng lớp (không nhân hệ số hiệu chỉnh: recall đo trên ảnh VISIA không đúng cho
  ảnh selfie). Số đếm là cận dưới nên mức đưa ra là **mức tối thiểu**.
- Phát hiện **từ 1 nang / cục** → luôn khuyên khám bác sĩ (từ 6 là mức nặng). *Đã điều chỉnh khi làm:* chỉ tính nang mô hình
  chắc từ 0,30 (ở ngưỡng chung 0,10, 8,4 % mặt FFHQ bình thường bị báo có nang; ở 0,30 còn 1,6 %, số ảnh val có nang
  tìm được không đổi) — xem `ml/skin/README.md`.
- Một ảnh hoặc ảnh cận chỉ thấy một phần mặt → số đếm là cận dưới, ghi rõ "ít nhất mức …".
- Giao diện: mức độ theo Bộ Y tế, kèm số theo từng loại (ví dụ "nhân mụn 12 · sẩn viêm 9 · mụn mủ 3 · nang 1"), mỗi loại một màu
  khoanh, kèm tên chuyên môn.
- Khối "Kết quả chỉ mang tính tham khảo…" và nút "Đặt lịch khám da" luôn hiện (đã làm).

## 7. Trong lúc chờ dữ liệu

Mô hình hiện tại không biết loại mụn, nên **không thể chấm đúng thang Bộ Y tế**. Hai cách tạm thời (user chọn):
- **A (đề xuất):** không hiện chữ nhẹ / vừa / nặng. Chỉ hiện số nốt đã khoanh, kèm câu "Chưa phân loại được loại mụn (nhân
  mụn, mụn viêm, nang…) nên chưa chấm mức độ theo thang Bộ Y tế". Từ 14 nốt trở lên thì khuyên đặt lịch khám bác sĩ.
- **B:** giữ mức ước tính theo số nốt với ngưỡng chặt nhất (14 / 46) và ghi "ước tính tối thiểu, chưa tính loại mụn".

## 8. Rủi ro

- Không ai trả lời thư: không có dữ liệu nhiều lớp → giữ cách tạm thời ở mục 7. Song song nên bắt đầu thu ảnh LuxBerry.
- Ảnh VISIA khác ảnh điện thoại: mô hình có thể bỏ sót trên selfie (như mô hình hiện tại) → bắt buộc đo ở bước 5.4.
- Giấy phép: AcneSCU và Skin Detective chỉ cho phi thương mại; bán hàng thật cần xin phép riêng.
- Nhân mụn đầu trắng rất nhỏ, khó thấy trên ảnh điện thoại → số nhân mụn sẽ thấp hơn thực tế.

## 9. Thứ tự việc

1. [xong] Chuẩn bị dữ liệu AcneSCU (`ml/skin/prepare_acne_types.py`): 7 lớp mụn + sẹo, chia 221 / 27 / 27 ảnh, cắt ô 1280.
2. [đang chạy] Huấn luyện YOLO11n 1280 nhiều lớp (`ml/skin/train_acne.py --data … --no-single-cls`).
3. [xong] Mã chấm mức độ theo QĐ 75 trên từng loại (`classify.byt_level`), loại tổn thương trong kết quả, giao diện khoanh theo
   loại và chú giải từng nhóm; script đo `ml/skin/eval_acne_types.py`.
4. Đo theo mục 5, chốt ngưỡng tin cậy trên val, báo kết quả test; đưa lên nếu đạt.
5. OCR mục trứng cá của QĐ 4416/2023, xác nhận ngưỡng.
6. Soạn thư xin dữ liệu Skin Detective (ảnh selfie người Việt) để đo / tinh chỉnh trên ảnh điện thoại.
