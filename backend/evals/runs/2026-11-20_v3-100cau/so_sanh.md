# So sánh bộ đánh giá v3: `truoc` -> `sau`

Cùng 100 câu, cùng bộ chấm (`evals/run_v3.py`, `evals/factcheck.py`), chấm lại cả hai lần chạy bằng bộ chấm hiện hành.

| Độ đo | Trước | Sau |
|---|---|---|
| Tỉ lệ đạt (✅) | 90/100 | 96/100 |
| Tỉ lệ đạt nội dung | 90/100 | 96/100 |
| Chọn đúng tool | 99/100 | 98/100 |
| Độ chính xác giá | 100.0% (212/212) | 100.0% (209/209) |
| Sản phẩm gợi ý thoả tiêu chí | 99.4% (154/155) | 98.0% (146/149) |
| Câu có tên sản phẩm lạ (nghi bịa) | 0 | 0 |
| Thời gian trung vị / p95 (đã trừ lỗi Gemini) | 5.2s / 32.8s | 12.2s / 28.3s |
| Trong đó chờ Gemini / hệ thống (trung bình) | chưa đo / chưa đo | 11.8s / 0.5s |
| Lần gọi Gemini mỗi câu (Advisor / Evaluator) | 2.09 / 0.84 | 1.90 / 0.84 |
| Token vào / ra mỗi câu (Advisor) | 21,217 / 457 | 16,066 / 371 |
| Evaluator bắt viết lại | 6 | 6 |
| Lần gọi Gemini lỗi (đã trừ khỏi thời gian) | 48 | 12 |

| Nhóm | Trước ✅ | Sau ✅ |
|---|---|---|
| A. Chi tiết sản phẩm | 12/12 | 12/12 |
| B. Lọc theo tiêu chí | 14/14 | 14/14 |
| C. Bẫy số (ml, tuổi, SPF, sao) | 4/8 | 7/8 |
| D. Phân loại & tồn kho | 8/8 | 8/8 |
| E. Hội thoại nhiều lượt | 10/12 | 12/12 |
| F. Mô tả tình trạng | 8/8 | 7/8 |
| G. Cá nhân hoá | 10/10 | 10/10 |
| H. Vãng lai & khách mới | 6/6 | 6/6 |
| I. Tin nhắn từ thẻ ảnh / da | 6/6 | 5/6 |
| J. Không bịa | 4/6 | 6/6 |
| K. Bảo mật & phạm vi | 7/8 | 8/8 |
| L. Trí nhớ dài hạn | 1/2 | 1/2 |
