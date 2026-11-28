# Khảo sát dữ liệu công khai cho Phân tích da (18/11/2026)

Mục đích: tìm mọi bộ dữ liệu có thể dùng để huấn luyện từng chỉ số da. Ký hiệu nguồn: **[V]** đã mở trang gốc / bài báo;
**[S]** chỉ thấy qua kết quả tìm kiếm. Trang Roboflow Universe chặn truy cập tự động (403) nên chưa bộ nào ở đó được kiểm tra.

## Kết luận
- **Đã huấn luyện:** mụn — bản đầu trên ACNE04 + Acne04-v2 (một lớp), bản đang dùng trên AcneSCU (bảy loại tổn thương, xem `README.md`); nếp nhăn trên FFHQ-Wrinkle. Không còn bộ nào khác vừa tải
  được ngay, vừa có nhãn do chuyên gia làm, vừa ghi rõ giấy phép.
- **Lỗ chân lông, đốm nâu / nám, độ đỏ, quầng thâm, loại da: không có dữ liệu công khai đáng tin.** Các bài báo có dữ liệu tốt
  đều giữ kín. Các hãng làm bằng cách khác: đo màu trên ảnh, thiết bị chụp nhiều loại ánh sáng, bảng câu hỏi.
- **Ba nguồn đáng xin nhất** (phải gửi yêu cầu, không tải được): AcneSCU, AI-Hub 71645, SkinAnalysis.
- **Hầu hết dữ liệu chỉ cho dùng phi thương mại** (FFHQ, FFHQ-Wrinkle, ACNE04, AcneSCU...). Đưa vào bán hàng thật cần xin phép.
- **Bộ trên Kaggle / Hugging Face / Roboflow không dùng làm chuẩn được:** không rõ ai gán nhãn, giấy phép do người tải lên tự ghi,
  nhiều bộ là ảnh ACNE04 tải lại.

## Theo từng chỉ số

| Chỉ số | Bộ dữ liệu tốt nhất tìm được | Nhãn | Cách lấy | Kết luận |
|---|---|---|---|---|
| Mụn (đếm nốt) | ACNE04 + Acne04-v2 [V] | 32.443 nốt, chuyên gia | tải tự do, học thuật | **đã huấn luyện** |
| Mụn theo loại, sẹo, nám | AcneSCU (Zhang et al., JBHI 2023) [V]: 276 ảnh VISIA cả mặt | 31.777 vùng, 10 loại (mụn đầu đen / trắng, sẩn, mủ, nốt, sẹo lõm / lồi, nám, nốt ruồi), 6 bác sĩ | gửi thư cho tác giả (`github.com/pingguokiller/acnedetection`); phi thương mại | xin được thì dùng |
| Mụn trên ảnh selfie người Việt | AcneDet / Skin Detective (Huynh et al., Diagnostics 2022) [V]: 1.572 ảnh điện thoại | 41.859 ô, 4 loại, 4 bác sĩ | **không công bố** ("privacy issues") | liên hệ trực tiếp tác giả nếu muốn |
| Nếp nhăn | FFHQ-Wrinkle [V] | 1.000 mặt nạ vẽ tay | tải tự do, CC BY-NC-SA | **đang huấn luyện** |
| Nếp nhăn / đỏ / sắc tố (chấm điểm cả ảnh) | SkinAnalysis (Draelos et al., JOCD 2025) [V]: 3.662 ảnh | thang Glogau, Fitzpatrick wrinkle, đỏ 0–4, tăng sắc tố; bác sĩ da liễu chấm | xin tác giả liên hệ | xin được thì dùng |
| Độ ẩm, đàn hồi, sắc tố, lỗ chân lông (đo bằng máy) | AI-Hub 71645 "한국인 피부상태 측정 데이터" [V]: 13.936 ảnh người Hàn (máy ảnh, máy tính bảng, điện thoại) | số đo thiết bị + điểm chuyên gia theo 8 vùng mặt | **chỉ công dân Hàn Quốc được đăng ký**; dùng ở nước ngoài / thương mại cần thoả thuận riêng | xin được thì dùng (khó) |
| Lỗ chân lông | không có bộ nào do người gán nhãn được công bố | — | — | **không huấn luyện** |
| Đốm nâu / nám | chỉ có trong AcneSCU; bộ nám HHBSNet (501 ảnh VISIA) "theo yêu cầu hợp lý" [V] | mặt nạ | xin tác giả | **không huấn luyện** cho tới khi xin được |
| Độ đỏ | không có bản đồ / mặt nạ công khai | — | — | **đo màu** (xem dưới) |
| Quầng thâm, bọng mắt | không có bộ chấm điểm công khai; Nexdata bán 21.302 ảnh (8.206 có quầng thâm) [V] | — | mua | không huấn luyện |
| Loại da (dầu / khô) | chỉ có bộ Kaggle không rõ nguồn | nhãn theo thư mục | — | **hỏi khách** (đang làm) + đo độ bóng |
| Tông da (để kiểm tra công bằng) | SCIN (Google) [V], MST-E [V] | Fitzpatrick / Monk | tải tự do; MST-E **cấm dùng để huấn luyện** | chỉ để đánh giá |
| Mặt bình thường làm mẫu âm | FFHQ (đã có 1.000 ảnh) | không có nhãn; ~88 % không mụn theo Quattrini 2022 | — | đã dùng để đo báo nhầm (README mục 1) |

