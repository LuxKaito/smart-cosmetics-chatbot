# Kế hoạch: Phân tích da v3 — ảnh rõ hơn, kết quả trung thực hơn, phân tích ngay trong chat

Ngày 19/11/2026. Yêu cầu của chủ dự án (nguyên ý):
1. Khung chat nhận ảnh và phân tích da: gửi 1 ảnh vẫn phân tích (kèm chú thích), đủ 3 ảnh thẳng / trái / phải thì tốt hơn.
   Trong chat, AI nhận xét dựa trên dữ liệu trước đó rồi hỏi "có muốn xây dựng routine không", khách bấm Có / Không.
2. Trang Phân tích da: bỏ mã QR; dùng camera của chính máy, giao diện TỰ CHỤP ảnh rõ nét (không quay video).
   Xong thì trả kết quả, hỏi có muốn xây routine không, bấm nút là xong.
3. Trang kết quả: bố cục chữ + ảnh đẹp, hợp lý; phông Google.
4. Sửa Phân tích da sao cho hợp lý nhất: lần quét 15:16 của chủ dự án không thấy mụn / vết đỏ / vết thâm.

## Chẩn đoán (đã kiểm tra trên ảnh quét thật của chủ dự án, chỉ xem trong thư mục tạm, không đưa vào repo)

- Ảnh lưu 900 x 1600 = khung hình video bị thu nhỏ còn cạnh dài 1600 (`capture.ts` MAX_SIDE); khuôn mặt rộng ~390 px,
  iPhone làm mịn khi quay video. Trên vùng má hầu như không còn đốm nào khác màu da xung quanh (đã chạy bộ dò đốm thử).
- Đo độ nhạy của mô hình mụn khi ảnh ít chi tiết (`ml/skin/acne_resolution.py`, 120 ảnh test ACNE04, ngưỡng 0,15):

  | Bán kính nốt trong ảnh | Làm mịn (Gauss) | Tỉ lệ nốt bắt được |
  |---|---|---|
  | 8,6 px (gốc) | không | 61 % |
  | 4,3 px | không | 63 % |
  | 3,0 px | không | 61 % |
  | 2,2 px | không | 54 % |
  | 1,1 px | không | 31 % |
  | 4,3 px | 0,8 px | 54 % |
  | 4,3 px | 1,5 px | 35 % |
  | 3,0 px | 1,5 px | 21 % |

  => Kích thước một mình không phải lỗi chính (ảnh khách: nốt ~4 px). Thủ phạm là ẢNH BỊ LÀM MỊN (giảm nhiễu khi quay
  video + thu nhỏ). Chỉ số độ nét của API (phương sai Laplace trên mặt chuẩn hoá 512 px) đo được điều này: ảnh mặt FFHQ
  trung vị 95, 10 % thấp nhất < 50; lần quét của chủ dự án 47 (bỏ sót), của khách KH0164 65.
- Hệ thống báo "1 nốt / mức ít" như thể đã thấy rõ, trong khi thực ra ẢNH KHÔNG ĐỦ CHI TIẾT -> sai lệch nghiêm trọng nhất.
- Độ đỏ đo đỏ lan cả vùng, không đếm vết đỏ nhỏ; vết thâm chưa có phép đo.

## Quyết định

