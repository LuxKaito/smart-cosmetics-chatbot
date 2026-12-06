# Huấn luyện mô hình phân tích da

Mã nguồn huấn luyện và đo mô hình cho tính năng **Phân tích da**. Dữ liệu (`data/`), kết quả chạy (`runs/`) và môi trường
(`.venv/`) không đưa vào git.

## 1. Mụn — từng loại tổn thương, chấm mức theo QĐ 75/QĐ-BYT

Hướng dẫn chẩn đoán và điều trị bệnh da liễu của Bộ Y tế (QĐ 75/QĐ-BYT, 2015) chấm mức trứng cá theo SỐ TỔN THƯƠNG TỪNG LOẠI
(nhân mụn, tổn thương viêm, nang / cục), nên mô hình phải tách loại chứ không chỉ đếm "nốt mụn". Ngưỡng và cách đọc văn bản:
`chatbot.skin.classify.byt_level`.

### Dữ liệu
| Nguồn | Nội dung | Điều khoản |
|---|---|---|
| AcneSCU — Zhang et al., IEEE JBHI 2023 (bản tải lại trên Roboflow) | 275 ảnh mặt nhìn thẳng chụp bằng máy VISIA, mỗi ảnh một người; 6 bác sĩ vẽ đường viền 10 loại | phi thương mại; dùng cho đồ án, đã gửi yêu cầu bản chính thức tới tác giả |

Giữ 7 lớp: nhân mụn đóng / mở (`closed_comedo`, `open_comedo`), sẩn viêm (`papule`), mụn mủ (`pustule`), nang / cục
(`nodule`), sẹo lõm / lồi (`atrophic_scar`, `hypertrophic_scar`). Bỏ nám, nốt ruồi, "other" (thâm đã có phép đo màu riêng).

### Chuẩn bị (`prepare_acne_types.py`)
- Chia theo ảnh (mỗi ảnh một người), hạt giống 42: **train 221 · val 27 · test 27 ảnh**; ảnh có nang / cục (lớp hiếm, quyết
  định mức "nặng") được rải đều vào cả ba tập.
- Ảnh thu về cạnh dài 2560 px rồi cắt ô 1280 px (bước 960) — gần với khung mặt mà API đưa vào mô hình.
- Số tổn thương train: 4.635 nhân mụn đóng · 2.762 nhân mụn mở · 4.355 sẩn · 986 mụn mủ · 176 nang / cục · 7.316 sẹo lõm ·
  545 sẹo lồi.

### Huấn luyện (`train_acne.py`)
Máy: RTX 3050 Laptop 4 GB. Môi trường riêng `ml/skin/.venv` (ultralytics chỉ cần lúc huấn luyện, không nằm trong dependency của chatbot):
```
uv venv ml/skin/.venv --python 3.13
uv pip install --python ml/skin/.venv/Scripts/python.exe ultralytics onnx onnxruntime onnxslim
ml/skin/.venv/Scripts/python.exe ml/skin/train_acne.py --model yolo11n.pt --batch 4 --name acne_types_y11n_1280
```
- YOLO11n, đầu vào 1280 px, 1.326 ô train. Máy bị treo hai lần khi huấn luyện (màn hình xanh VIDEO_TDR_ERROR, sau đó lỗi cuDNN
  EXECUTION_FAILED ở vòng ~110) — GPU laptop quá nóng. Đã chạy tiếp với batch nhỏ hơn rồi dừng; dùng bản tốt nhất trên val
  (vòng 77). Tệp: `models/skin/acne_types_luxberry_y11n_1280.onnx`.
- Ultralytics theo giấy phép AGPL-3.0.

### Kết quả trên 27 ảnh test cả mặt (`eval_acne_types.py`, qua đúng lớp `AcneDetector` của API)
Khớp theo tâm: một khung dự đoán đúng khi tâm nằm trong một khung nhãn cùng loại. Ngưỡng tin cậy chọn trên **val** theo quy
tắc ghi trước: mức QĐ 75 đúng nhiều nhất trong các ngưỡng không chấm nhẹ hơn bác sĩ -> **0,10** (val: đúng 78 %, chấm nhẹ hơn
0 %). Test chỉ dùng để báo cáo:

