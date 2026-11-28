# Làm lại giao diện trò chuyện: thẻ sản phẩm có ảnh + luồng công cụ có hiệu ứng

Ngày: 12/11/2026. Phạm vi: trang `/chat` (frontend) và một sự kiện mới của luồng chat (backend). Không đổi các trang khác.

## 1. Vấn đề hiện tại (đo trên bản đang chạy)

| # | Vấn đề | Bằng chứng |
|---|---|---|
| 1 | Câu trả lời gợi ý sản phẩm chỉ có chữ, không có ảnh, không bấm được | ảnh chụp lượt "Gợi ý serum cho tôi" |
| 2 | Luồng công cụ chỉ là hàng chip nhỏ dưới bong bóng; chi tiết nằm ở cột phải chiếm 1/4 màn hình | `activity-line.tsx`, `turn-inspector.tsx` |
| 3 | Bố cục không theo khung chatbot quen thuộc: cột chat kéo hết bề ngang, ô nhập dính đáy như thanh công cụ | `chat-console.tsx` |
| 4 | Trong lúc chờ chỉ có "Đang xử lý…" — khách không biết trợ lý đang làm gì | `WorkingBubble` |
| 5 | Chờ 29–51 giây vì Evaluator (Gemini 3.1 flash-lite) quá tải và tự thử lại 2 lần | log `evaluator lỗi (ServerError)`; đã sửa: `max_retries=0` |

## 2. Thiết kế

Chủ thể: trợ lý tư vấn mỹ phẩm của một cửa hàng; người dùng là khách mua hàng (và giảng viên / người chấm xem demo).
Việc chính của trang: hỏi một câu -> thấy trợ lý đang tra gì -> nhận câu trả lời kèm **sản phẩm nhìn thấy được**.

Giữ nguyên nhận diện đang dùng ở các trang khác (không đổi font, không đổi màu chủ đạo):

- Màu: nền `#fff8fa`, chữ `#2b2126`, hồng nhấn `#d6336c`, hồng nhạt `#fdeef3`, viền `#f0e6ea`, trắng `#ffffff` cho thẻ.
- Chữ: Playfair Display (tiêu đề), Be Vietnam Pro (nội dung). Cột đọc tối đa ~46rem (≈ 70 ký tự).

Bố cục (khung chatbot chuẩn: cột giữa, ô nhập nổi, chi tiết kỹ thuật thu gọn):

```
┌───────────────────────────── header (giữ nguyên) ─────────────────────────────┐
│                 ┌──────── cột chat, max-w 46rem, căn giữa ────────┐  [Chi tiết │
│                 │                       ( tin nhắn của khách )   │   lượt ▸]  │
│                 │ ✿ Trợ lý                                        │  ngăn kéo  │
│                 │ │ ● Xem gợi ý riêng cho bạn · Serum      1,3s   │  bên phải  │
│                 │ │ ● Lọc sản phẩm · Serum                 0,1s   │  (đóng mặc │
│                 │ └ ◌ Đang soạn câu trả lời…                      │   định)    │
│                 │ Câu trả lời (chữ thường, không bong bóng)       │            │
│                 │ ┌────┐ ┌────┐ ┌────┐  ‹ ›   kệ sản phẩm có ảnh  │            │
│                 │ │ảnh │ │ảnh │ │ảnh │                             │            │
│                 │ └────┘ └────┘ └────┘                             │            │
│                 │ ╭─────────── ô nhập nổi, bo tròn ───────────╮    │            │
│                 ╰─╰──────────────────────────────────── gửi ─╯────╯            │
└────────────────────────────────────────────────────────────────────────────────┘
```

Nguyên tắc:

1. **Một điểm nhấn duy nhất: dòng thời gian công cụ.** Mỗi bước hiện ra khi nó bắt đầu (vòng quay), chuyển sang dấu tích + thời gian
   khi xong; nhãn viết bằng lời của khách và lấy từ tham số thật ("Lọc sản phẩm · Kem chống nắng · chống nước"). Khi có câu trả lời,
   dòng thời gian tự gập thành một dòng "Đã tra 3 bước · 2,9 giây", bấm để mở lại. Mọi thứ khác đứng yên.