| # | Quyết định | Vì sao |
|---|---|---|
| D1 | Không quay video. Giữ màn hình quét tự chụp (thẳng / trái / phải), xin luồng camera độ phân giải cao nhất máy cho (lý tưởng 3840x2160) và KHÔNG thu nhỏ khung chụp xuống 1600 (giữ tới 3000 px cạnh dài) | chi tiết da là thứ quyết định mô hình mụn thấy được gì |
| D2 | Bước nhìn thẳng yêu cầu mặt lớn hơn: bề rộng mặt >= 55 % cạnh ngắn khung hình ("đưa máy lại gần"); nhắc bỏ kính ngay trên màn hình quét | tăng số điểm ảnh trên mặt mà không cần bước soi cận riêng |
| D3 | Máy chủ chấm độ chi tiết của ảnh thẳng bằng chỉ số độ nét sẵn có: >= 60 "đủ", 25–60 "ít chi tiết". Ít chi tiết: vẫn đếm nhưng KHÔNG nói "không thấy mụn" như thật — ghi "ảnh ít chi tiết, có thể bỏ sót nốt nhỏ" + cách chụp lại (lại gần, đủ sáng, bỏ kính); lời giải thích nói đúng điều này | trung thực; ngưỡng theo FFHQ (khoảng 15 % ảnh thật thấp nhất) |
| D4 | Bỏ mã QR khỏi giao diện (trang chọn cách làm, thành phần QR, trang /skin/capture/[token]); máy tính dùng webcam như điện thoại, vẫn giữ "Tải ảnh lên" | yêu cầu 2; máy không có camera vẫn dùng được |
| D5 | Routine chỉ dựng khi khách bấm: `POST /skin/analyses/{id}/routine {max_price}`; trả lời ba câu hỏi không dựng routine nữa | yêu cầu 1, 2; một hàm dựng routine cho cả trang và chat |
| D6 | Chat: ảnh đi qua ĐÚNG pipeline của Phân tích da (`POST /skin/analyses`); Gemini KHÔNG nhìn ảnh (quyết định 18/11). Thẻ trong chat: nhận diện góc từng ảnh, ba câu hỏi dạng nút, tóm tắt kết quả, rồi gửi lượt chat để AI nhận xét qua tool `get_my_skin_profile` (đã có xu hướng các lần trước); AI kết thúc bằng câu hỏi routine; thẻ hiện nút Có / Không. Có -> gọi D5 rồi để AI trình bày routine (thẻ sản phẩm tự hiện như hiện nay) | một nguồn số liệu; không thêm tool (vẫn 19 tool) |
| D7 | Khách vãng lai trong chat: vẫn phân tích, thẻ hiện kết quả + link báo cáo; AI chỉ nhận xét được khi đăng nhập (tool hiện tại) — thẻ ghi rõ | không lộ dữ liệu, không đổi mô hình bảo mật |
| D8 | Trang kết quả làm lại: khối tóm tắt (ảnh + bản đồ vùng, loại da, ngày, nguồn ảnh: 1 ảnh / 3 góc, độ tin cậy) -> hàng ô chỉ số (Mụn, Độ đỏ, Nếp nhăn, Dầu) có nhãn "đo từ ảnh" / "từ câu trả lời" -> lời giải thích -> nút xây routine (chọn ngân sách) -> ảnh các góc -> so với lần trước -> giới hạn (thu gọn). Phông: Be Vietnam Pro (Google, thiết kế cho tiếng Việt) cho toàn bộ chữ và số; Playfair Display (Google) chỉ cho tiêu đề lớn như phần còn lại của trang | yêu cầu 3 |
| D9 | Vết thâm đỏ / thâm đen: CHƯA làm trong đợt này. Lý do: không có dữ liệu nhãn để đo độ đúng; trên ảnh khung hình hiện tại không thấy đốm nào. Làm lại sau khi có ảnh chi tiết (D1–D2) từ khách thật để hiệu chỉnh | không đưa ra con số không kiểm chứng được |

## Ngưỡng độ chi tiết (D3)

Độ nét >= 60: đủ chi tiết. 25 (ngưỡng từ chối sẵn có) – 60: ít chi tiết. Căn cứ: bảng ở mục Chẩn đoán + phân bố độ nét
FFHQ (p10 50, p50 95). Ngưỡng này sẽ được xem lại khi có ảnh khách thật chụp bằng luồng camera mới.

## Việc cần làm

Backend
1. `skin/classify.py`: `finalize` nhận chất lượng ảnh + số góc; kết quả có `capture` = {views, detail, sharpness} và
   ghi chú khi ít chi tiết; lời giải thích (Gemini + bản mẫu) nói đúng điều này.
2. (gộp vào 1)
3. `skin/store.py` + route: trả lời câu hỏi không dựng routine; route mới dựng routine (đồng bộ đồ thị cho khách đăng nhập);
   `claim` chỉ dựng lại routine nếu đã có.
4. Test: chi tiết thấp, routine theo yêu cầu, quyền sở hữu khi dựng routine.

Frontend
5. `face-scan.tsx` + `capture.ts`: luồng camera độ phân giải cao, giữ khung chụp tới 3000 px, yêu cầu mặt lớn ở bước thẳng,
   nhắc bỏ kính.
6. `skin-studio.tsx`: chỉ còn "Quét khuôn mặt" (nên dùng) và "Tải ảnh lên"; xoá QR (phone-handoff, phone-capture,
   phone-result, app/skin/capture).
7. Trang kết quả mới (`report-view.tsx` + các ô chỉ số + khối routine theo yêu cầu).
8. Chat: nút đính kèm ảnh (tối đa 3), nhận diện góc từng ảnh trong trình duyệt, thẻ Phân tích da trong chat (câu hỏi, kết
   quả, Có / Không routine), lượt chat tự động sau khi có kết quả.
9. Prompt: quy tắc cho AI khi vừa có kết quả phân tích trong chat (nhận xét so với lần trước, rồi hỏi routine; không tự dựng).

Kiểm thử
10. Backend: pytest đầy đủ; frontend: tsc, eslint, node --test.
11. Trình duyệt (camera giả, khách thử KH0007): trang Phân tích da quét 3 góc -> câu hỏi -> kết quả -> xây routine;
    chat gửi 1 ảnh và 3 ảnh -> thẻ -> AI nhận xét -> Có / Không. Dọn dữ liệu thử sau khi chạy.
12. Chạy lại pipeline mới trên 3 lần quét đã lưu của chủ dự án (chỉ trong thư mục tạm) để xem kết quả trung thực hơn.

## Rủi ro

- Safari iOS có thể không cho luồng 4K: vẫn lấy độ phân giải tối đa máy cho; ngưỡng D3 sẽ nói thật nếu chưa đủ.
- Ảnh lớn hơn -> request lớn hơn (3 ảnh x ~1,5 MB base64): trong giới hạn 8 MB / ảnh hiện có.
- Chat: nếu AI không hỏi routine đúng lúc, thẻ vẫn luôn hiện nút Có / Không sau khi có kết quả (không phụ thuộc AI).