| Lớp | Precision | Recall | F1 | Nhãn |
|---|---|---|---|---|
| Nhân mụn đóng | 0,48 | 0,44 | 0,46 | 653 |
| Nhân mụn mở | 0,26 | 0,34 | 0,29 | 272 |
| Sẩn viêm | 0,61 | 0,53 | 0,57 | 656 |
| Mụn mủ | 0,59 | 0,55 | 0,57 | 185 |
| Nang / cục | 0,60 | 0,45 | 0,51 | 20 |
| Sẹo lõm | 0,47 | 0,44 | 0,45 | 689 |
| Sẹo lồi | 0,62 | 0,42 | 0,50 | 81 |

**Mức độ QĐ 75 trên test: đúng 74 % (20 / 27), chấm nhẹ hơn bác sĩ 15 % (4 ảnh), nặng hơn 11 % (3 ảnh), không ảnh nào lệch quá
một mức.** Điều kiện đặt trong kế hoạch (chấm nhẹ hơn <= 10 %, recall nang / cục >= 0,7) — **chưa đạt** cả hai, nên giao diện ghi rõ "mức ước tính theo thang
Bộ Y tế" và luôn có khối "Kết quả chỉ mang tính tham khảo… đặt lịch soi da & tư vấn 1:1 với bác sĩ da liễu tại LuxBerry".

### Báo nhầm trên mặt người bình thường (`acne_on_ffhq.py`)
1.000 ảnh FFHQ (ảnh đời thường, KHÔNG có nhãn mụn; mốc tham chiếu: Quattrini et al. 2022 cho bác sĩ chấm 2.307 ảnh FFHQ, khoảng
88 % "không mụn"). Đếm trên CẢ ảnh, kể cả tóc / nền / môi, nên là cận trên (API chỉ đếm trong vùng da):

| Ngưỡng | Không thấy rõ | Nhẹ | Vừa | Nặng | Có nang / cục |
|---|---|---|---|---|---|
| **0,10 (đang dùng)** | 57,6 % | 39,7 % | 2,4 % | 0,3 % | 8,4 % |
| 0,20 | 81,0 % | 18,2 % | 0,6 % | 0,2 % | 3,6 % |
| 0,30 (chỉ cho nang / cục) | | | | | 1,6 % |

Luật cũ "có nang / cục là khuyên gặp bác sĩ" sẽ khuyên nhầm ~8 % người bình thường. Vì vậy nang / cục chỉ đủ để khuyên gặp bác
sĩ khi mô hình chắc từ **0,30** (`classify.NODULE_SURE`): ngưỡng cao nhất mà số ảnh val có nang được phát hiện không giảm (4 / 8;
test 4 / 8), báo nhầm trên FFHQ còn 1,6 %. Nang / cục dưới ngưỡng đó vẫn được đếm và khoanh trên ảnh.

### Sẹo: khi nào đủ tin để khuyên gặp bác sĩ (24/11/2026)
Sẹo không nằm trong thang QĐ 75 nên không đổi mức mụn. Trên 27 ảnh val, hai lớp sẹo gộp lại: precision 0,53, recall 0,58 (sẹo lõm
0,51 / 0,61; sẹo lồi 0,64 / 0,36). Trên 1.000 mặt FFHQ bình thường (tính cả ảnh, là mức trần), mô hình báo ít nhất một khung sẹo ở
65,7 % ảnh, nên một khung lẻ không đủ tin. Lời khuyên về sẹo (`classify.SCAR_SURE`, `SCAR_ADVICE_FROM`) bật khi một ảnh có từ 5
khung sẹo điểm từ 0,30:

| Quy tắc | Ảnh có từ 10 sẹo theo nhãn bác sĩ (44 ảnh val + test) | Ảnh có 3–9 sẹo (9 ảnh) | Mặt FFHQ bình thường (1024 px, tính cả ảnh) |
|---|---|---|---|
| điểm ≥ 0,20, từ 5 khung | 89 % | 44 % | 9,0 % |
| **điểm ≥ 0,30, từ 5 khung (đang dùng)** | 82 % | 22 % | 4,8 % |
| điểm ≥ 0,30, từ 8 khung | 57 % | 0 % | 2,1 % |

Cột FFHQ đo ở ảnh 1024 px, một lượt; chưa có bộ mặt bình thường độ phân giải cao (chế độ chia ô như ảnh khách gửi) để đo lại.