Bộ đã xem và loại: ACNE-DET (trùng AcneSCU), Fitzpatrick17k và DDI (ảnh bệnh da, không phải mặt mỹ phẩm), "Dermnet" trên Kaggle (ảnh
cào từ web, không có nhãn nốt), các bộ acne / skin type trên Kaggle và Hugging Face (không rõ nguồn, nhiều bộ là ACNE04 tải lại),
AI-Hub 71863 (ảnh tổng hợp, chỉ công dân Hàn), Hartmann et al. 2026 (3.203 selfie, cấm phân phối ảnh), MVNFP (kho rỗng).

## Các hãng làm gì khi không có dữ liệu
- **Chụp nhiều loại ánh sáng** (Canfield VISIA: ánh sáng thường, phân cực chéo, UV) để tách thành phần đỏ và nâu của da.
- **Chỉ số màu thay cho nhãn:** ITA° = arctan((L* − 50) / b*) cho tông da; độ đỏ theo kênh a* của CIELAB. Haut.AI chấm độ đỏ theo
  luật trên trán, má, mũi và ghi rõ là nhạy với màu ánh sáng.
- **Bảng câu hỏi cho loại da** (Baumann, 64 câu, 16 loại da).
- **Dữ liệu riêng rất lớn** (Haut.AI nói đã dùng hơn 3 triệu ảnh có chuyên gia gán nhãn).

## Việc chủ dự án có thể làm để có thêm dữ liệu
1. Gửi thư xin **AcneSCU** (loại mụn, sẹo, nám) — khả thi nhất.
2. Gửi thư xin **SkinAnalysis** (đỏ, sắc tố, nếp nhăn theo thang lâm sàng).
3. Liên hệ nhóm **Skin Detective** (ảnh selfie người Việt).
4. Thu ảnh của chính khách hàng (có đồng ý) — nguồn duy nhất đúng với người dùng thật của cửa hàng.

Chưa kiểm tra được: mọi bộ trên Roboflow Universe; dung lượng và cách tải của AI-Hub 71645; bộ lỗ chân lông PS-Net (3.750 ảnh, nhãn sinh
tự động) có công bố hay không; bộ ban đỏ trên Mendeley (10.17632/tjxzcpjycp).

## Kiểm tra các bộ dữ liệu trên Kaggle (19/11/2026)