2. **Sản phẩm là thẻ, không phải chữ.** Ảnh thật, giá, giá gốc gạch + % giảm, đánh giá, lượt bán, trạng thái còn / hết. Sản phẩm có
   nhiều phân loại: chọn phân loại -> ảnh và giá đổi theo (dùng ảnh riêng từng biến thể đã crawl). Hai hành động: "Xem tại cửa hàng"
   (mở tab mới) và "Hỏi thêm" (gửi câu hỏi về sản phẩm đó).
3. **Chuyển động chỉ để báo cái gì vừa đổi**: bước công cụ, kệ sản phẩm hiện lần đầu, ngăn kéo mở. Tôn trọng `prefers-reduced-motion`.
4. Chi tiết kỹ thuật (token, chi phí, run_id) vẫn còn nguyên nhưng nằm trong ngăn kéo "Chi tiết lượt", đóng mặc định.

## 3. Thư viện (thêm 3, đều là thư viện chuẩn của hệ shadcn / React)

| Thư viện | Dùng cho | Vì sao |
|---|---|---|
| `motion` (`motion/react`, tên mới của Framer Motion) | hiệu ứng bước công cụ, gập / mở, ngăn kéo, thẻ hiện lần đầu | `AnimatePresence` + `layout` làm được gập mở mượt mà CSS thuần khó làm |
| `embla-carousel-react` | kệ sản phẩm vuốt ngang + nút ‹ › | nền của shadcn Carousel; nhẹ, hỗ trợ kéo chạm |
| `use-stick-to-bottom` | cuộn theo câu trả lời đang chạy + nút "xuống cuối" | thư viện cuộn của Vercel AI Elements; xử lý đúng khi khách tự cuộn lên |

Không dùng trọn bộ Vercel AI Elements: bộ đó sinh mã cho shadcn nền Radix + AI SDK, còn dự án dùng shadcn nền Base UI và luồng SSE riêng.
Context7 chưa đăng nhập được trong phiên này -> tra tài liệu ở trang chính thức của từng thư viện trước khi viết mã.

## 4. Backend: sự kiện `products`

- `chatbot/catalog/cards.py` — `mentioned_products(tool_messages, answer)` lấy tên sản phẩm các tool đã trả về trong lượt (khoá
  `product` / `reference_product` trong JSON) và CHỈ giữ tên có xuất hiện trong câu trả lời, theo thứ tự xuất hiện, tối đa 8.
  `product_cards(graph, pool, names)` ghép: Neo4j (mã, thương hiệu, giá, giá gốc, đánh giá, lượt bán, còn hàng) + PostgreSQL qua pool
  `booking_rw` của API (ảnh, link, biến thể kèm ảnh riêng — quyền đã cấp ở migration 0005 / 0006).
- `ChatService` nhận thêm `cards` (hàm, tuỳ chọn). Cuối lượt, nếu có thẻ: phát `products` {items: [...]} NGAY TRƯỚC `final`.
  Lỗi khi lấy thẻ -> ghi log, bỏ qua (không bao giờ làm hỏng câu trả lời).
- `thread_view` trả thêm `products` cho từng tin nhắn của trợ lý -> tải lại trang vẫn còn thẻ.
- Không sửa prompt, không sửa tool, không đổi sự kiện cũ -> bộ 200 câu không bị ảnh hưởng.

Thẻ: `{product_id, name, brand, price, original_price, rating, sold_count, in_stock, image_url, product_url,
variants: [{title, price, original_price, available, image_url}]}` (variants chỉ có khi > 1 biến thể).

## 5. Frontend: các file

| File | Việc |
|---|---|
| `lib/sse.ts` | thêm kiểu `ProductCard` và sự kiện `products` |
| `hooks/use-chat-stream.ts` | lưu `steps` (công cụ + thời gian) và `products` vào TỪNG tin nhắn của trợ lý |
| `lib/labels.ts` | nhãn còn thiếu (`resolve_product_entities`, `get_my_skin_profile`), `describeTool(name, args)` |
| `components/chat/tool-timeline.tsx` (mới) | dòng thời gian công cụ, gập / mở |
| `components/chat/product-shelf.tsx` (mới) | kệ thẻ sản phẩm, chọn phân loại |
| `components/chat/message.tsx` (mới) | tin nhắn khách / trợ lý, con trỏ nhấp nháy khi đang chạy, nút sao chép |
| `components/chat/composer.tsx` | ô nhập nổi, tự giãn (không làm nút dừng: huỷ ở trình duyệt không nhả khoá hội thoại phía server) |
| `components/chat/chat-console.tsx` | bố cục mới, màn hình chào có tên khách, ngăn kéo chi tiết |
| `components/chat/turn-inspector.tsx` | giữ nội dung, bỏ khung cột cố định |
| xoá `activity-line.tsx` | đã thay bằng dòng thời gian |