### Sẹo: khung nào được khoanh và đếm (`classify.SCAR_MIN`, `SCAR_MAX_SIZE`)
Ảnh cận khách chụp sát má có dính cánh mũi: mô hình khoanh rãnh cánh mũi / bóng đổ thành "sẹo" với khung TO và điểm THẤP (một lần
phân tích thật: bốn khung rộng 5–9 % cạnh ảnh, điểm 0,13–0,18; frontend vẽ thành vòng xanh to). Mụn vẫn giữ ngưỡng chung 0,10; khung
sẹo chỉ được giữ khi **điểm ≥ 0,20 VÀ cạnh dài ≤ 5 % cạnh dài ảnh** (99 % sẹo có nhãn bác sĩ nhỏ hơn 5,1 % cạnh ảnh).

Đo trên 120 ảnh cận dính cánh mũi dựng từ mặt FFHQ bình thường (phóng lên 2250 x 3000 như ảnh khách) và 216 ảnh cận dựng từ 27 ảnh
val có nhãn bác sĩ (phóng x1 / x2, làm mịn như ảnh điện thoại), qua đúng `_closeup`:

| Luật | Ảnh còn khung sẹo to (≥ 6 %) | Recall sẹo x1 / x2 | Precision x1 / x2 |
|---|---|---|---|
| điểm ≥ 0,10 (cũ) | 102 / 120 | 0,51 / 0,58 | 0,59 / 0,46 |
| điểm ≥ 0,20 | 73 / 120 | 0,41 / 0,51 | 0,71 / 0,56 |
| điểm ≥ 0,30 | 51 / 120 | 0,32 / 0,43 | 0,77 / 0,62 |
| **điểm ≥ 0,20 và cỡ ≤ 5 % (đang dùng)** | **0 / 120** | 0,40 / 0,45 | 0,71 / 0,55 |

Chỉ nâng ngưỡng điểm không đủ: khung to còn ở nhiều ảnh; giới hạn cỡ bỏ hết (điều này đúng theo cách đặt luật, nên số đáng xem
là các số sau). Trên 120 ảnh cận dính cánh mũi: ảnh còn khung sẹo SÁT rãnh mũi 65 -> 38, số khung sẹo trung bình mỗi ảnh 37,7 ->
13,7 — vẫn còn vòng sẹo NHỎ gần mũi ở khoảng một phần ba số ảnh. Cái giá: bỏ sót thêm khoảng 10 % sẹo mờ (ảnh cả mặt val: recall
0,57 -> khoảng 0,46). Vết thâm (`marks.py`) vốn đã hay khoanh rãnh mũi: 85 / 120 ảnh trước khi đổi, 90 / 120 sau khi đổi
(khung sẹo bị bỏ không còn che chỗ đó) — chưa xử lý.

### Nang / cục: cùng kiểu với sẹo (`classify.NODULE_MIN`, `NODULE_MAX_SIZE`)
Ảnh cận không có điểm mốc nên môi không bị loại, và màu môi lọt qua bộ lọc màu da: một lần phân tích trên production khoanh cả môi
thành "nang / cục" (điểm 0,168, cạnh 21 % ảnh). Nang thật có nhãn bác sĩ lớn nhất khoảng 6 % cạnh ảnh cả mặt (ảnh cận phóng khoảng
2 lần). Khung nang chỉ được giữ khi **điểm ≥ 0,20 VÀ cạnh dài ≤ 15 % cạnh ảnh**. Đo trên 120 ảnh cận má + môi dựng từ mặt FFHQ bình
thường: ảnh có khung nang trên môi 11 -> 4, có khung nang to (≥ 8 %) 13 -> 2. Cái giá trên ảnh có nhãn bác sĩ (chỉ 13 nang trong val,
số đo dao động lớn): recall nang cả mặt 0,31 -> 0,23, ảnh cận x1 0,62 -> 0,33, x2 giữ 0,50. Lời khuyên gặp bác sĩ vẫn chỉ dựa trên nang
điểm từ `NODULE_SURE` (0,30).

### Vết thâm: chỉ hiện 12 vùng đậm nhất (`marks.MAX_MARKS`)
Vết thâm đo bằng màu, không có dữ liệu nhãn để chỉnh ngưỡng. Ảnh cận từng hiện 34 vùng, nhiều vùng nhạt là bóng đổ cạnh mũi; nay chỉ
hiện 12 vùng đậm nhất (danh sách vốn xếp đậm trước). Đây là giới hạn hiển thị, không phải cải thiện độ chính xác.