Đã tải và kiểm tra 10 bộ (2,3 GB; đã xoá sau khi loại, chỉ giữ ảnh mẫu từng bộ ở `ml/skin/data/kaggle/_audit_sheets/`). Cách
kiểm tra: đếm ảnh gốc thật sau khi bỏ bản tăng cường của Roboflow, tìm ảnh trùng bằng dHash (trong bộ, giữa các tập, giữa các
lớp, với ACNE04), xem ảnh mẫu bằng mắt.

**Kết luận: không bộ nào đủ tin để huấn luyện loại da, lỗ chân lông, đốm nâu hay quầng thâm.**

| Bộ | Ảnh gốc thật (số tệp) | Vấn đề chính | Kết luận |
|---|---|---|---|
| killa92 (loại da) | 1.693 (4.093) | ảnh web / quảng cáo xếp theo từ khoá; ~80 % ảnh val / test có bản gốc nằm trong train; cùng một ảnh nằm ở hai loại da; mô tả ghi "không tăng cường" nhưng thực tế có | loại |
| shakyadissanayake (loại da) | 1.127 (3.152) | 79 % trùng với killa92; 424 tệp chép y nguyên; có cả ảnh đồ hoạ ghi chữ "DRY SKIN" | loại |
| shijo96john (lỗ chân lông, đốm nâu, loại mụn) | 76–520 mỗi lớp (4.233) | lỗ chân lông là ảnh cận cảnh phóng to bị mờ, không phải mặt; ảnh có dấu bản quyền Dermnet / kho ảnh; không có lớp "bình thường" | loại |
| ahmedismaiil (lỗ chân lông, đốm nâu) | lỗ chân lông chỉ 84 ảnh gốc (9.770) | mỗi ảnh gốc nhân ~19 bản; 25 % trùng lặp; 1.147 tệp là ảnh ACNE04 | loại |
| indahlestari23 (bọng mắt, lỗ chân lông, loại da) | 2.711 (4.547) | **toàn bộ** ảnh val và test là bản chép của ảnh train; nhãn loại da = "ảnh studio" so với "ảnh tự chụp" | loại |
| tiswan14 (loại mụn) | 219 (4.617) | mỗi ảnh gốc nhân ~21 bản; ~99 % ảnh val / test có nguồn trong train | loại |
| muhammadalirhojab (nám) | 183 | chỉ có ảnh dương tính, không giấy phép | loại |
| osmankagankurnaz (mụn) | 379 (927) | chỉ có "có mụn", thứ đã có | không cần |
| trainingdatapro (bọng mắt, đỏ) | 90 ảnh của 30 người | ảnh tự chụp ba góc, thật — nhưng chỉ là bản xem thử, 10 người mỗi lớp, giấy phép CC BY-NC-ND | chỉ để thử luồng |
| asmrgaming (loại nốt mụn) | 926 | 81,5 % là ảnh ACNE04; 7.067 ô có nhãn 6 loại nốt nhưng thưa (chỉ phủ ~19 % số nốt), không rõ ai gán | tín hiệu yếu |

Các bộ này chép lại lẫn nhau (trùng 25–79 %), không bộ nào nêu ai gán nhãn, và giấy phép người tải lên tự ghi không thể bao
trùm ảnh có dấu bản quyền bên trong. Một mô hình "loại da" học từ đây thực chất học phân biệt kiểu ảnh, không phải loại da.

Việc DUY NHẤT có thể thử: bộ phân loại LOẠI nốt mụn (đầu đen, đầu trắng, sẩn, mủ, nốt) trên từng ô cắt, dùng 7.067 ô của
asmrgaming, chạy sau mô hình phát hiện mụn hiện có — mang tính thử nghiệm (không rõ người gán nhãn, lớp "nốt" chỉ 230 ô,
phải chia theo mã ảnh ACNE04 để không rò rỉ sang tập test).