## 6. Kiểm thử

1. Backend: test đơn vị cho `mentioned_products` (lọc theo câu trả lời, thứ tự, giới hạn) và `product_cards` (ghép, biến thể, thiếu ảnh);
   test API: lượt có tool trả sản phẩm -> có `products` trước `final`; `thread_view` có `products`. Toàn bộ suite + ruff.
2. Frontend: `npm run lint`, `npm run build`.
3. Trình duyệt (KH0007 và khách vãng lai): gợi ý sản phẩm có ảnh; đổi phân loại đổi ảnh + giá; dòng thời gian chạy rồi gập; tải lại trang
   còn thẻ; thẻ xác nhận đặt lịch vẫn hoạt động; màn hình 390px; không lỗi console.
4. KHÔNG chạy lại bộ 200 câu: bộ đó dựng agent trực tiếp, không đi qua `ChatService`, nên không kiểm được thay đổi này.

## 7. Kết quả (12/11/2026)

Đã làm xong các mục 4–5. Thêm ngoài kế hoạch: cầu dao cho Evaluator và xếp sau model Advisor vừa quá tải (mục 5.8 tài liệu 3),
viết gọn câu chữ trang chủ / soi da. Đã kiểm trên trình duyệt: thẻ có ảnh, đổi phân loại đổi ảnh + giá, dòng thời gian chạy rồi gập,
tải lại còn thẻ, thẻ xác nhận (nhánh từ chối), màn hình 390px, mã QR soi da qua link công khai. Chưa kiểm: nhánh đồng ý đặt lịch,
giao diện khách vãng lai. Ảnh chụp trong tài liệu 2 vẫn là bản cũ.

## 8. Vòng 2 (13/11/2026): làm lại theo tham khảo thật

Bản vòng 1 bị chủ dự án đánh giá là xấu và chưa có tham khảo. Vòng 2 làm theo thứ tự: khảo sát -> bản mẫu -> chọn -> code.

- **Khảo sát** (đo trực tiếp trên trình duyệt, không đăng nhập): ChatGPT, Gemini, Perplexity, Duck.ai, Mistral, Qwen, KAYAK AI, Shop;
  thẻ sản phẩm của Hasaki, Lâm Thảo, Guardian, Watsons, Thế Giới Skinfood, Cocoon, Tiki. Không xem được: Copilot, Claude, DeepSeek,
  Grok, Meta AI (chặn / bắt đăng nhập); không thấy chatbot tư vấn nào của Việt Nam chạy được khi chưa đăng nhập.
- **Quy tắc rút ra**: nền gần trắng + một màu nhấn; thanh bên 260–288px cùng tông nền; cột 720–768px; màn hình chào có câu chào
  28–32px nét thường và ô nhập ngay bên dưới; ô nhập bo 24–28px, viền mảnh + bóng nhẹ; trợ lý không bong bóng, không ảnh đại diện,
  chữ 16/26; khách có bong bóng nhạt bên phải; trạng thái là một dòng chữ xám lấp lánh; thẻ sản phẩm: ảnh vuông, thương hiệu, tên 2
  dòng, giá đậm màu nhấn + giá gốc gạch, nhãn −%, điểm sao + "Đã bán".
- **Bản mẫu**: `docs/superpowers/mockups/` (A Tinh gọn, B Hồng phấn, C Mận chín). Chủ dự án chọn **A** và "ưu tiên ảnh sạch".
- **Thêm trong vòng này**: thanh bên + lịch sử hội thoại, tab "Luồng xử lý", mục "Ghi nhớ của bạn", nút thêm vào lịch theo thiết bị.
- **Chưa làm**: ảnh chụp trong tài liệu 2 vẫn là giao diện cũ; khoảng 26% sản phẩm chỉ có ảnh chính có khung khuyến mãi.