Màu không tách được sẹo lõm với thâm đỏ: 54 % sẹo lõm có nhãn bác sĩ đỏ hơn da quanh nó (Δa* ≥ 3). Sẹo lồi thì ngược lại: sáng
hơn và không đỏ (Δa* trung vị −1,1, ΔL* +3,1; chỉ 4 % đỏ rõ).

### Ảnh cận: bỏ nốt và vết thâm nằm trên môi, mắt, mày (`chatbot/skin/parsing.py`)
Ảnh cận không có điểm mốc, nên trước đây chỉ lọc bằng màu da: môi, mí mắt, chân mày lọt qua và bị khoanh thành mụn / sẹo / thâm.
Nay mỗi ảnh cận được chạy qua mô hình phân vùng khuôn mặt **BiSeNet ResNet18** (`github.com/yakhyo/face-parsing`, mã MIT, trọng số
huấn luyện trên CelebAMask-HQ, chỉ dùng phi thương mại; tệp `models/skin/face_parsing_bisenet_r18.onnx`, khoảng 180 ms / ảnh trên CPU).
Nốt và vết thâm bị bỏ khi tâm nằm trên mày, mắt, kính, tai, khuyên tai, miệng, môi hoặc vòng cổ. Bộ lọc màu da vẫn giữ.

Nền, tóc, mũ, áo **không** dùng để lọc: bản thử đầu tiên chỉ giữ lớp "da" và làm mất mụn thật, vì trên ảnh chụp sát da mô hình gọi
nhầm trán / má trần là "mũ" (370 nốt có nhãn bác sĩ) hay "nền" (212 nốt). Đo trên 216 ảnh cận dựng từ ảnh VAL có nhãn bác sĩ:

| | Chỉ màu da | Giữ lớp "da" (bỏ) | Bỏ môi / mắt / mày (dùng) |
|---|---|---|---|
| Recall mụn | 0,458 | 0,401 | 0,453 |
| Recall sẹo | 0,407 | 0,316 | 0,407 |
| Recall nang (16 nốt) | 3 / 16 | 2 / 16 | 3 / 16 |

Soi lỗi trên ảnh cận cắt từ 129 mặt thật (FFHQ + ACNE04), số lần khoanh rơi vào môi: mũi + má 285 -> 102, mắt + má 47 -> 0,
quai hàm 127 -> 17; rơi vào mày ở ảnh mắt + má 41 -> 13. Ảnh có lỗi: mũi + má 106 -> 73 / 128, quai hàm 77 -> 54 / 101.
Chưa xử lý: mũ và tóc trên ảnh cận vùng trán (ảnh có lỗi 86 -> 83 / 102); bộ râu được mô hình coi là da.

### Giới hạn đã biết
- Test chỉ 27 ảnh: mỗi tỉ lệ có sai số khoảng ±17 điểm phần trăm.
- Ảnh huấn luyện là ảnh máy soi da VISIA (ánh sáng chuẩn, độ phân giải cao). Chưa đo trên ảnh selfie của khách thật; trên ảnh
  điện thoại mô hình dễ bỏ sót nốt nhỏ (nhân mụn) hơn.
- Nhân mụn mở (đầu đen) là lớp yếu nhất (F1 0,29); nang / cục chỉ có 176 mẫu train.
- Dữ liệu phi thương mại: đưa vào kinh doanh thật cần xin phép tác giả hoặc thay dữ liệu.

### Thử trên ảnh điện thoại thật (23/11/2026)
Bốn ảnh cận da một người dùng tự chụp bằng điện thoại (hai má, trán; phòng có rèm màu vàng), chạy qua đúng đường xử lý của API.

**Cổng "ảnh có thấy da".** Ảnh trán bị từ chối: ánh sáng hắt từ rèm làm kênh Cr của da xuống dưới 135, tỉ lệ điểm ảnh màu da xuống
dưới ngưỡng 20 %. Khung màu da được nới (Cr từ 130) và ngưỡng diện tích nâng lên. Số ảnh qua cổng:

| Cổng | 300 ảnh sản phẩm (cần chặn) | ACNE04 nguyên ảnh | ACNE04 cắt cận má | AcneSCU test | mặt FFHQ | 4 ảnh mới |
|---|---|---|---|---|---|---|
| Cr ≥ 135, da ≥ 20 %, mảng ≥ 12 % (cũ) | 60 | 100 / 100 | 100 / 100 | 27 / 27 | 99 / 100 | 3 / 4 |
| **Cr ≥ 130, da ≥ 25 %, mảng ≥ 15 % (đang dùng)** | 61 | 100 / 100 | 100 / 100 | 27 / 27 | 99 / 100 | 4 / 4 |