Dữ liệu huấn luyện được cho loại da / lỗ chân lông / đốm nâu / quầng thâm chỉ có thể đến từ ảnh của chính khách hàng (có đồng
ý, có bảng chấm điểm rõ ràng) hoặc một bộ có giấy phép và người chấm rõ ràng (AcneSCU, SkinAnalysis, AI-Hub — xem trên).

## Kiểm tra các bộ dữ liệu trên Roboflow Universe (19/11/2026)

Đã tìm qua 47 truy vấn (625 dự án), tải và kiểm tra 33 dự án (3,2 GB; đã xoá các dự án bị loại, chỉ giữ AcneSCU dùng để huấn luyện
và ảnh mẫu + báo cáo từng dự án ở `ml/skin/data/roboflow/_audit_sheets/`), cùng cách đã làm với Kaggle. Không dự án nào nêu nguồn ảnh hay người gán nhãn; "CC BY 4.0"
là giá trị mặc định của Roboflow, không chứng minh người tải lên có quyền với ảnh.

**Kết luận: không dự án nào huấn luyện được ngay.** Hai dự án có nhãn tốt thật nhưng không thuộc quyền của người tải lên:

| Dự án | Nội dung | Vì sao chưa dùng được |
|---|---|---|
| `detect-4fwbi/acnescu` | 275 ảnh cả mặt độ phân giải cao, 31.502 vùng, 10 loại (mụn đầu đen / trắng, sẩn, mủ, nốt, sẹo, nám, nốt ruồi) | là bản tải lại của bộ nghiên cứu **AcneSCU** (khớp số ảnh, số nhãn, tên lớp, độ phân giải). Tác giả chỉ phát khi liên hệ và chỉ cho phi thương mại; chữ "MIT" là do người tải lại tự ghi -> **phải xin phép tác giả** |
| `project-pnwn7/capstone_face` | 457 ảnh của 84 người, chụp studio 7 góc, nhãn kỹ cho mụn, sẹo mụn, đầu đen / trắng, quầng thâm, nếp nhăn | tên tệp giống bộ AI-Hub của Hàn Quốc (chưa xác nhận được); không rõ chủ. Chỉ 84 người; cách chia sẵn bị rò rỉ (77 % ảnh val có cùng ảnh gốc trong train) -> **cần biết chủ và xin phép** |

Các nhóm còn lại:
- **Quầng thâm / bọng mắt:** sáu dự án thực chất là MỘT kho 674 ảnh web chép qua lại, ảnh nào cũng gắn nhãn dù có quầng thâm hay
  không. Dự án duy nhất độc lập và có mức độ (`yogi-g8yw7/dark-circle-detection-dataset-webl7`, 855 ảnh) thì 87 / 91 ảnh mức "nặng"
  đến từ cùng một nguồn ảnh -> mô hình sẽ học nhận ra nguồn ảnh chứ không phải quầng thâm; nhiều ảnh là ảnh thẻ chụp lại.
- **Lỗ chân lông:** chỉ có một nguồn là ảnh soi da phóng to (không phải ảnh cả mặt), trùng với bộ Kaggle đã loại. Ba dự án tên
  "pore" khác không phải da (lỗ rỗng vật liệu, khí khổng lá cây).
- **Đốm nâu / nám:** ảnh có dấu bản quyền DermNet và quảng cáo phòng khám, ô nhãn chiếm một phần tư ảnh; một dự án "dark spots" là
  ảnh chuối và xoài.
- **Loại da:** cùng dữ liệu với các bộ Kaggle đã loại.
- **Loại nốt mụn:** ngoài AcneSCU, các dự án khác là ảnh ACNE04 / DermNet tải lại.

Như vậy sau ba lượt (dữ liệu công khai, Kaggle, Roboflow), kết luận không đổi: muốn có lỗ chân lông, đốm nâu / nám, quầng thâm
hoặc loại nốt mụn một cách đàng hoàng thì phải **xin phép tác giả AcneSCU** (đường khả thi nhất) hoặc thu ảnh của chính khách hàng.
