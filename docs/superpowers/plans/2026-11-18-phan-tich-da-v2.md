# Phân tích da v2: tự huấn luyện mô hình, quét ba góc, lưu vào tài khoản

Ngày: 18/11/2026. Chủ dự án đã chốt các quyết định dưới đây sau khi xem khảo sát (Spotscan, Which?, SkinBench, các bộ dữ liệu công khai).

## 1. Quyết định đã chốt

| Việc | Quyết định |
|---|---|
| Tên tính năng | "Phân tích da" thay cho "Soi da" (dịch vụ đặt lịch tại cửa hàng giữ tên cũ vì dùng máy tại quầy) |
| Điện thoại | quét khuôn mặt như soi gương: nhìn thẳng, quay trái, quay phải; máy tự lấy ba khung hình, khách không bấm chụp |
| Máy tính | tải ảnh lên là chính; mã QR mở màn hình quét trên điện thoại, kết quả hiện trên cả hai máy; bỏ chụp bằng webcam |
| Lưu ảnh | khách đã đăng nhập: ảnh + kết quả LUÔN lưu vào tài khoản, không ô tick, không dòng thông báo; xem / xoá ở Hành trình da |
| Khách vãng lai | vẫn phân tích và nhận routine; đăng nhập thì kết quả được chuyển vào tài khoản |
| Nhìn ảnh | CHỈ mô hình tự huấn luyện + phép đo; KHÔNG gửi ảnh cho Gemini |
| Gemini | chỉ làm việc với con số và chữ: viết lời giải thích kết quả, nhận xét tiến triển giữa các lần, tư vấn trong chat |
| Routine | giữ quy tắc trên đồ thị sản phẩm; thêm tránh thành phần khách đã báo dị ứng |

## 2. Phân công trong một lần phân tích

```
khung hình (3 góc hoặc 1 ảnh tải lên)
  -> kiểm tra chất lượng (sáng, khoảng cách, tư thế)            quy tắc
  -> chia vùng mặt (478 điểm MediaPipe)                         mô hình có sẵn
  -> mụn: số nốt từng vùng + mức độ                             MÔ HÌNH TỰ HUẤN LUYỆN (ACNE04 / Acne04-v2)
  -> nếp nhăn: mức độ trán / đuôi mắt / quanh miệng             MÔ HÌNH TỰ HUẤN LUYỆN (FFHQ-Wrinkle), nếu đo đạt
  -> độ bóng dầu, độ đỏ                                         phép đo màu
  -> câu hỏi: khô căng, dễ kích ứng, ngân sách                  khách trả lời
  -> loại da + vấn đề da                                        quy tắc
  -> routine sáng / tối / tuần                                  quy tắc trên Neo4j
  -> lời giải thích, nhận xét tiến triển                        Gemini (chỉ đọc số liệu)
```

## 3. Huấn luyện (thư mục `ml/skin/`, dữ liệu và kết quả không đưa vào git)

### 3.1 Mụn
- Dữ liệu: ảnh ACNE04 (Wu et al., ICCV 2019, "free for academic usage") + nhãn Acne04-v2 (Gazeau et al., MICCAI 2024):
  1.204 ảnh, 32.443 nốt (tâm + bán kính), mức độ nặng 0–3 trong tên tệp (470 / 579 / 133 / 22).
- Chia: train / val / test = 70 / 15 / 15, phân tầng theo mức độ, hạt giống cố định; test KHÔNG dùng khi chọn mô hình.
- Con số gốc: mô hình đang dùng (`acne_detector.onnx`, YOLOv8s của glowlytics, model card ghi mAP50 0,473) đo trên cùng
  tập test. Lưu ý: không biết mô hình đó đã học ảnh ACNE04 chưa, nếu có thì con số gốc bị đẹp hơn thực tế.
- Mô hình mới: YOLO cỡ nhỏ (ultralytics, AGPL-3.0 như mô hình hiện tại), ảnh vào lớn (nốt mụn rất nhỏ), RTX 3050 4 GB.
- Chỉ số báo cáo: mAP50, precision, recall trên test; sai số đếm nốt mỗi ảnh (MAE); độ khớp mức độ nặng suy từ số nốt.
- Điều kiện thay mô hình: tốt hơn con số gốc trên test VÀ chạy được trong API bằng onnxruntime CPU trong vài giây.

### 3.2 Nếp nhăn
- Dữ liệu: FFHQ-Wrinkle (1.000 ảnh nhãn tay + 50.000 nhãn yếu). Bài toán khoanh vùng; đo IoU / F1 trên phần nhãn tay.
- Chỉ đưa vào sản phẩm nếu kết quả trên tập test đủ tin; nếu không thì báo rõ và không hiển thị chỉ số này.

### 3.3 Lỗ chân lông, đốm nâu
- Chỉ có dữ liệu cộng đồng (Roboflow), chưa rõ giấy phép / chất lượng nhãn. Kiểm tra trước; không đạt thì không làm.

## 4. Sản phẩm

1. Đổi tên trên giao diện, chatbot, tài liệu.
2. API phân tích da nhận cả khách vãng lai (chủ thể `guest:<id>`); kết quả của khách vãng lai giữ tạm, đăng nhập thì chuyển
   vào tài khoản.
3. Luôn lưu ảnh cho khách đã đăng nhập; lần quét ba góc lưu ba khung hình; thư viện ảnh trong Hành trình da.
4. Màn hình quét ba góc (bản mẫu cho chủ dự án duyệt trước khi code); QR mở màn hình này; bỏ webcam.
5. Kết quả hiển thị theo MỨC (nhẹ / vừa / nhiều), không cho điểm số lẻ.
6. Gemini viết lời giải thích từ số liệu (fail-open: lỗi thì dùng câu mẫu), nhận xét tiến triển ở Hành trình da.

## 5. Thứ tự

1. Tải ACNE04, dựng tập train / val / test, đo con số gốc.            <- đang làm
2. Huấn luyện mô hình mụn, đo, so sánh, quyết định thay hay không.
3. Song song: mục 4.1–4.3 (đổi tên, khách vãng lai, lưu ảnh, thư viện).
4. Bản mẫu màn hình quét -> duyệt -> code (4.4, 4.5).
5. Nếp nhăn (3.2), kiểm tra dữ liệu lỗ chân lông / đốm nâu (3.3).
6. Gemini giải thích (4.6). Cập nhật tài liệu, test, build.

## 6. Giới hạn đã biết

- Dữ liệu huấn luyện là ảnh lâm sàng của người Trung Quốc (ACNE04) và ảnh FFHQ; ảnh selfie của khách Việt sẽ cho kết quả thấp
  hơn con số đo trên test. Không có tập kiểm tra là khách thật.
- Phần quét bằng camera không tự kiểm được trong phiên làm việc (không có camera); cần chủ dự án thử trên điện thoại.
- Ảnh khuôn mặt luôn lưu, không hỏi: quyết định của chủ dự án.