Ảnh sản phẩm còn được CLIP tách riêng trước bước này (`chatbot.vision.products`), nên cổng màu da chỉ là lớp thứ hai.

**Số tổn thương** (ảnh gửi nguyên cỡ 1920 x 2560 như frontend gửi, mô hình chạy thêm bốn ô):

| Ảnh | Nốt mụn (nhân mụn + viêm) | Vết sẹo | Mức |
|---|---|---|---|
| má phải | 10 (9 + 1) | 8 | nhẹ |
| má trái | 8 (8 + 0) | 16 | nhẹ |
| má trái, ảnh thứ hai | 13 (13 + 0) | 8 | nhẹ |
| trán | 12 (10 + 2) | 4 | nhẹ |

Xem lại bằng mắt (chưa có nhãn bác sĩ nên không tính được precision / recall): hai nốt viêm có đầu trắng ở trán được khoanh đúng,
nhân mụn ở trán và thái dương được khoanh một phần (cụm nốt li ti ở vùng da bóng bị bỏ sót); các khung "sẹo lồi" trên má nằm ở
những mảng da sáng hơn xung quanh (Δa* ≈ 0, ΔL* +2,5 đến +6, giống sẹo lồi có nhãn bác sĩ: Δa* −1,1, ΔL* +3,1), ảnh chụp thẳng
không cho biết lồi hay lõm; một khung sẹo rơi vào lông mày. Ba ảnh cận của ba vùng khác nhau không được
cộng lại (mỗi loại lấy ảnh thấy nhiều nhất, vì ảnh cận có thể chụp trùng một vùng): cộng lại sẽ là 27 nhân mụn + 3 nốt viêm, sát
ngưỡng "vừa" (tổng từ 30) của QĐ 75.

**Ảnh cận nhỏ có nên phóng to không** (`closeup_scale.py`): 81 ảnh cận 1200 x 1600 cắt từ 27 ảnh val có nhãn bác sĩ, ngưỡng 0,10;
"một lượt" là cách mô hình chạy với ảnh hẹp hơn 1792 px, "phóng x2" đưa ảnh sang chế độ chia ô.

| Ảnh cận | Cách chạy | Precision | Recall | F1 | Mức đúng | Chấm nặng hơn nhãn |
|---|---|---|---|---|---|---|
| nét | một lượt | 0,52 | 0,52 | 0,52 | 88 % | 10 % |
| nét | phóng x2 | 0,43 | 0,59 | 0,50 | 83 % | 17 % |
| mịn như ảnh điện thoại | một lượt | 0,52 | 0,48 | 0,50 | 99 % | 1 % |
| mịn như ảnh điện thoại | phóng x2 | 0,44 | 0,56 | 0,49 | 81 % | 19 % |

Phóng to tìm thêm được nốt nhưng báo nhầm nhiều hơn và chấm nặng hơn nhãn, nên ảnh nhỏ không được phóng to. Cải thiện trên ảnh
điện thoại cần ảnh điện thoại có nhãn bác sĩ để đo và huấn luyện thêm.

### Đo phụ trên ACNE04
`prepare_acne.py`, `eval_acne.py`, `acne_resolution.py` dùng ACNE04 (Wu et al., ICCV 2019, học thuật) và nhãn Acne04-v2
(Gazeau et al., MICCAI 2024). Mô hình một lớp "acne" huấn luyện trên bộ này (recall 0,63 trên 238 ảnh test) đã được thay bằng
mô hình tách loại ở trên vì không chấm được mức theo QĐ 75. Các script còn giữ vì ngưỡng độ nét `classify.DETAIL_OK` và số đo
của bộ lọc ảnh nhạy cảm / bộ lọc màu da dùng ảnh ACNE04.

### Thử bản 2: học thêm ảnh chụp thường (ACNE04) — KHÔNG thay mô hình
Kiểm thử 100 ảnh ACNE04 (`test_phan_tich_da_100.py`) cho thấy mô hình đang dùng đếm thiếu ở mụn nặng (chuyên gia đếm 24–58 nốt
viêm, hệ thống 9–11). Bản 2 học tiếp từ bản đang dùng trên AcneSCU train + ACNE04 có nhãn Acne04-v2 (Gazeau et al., MICCAI 2024,
`github.com/AIpourlapeau/acne04v2`, 32.443 nốt, một lớp; học thuật):
- `prepare_acne04_types.py`: loại tổn thương của mỗi nốt chuyên gia lấy từ mô hình đang dùng (dự đoán mụn có tâm trong vòng tròn);
  không khớp thì gán sẩn viêm (50 % số nốt). Thêm nốt mụn mô hình thấy chắc (≥ 0,40) ngoài vòng tròn vì chuyên gia ACNE04 không đếm
  nhân mụn và ở ảnh nặng chỉ khoanh một phần. Loại ảnh test / dev theo tên và ảnh gần trùng (dHash); chuyển 12 ảnh mức 3 có nhãn
  v2 từ test sang học. Số ô ACNE04 = số ô AcneSCU (1.326 train / 162 val).
- `train_acne.py --model …/best.pt --data acne_mix.yaml --lr0 0.002`: SGD, 60 vòng (lỗi CUDA ở vòng 31, chạy tiếp batch 2), bản tốt
  nhất vòng 30. `CONF` chọn trên AcneSCU val theo quy tắc cũ: 0,05.
- Điều kiện ghi trước khi huấn luyện, đo bằng `so_sanh_mo_hinh.py` qua đúng đường chạy của API:

| Phép đo | Bản đang dùng | Bản 2 | |
|---|---|---|---|
| AcneSCU test: mức QĐ 75 đúng / chấm nhẹ hơn bác sĩ | 74,1 % / 14,8 % | 70,4 % / 3,7 % | đạt |
| AcneSCU test: F1 trung bình 7 lớp (cho giảm tối đa 0,03) | 0,479 | 0,439 | **trượt** |
| ACNE04 88 ảnh: Spearman viêm + nang với chuyên gia (≥ 0,60; bootstrap P(mới > cũ) ≥ 0,9) | 0,525 | 0,66 (P = 0,995) | đạt |
| ACNE04: lệch ≤ 1 bậc Hayashi / trung vị viêm + nang ở ảnh mức 2–3 (≥ 14) | 81,6 % / 9 | 93,1 % / 35 | đạt |
| ACNE04 ảnh mức 0: chấm "vừa" trở lên (≤ 5) / trung vị viêm + nang (≤ 2) | 5 / 1 | 6 / 8 | **trượt** |
| 1.000 mặt FFHQ: chấm "vừa" trở lên | 2,7 % | 0,7 % | đạt |
| 120 ảnh cận dính cánh mũi: còn sẹo sát rãnh | 38 | 0 | đạt |

Bản 2 hết đếm thiếu ở mụn nặng nhưng ĐẾM DƯ nốt viêm ở người mụn nhẹ (trung vị 8 so với 2 của chuyên gia) — gần như chắc do gán
"sẩn viêm" mặc định cho nửa số nốt chuyên gia. Khách mụn nhẹ sẽ bị báo nặng hơn, nên giữ bản đang dùng. Hướng tiếp: gán loại cho nốt
không khớp bằng cách khác (bỏ hẳn, hoặc chỉ dùng khung chuyên gia khi mô hình thấy có tổn thương), và chọn `CONF` trên tập dev ACNE04.

## 2. Nếp nhăn

### Dữ liệu
| Nguồn | Nội dung | Điều khoản |
|---|---|---|
| FFHQ-Wrinkle — Kim et al., ICPR 2024 (`github.com/labhai/ffhq-wrinkle-dataset`) | 1.000 mặt nạ nếp nhăn vẽ tay (3 người vẽ) trên ảnh FFHQ 1024x1024; thêm 50.000 mặt nạ "yếu" sinh tự động | **CC BY-NC-SA 4.0 — phi thương mại**, ghi nguồn, chia sẻ cùng giấy phép |
| FFHQ — Karras et al., CVPR 2019 | ảnh mặt 1024x1024 đã căn chỉnh (lấy đúng 1.000 mã từ bản sao `marcosv/ffhq-dataset` trên Hugging Face) + 68 điểm mốc mỗi ảnh | CC BY-NC-SA 4.0; từng ảnh Flickr có giấy phép riêng |

Không dùng 50.000 mặt nạ yếu: cần tải ~7 GB mặt nạ và ~60 GB ảnh, trong bài báo chỉ thêm khoảng 0,02 JSI so với U-Net đã học
ImageNet (0,466 -> 0,483).

### Chuẩn bị (`prepare_wrinkle.py`)
- **Test = đúng 100 ảnh trong `test_file_lists.txt` của tác giả** (so được với bài báo: U-Net tốt nhất JSI 0,483 / F1 0,644; U-Net
  ResNet-50 học ImageNet JSI 0,466 / F1 0,630). 900 ảnh còn lại: train 800 / val 100, hạt giống 42.
- Mỗi ảnh kèm ba điểm mốc (tâm hai mắt, giữa hai khoé miệng) để chia vùng **trán / quanh mắt / quanh miệng**.
- Mặt nạ tính cả nếp do biểu cảm (cười -> rãnh mũi má, đuôi mắt). Sản phẩm phải yêu cầu **mặt thả lỏng, không cười**.

### Điều kiện đưa vào sản phẩm — CHỐT TRƯỚC KHI XEM SỐ TRÊN TEST (18/11/2026)
Sản phẩm không vẽ từng nếp nhăn mà hiện MỨC cho từng vùng, nên điều kiện chính là mức theo vùng, không phải F1 điểm ảnh.
1. F1 điểm ảnh trên test (ngưỡng chọn trên val) **>= 0,55** — kiểm tra mô hình học đúng việc (bài báo: 0,59–0,64).
2. Với từng vùng: tương quan hạng Spearman giữa "mật độ nếp nhăn" mô hình đo và mật độ theo mặt nạ vẽ tay **>= 0,70**.
3. Với từng vùng: chia ba mức ít / vừa / nhiều theo hai điểm cắt 33 % và 67 % của mật độ vẽ tay trên train; mô hình **đúng mức
   >= 65 %** và nhầm "ít" <-> "nhiều" **<= 5 %** số ảnh test. (Hệ số quy đổi mật độ mô hình -> mật độ vẽ tay, nếu cần, khớp trên val.)
4. Chạy trong API bằng onnxruntime CPU **<= 1,5 giây** cho một khung hình.
Vùng nào không đạt 2–3 thì KHÔNG hiển thị vùng đó. Không đạt 1 hoặc 4 thì không đưa mô hình vào.

### Huấn luyện (`train_wrinkle.py`, 18–19/11/2026)
U-Net, bộ mã hoá ResNet34 đã học ImageNet (24,4 triệu tham số, ONNX 98 MB). Mỗi vòng: mỗi ảnh train cho một mảnh cắt 640 px
(xoay, co giãn, lật) rồi làm xấu ảnh như ảnh điện thoại (thu nhỏ rồi phóng lại, nén JPEG, lệch sáng / màu). RTX 3050 4 GB,
batch 4, AMP, GPU dùng 2,2 GB, khoảng 3,3 phút / vòng.
- **Lần 1 (lr 5e-4): loss thành NaN ở vòng 7** (tràn số khi tính nửa độ chính xác, làm hỏng luôn thống kê BatchNorm). Bản tốt
  nhất trước đó (vòng 5, val F1 0,606) được giữ lại.
- **Lần 2: chạy tiếp từ bản đó, lr 2e-4, 30 vòng**, thêm cơ chế nạp lại trọng số khi loss không hữu hạn (không lần nào phải
  dùng tới). Tốt nhất ở vòng 26: **val F1 0,649**, JSI 0,481; trên ảnh val bị làm xấu F1 0,647.
```
ml/skin/.venv/Scripts/python.exe ml/skin/train_wrinkle.py --name wrinkle_unet_r34 --epochs 30 --resume <tệp .pt>
uv run python ml/skin/eval_wrinkle.py --name wrinkle_unet_r34 --model ml/skin/runs/wrinkle_unet_r34/weights/best.onnx
uv run python ml/skin/calibrate_wrinkle.py --name wrinkle_unet_r34 --model ml/skin/runs/wrinkle_unet_r34/weights/best.onnx
```

### Kết quả trên 100 ảnh test của tác giả (ngưỡng 0,3 chọn trên val) — qua lớp `WrinkleSegmenter` của API
| Điều kiện ảnh | Precision | Recall | F1 | JSI | F1 cho lệch 3 px | Giây / ảnh (CPU) |
|---|---|---|---|---|---|---|
| Ảnh gốc | 0,663 | 0,646 | **0,655** | **0,487** | 0,843 | 0,64 |
| Thu còn 60 % rồi phóng lại + JPEG 85 (giống ảnh điện thoại) | 0,653 | 0,658 | 0,656 | 0,488 | 0,844 | 0,65 |
| Đi qua hàm căn mặt `align()` của API | 0,664 | 0,645 | 0,655 | 0,487 | 0,843 | 0,72 |

Bài báo gốc trên cùng danh sách test: U-Net tốt nhất F1 0,644 / JSI 0,483 (có thêm bước học trước trên 50.000 mặt nạ yếu);
U-Net ResNet-50 học ImageNet F1 0,630 / JSI 0,466. Cách tính của bài báo có thể khác đôi chút (họ che phần ngoài khuôn mặt) nên
chỉ nên đọc là "cùng mức", không phải "hơn".

### Mức theo vùng (`calibrate_wrinkle.py`)
**Sai lệch so với quy trình đã ghi trước, phải nói rõ:** quy trình ban đầu (điểm cắt = bách phân vị 33 / 67 trên train, hệ số
quy đổi = tỉ số trung vị trên val) bị suy biến ở vùng TRÁN: 51 % khuôn mặt train không có nếp nhăn trán nên bách phân vị 33
bằng 0 và trung vị bằng 0, mọi ảnh ra cùng một mức (con số "đúng 69 %" khi đó vô nghĩa). Đã sửa cho cả ba vùng theo MỘT luật,
chỉ dùng train / val: hệ số quy đổi = tỉ số TỔNG trên val; điểm cắt thứ nhất của trán = bách phân vị 10 của các giá trị dương
("gần như không có nếp nào"). Điểm cắt của quanh mắt và quanh miệng không đổi. Luật được sửa SAU khi đã thấy kết quả suy biến
trên test (nhưng trước khi thấy kết quả theo luật mới).

| Vùng | Điểm cắt mật độ (ít / vừa / nhiều) | Hệ số quy đổi | Spearman | Đúng mức | Nhầm ít <-> nhiều |
|---|---|---|---|---|---|
| Trán | 0,00192 / 0,00868 | 0,969 | 0,93 | **89 %** | 1 % |
| Quanh mắt | 0,01025 / 0,02321 | 0,902 | 0,91 | **77 %** | 0 % |
| Quanh miệng | 0,00532 / 0,00981 | 0,933 | 0,84 | **68 %** | 2 % |

Các số trên đo qua ĐÚNG đường chạy của sản phẩm: điểm neo căn mặt lấy từ MediaPipe (lệch trung vị 9 px so với điểm mốc gốc
của FFHQ), không dùng điểm mốc của bộ dữ liệu. Với điểm mốc gốc: 91 % / 75 % / 68 %.

**Quyết định: đưa cả ba vùng vào sản phẩm** (đạt cả bốn điều kiện). Tệp: `models/skin/wrinkle_luxberry_unet_r34_1024.onnx`,
hằng số trong `src/chatbot/skin/wrinkles.py`. Chỉ nêu "Nếp nhăn" thành vấn đề khi TỪ HAI VÙNG trở lên ở mức "nhiều":
trên test luật này gắn nhãn cho khoảng 30 % khuôn mặt, báo nhầm 4 %, bỏ sót 25 % (luật "một vùng": 60 % khuôn mặt, báo nhầm 17 %).

### Giới hạn đã biết
- Test chỉ có 100 ảnh: mỗi con số "đúng mức" có sai số khoảng ±9 điểm phần trăm; vùng quanh miệng (68 %) nằm sát ngưỡng 65 %.
- "Mức" là so với 800 khuôn mặt FFHQ (ảnh đời thường của người phương Tây là chính, phần lớn đang cười), KHÔNG phải thang lâm
  sàng. Khách chụp mặt thả lỏng sẽ có ít nếp hơn mặt bằng này; khách cười khi quét sẽ bị tính thêm nếp ở đuôi mắt và rãnh mũi má.
- Bộ dữ liệu không có khuôn mặt "không nếp nhăn" được xác nhận; chưa thử trên ảnh selfie của khách thật.
- Nhãn do ba người vẽ, không phải bác sĩ da liễu chấm điểm.
- Giấy phép CC BY-NC-SA 4.0: không dùng thương mại nếu chưa xin phép.
