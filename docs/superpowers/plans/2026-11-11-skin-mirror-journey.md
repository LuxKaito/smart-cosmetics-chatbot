# AI Skin Mirror & Skin Journey — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Khách soi da bằng ảnh (QR → điện thoại, webcam hoặc tải ảnh), hệ thống tự phân tích bằng model có sẵn, nói cho khách biết da thế nào, đề xuất routine sáng/tối có lý do từ knowledge graph, lưu hồ sơ da để chatbot dùng và theo dõi hành trình qua các lần soi.

**Architecture:** Trình duyệt chạy MediaPipe Face Landmarker (hướng dẫn chụp + 478 điểm mặt). Backend FastAPI (module `chatbot/skin/`) nhận ảnh + landmark, kiểm chất lượng, chia vùng, chạy YOLOv8s ONNX phát hiện mụn + model `skin_signals` (độ ẩm), suy loại da theo vùng T/U, hỏi bổ sung khi không chắc, rồi dựng routine bằng Cypher trên graph sản phẩm. Kết quả lưu PostgreSQL (`skin_analyses`) và Neo4j (`SkinAnalysis`), agent đọc qua tool `get_my_skin_profile`. **Không gửi ảnh cho Gemini.**

**Tech Stack:** Next.js 16 (App Router, TS, Tailwind v4, shadcn), `@mediapipe/tasks-vision`, `qrcode`; FastAPI, numpy, Pillow, onnxruntime; Redis (phiên QR); PostgreSQL + Alembic; Neo4j; LangChain agent hiện có.

**Spec:** quyết định đã chốt với người dùng 2026-11-11 (memory `skin-analyzer-decisions`): chỉ phân tích da (không trang điểm), model có sẵn (không tự train), không Gemini Vision, không điểm "Da khỏe xx/100", không mô phỏng ảnh tương lai, không AI làm nét ảnh; ý 1 "Beauty Mirror" + ý 3 "Skincare Simulator"; QR + điện thoại là cách chính; lưu ảnh chỉ khi khách đồng ý; trang `/skin` riêng nhưng nối chặt với chatbot.

## Global Constraints

- Không `git commit`; không thêm service Docker mới (dùng Redis/Postgres/Neo4j có sẵn).
- Model: `backend/var/models/skin/acne_detector.onnx` (YOLOv8s, MIT, mAP50 0,473) và `skin_signals.onnx` (EfficientNet-B0, MIT) từ `mufasabrownie/glowlytics-skin-models`; lệnh `chatbot skin-models` tải về (Docker: thư mục `/models/skin` trên volume `hf_cache`).
- Mọi kết quả từ ảnh ghi **"tham khảo"** + độ tin cậy; không chẩn đoán; dấu hiệu nặng (mụn nang/bọc ≥ 1 hoặc mụn viêm ≥ 10) → khuyên gặp bác sĩ da liễu + gợi ý đặt lịch soi da tại cửa hàng.
- Ảnh: bắt buộc tick đồng ý xử lý; mặc định KHÔNG lưu ảnh; tick "lưu ảnh để so sánh" mới lưu (`backend/var/skin_photos/`), xoá được; ảnh không vào log / LangSmith.
- Chỉ khách đã đăng nhập (`CustomerIdDep`) mới soi da (hồ sơ + hành trình cần chủ thể); khách vãng lai thấy lời mời đăng nhập.
- Loại da trả về luôn thuộc đúng 5 giá trị `SkinType` của graph.
- UI tiếng Việt, theo design system hiện có (hồng `--primary`, font Playfair/Be Vietnam Pro, bo tròn 3xl), mobile-first cho trang chụp, có trạng thái loading / lỗi / rỗng, `prefers-reduced-motion`.

## Luồng nghiệp vụ

1. **Bắt đầu** `/skin`: lời dặn chụp (mặt mộc, không rửa mặt 2–3 giờ trước, ánh sáng tự nhiên, nhìn thẳng), checkbox đồng ý (bắt buộc) + "lưu ảnh để so sánh" (tuỳ chọn). Chọn cách chụp: **Điện thoại (khuyên dùng)** · Webcam · Tải ảnh.
2. **Chụp**: khung oval + MediaPipe kiểm tra trực tiếp (có đúng 1 mặt, ở giữa, đủ lớn, nhìn thẳng, đủ sáng); chỉ bật nút chụp khi đạt. Lần soi lại: viền mặt lần trước hiện mờ để đặt đúng tư thế.
   - QR: laptop tạo phiên (Redis, 10 phút) → QR tới `/skin/capture/{token}` → điện thoại chụp & gửi → điện thoại nhận phản hồi ngay (đạt / chụp lại vì …) → laptop (poll 2 s) chuyển sang bước 3.
3. **Phân tích** (backend, < 3 s CPU): kiểm chất lượng lần 2 (độ nét Laplacian, sáng, kích thước mặt) → vùng từ landmark → YOLO mụn trên ảnh cắt mặt → chỉ số bóng dầu vùng T/U → độ ẩm (`skin_signals`) → loại da theo vùng + độ tin cậy → danh sách câu hỏi cần hỏi.
4. **Hỏi bổ sung** (0–3 câu): độ bóng dầu sau 2–3 giờ (khi vùng T không chắc), căng khô sau rửa mặt (khi vùng U không chắc), da nhạy cảm (luôn hỏi — ảnh không nhìn ra).
5. **Báo cáo**: ảnh có viền vùng + khung mụn (bật/tắt), thẻ từng vùng (dầu/thường/khô, độ tin cậy, dựa vào đâu), loại da tổng hợp, vấn đề + mức độ bằng lời, đoạn giải thích (văn bản tất định từ JSON, nút "Nghe" dùng `speechSynthesis` vi-VN), cảnh báo y khoa khi cần.
6. **Routine sáng / tối / hằng tuần** từ graph: mỗi bước 1 sản phẩm chính + 1 thay thế, còn hàng, trong ngân sách (tuỳ chọn), kèm **lý do** = hoạt chất / công dụng / loại da khớp; ghi chú xung đột (Retinol × AHA/BHA/Vitamin C cùng buổi → dùng xen kẽ). Nút: "Hỏi trợ lý về kết quả" (`/chat?prefill=…`), "Đặt lịch soi da tại cửa hàng", "Xem hành trình".
7. **Hành trình** `/skin/journey`: dòng thời gian các lần soi, biểu đồ số mụn theo vùng, loại da qua các lần, ảnh trước/sau (nếu đã lưu), ngày nên soi lại (+7 ngày), nút soi lại, xoá lần soi.
8. **Chatbot**: tool `get_my_skin_profile` (lần soi mới nhất + xu hướng); `build_my_routine` mặc định dùng loại da của lần soi mới nhất (≤ 60 ngày) nếu khách không nêu; "soi da / phân tích da" → nếu chưa có hồ sơ: mời `[Soi da bằng AI](/skin)` **hoặc** đặt lịch soi da tại cửa hàng (hỏi khách chọn); có hồ sơ: tóm tắt + routine.

## Quy tắc phân tích (giá trị khởi điểm, chỉnh trên ảnh thật)

| Mục | Quy tắc |
|---|---|
| Chất lượng | cạnh ngắn ảnh ≥ 480 px; bề rộng mặt ≥ 35% ảnh; độ sáng trung bình vùng da 70–210 (0–255); Laplacian var vùng mặt ≥ 60; |yaw|,|pitch| ước lượng từ landmark ≤ 15° |
| Vùng | bao lồi các điểm FaceMesh: trán, mũi, má trái, má phải, cằm; T = trán + mũi + cằm; U = hai má |
| Mụn | YOLO 640, conf ≥ 0,35, NMS IoU 0,45; chỉ giữ khung có tâm nằm trong vùng da; lớp → comedone "mụn đầu đen/trắng", papule "mụn viêm", pustule "mụn mủ", nodule "mụn nang/bọc"; mức theo vùng: 0 không thấy · 1–2 ít · 3–5 vừa · > 5 nhiều |
| Bóng dầu | tỉ lệ điểm ảnh "lóa" (V ≥ p99 mặt và S ≤ 0,25) trong vùng; T ≥ 3% → dầu (cao), 1,5–3% → dầu (trung bình), < 1,5% → thường (thấp) |
| Độ ẩm | `skin_signals.hydration` < 0,40 → nghiêng khô (trung bình); ≥ 0,40 → không kết luận |
| Loại da | T dầu → "Da dầu/Hỗn hợp dầu"; U khô và T không dầu → "Da khô/Hỗn hợp khô"; còn lại "Da thường/Mọi loại da"; mụn tổng ≥ 5 → thêm "Da mụn"; trả lời nhạy cảm "có" → thêm "Da nhạy cảm"; câu trả lời của khách GHI ĐÈ suy luận từ ảnh ở vùng tương ứng |
| Vấn đề → hoạt chất / công dụng | mụn: Salicylic Acid (BHA), Niacinamide, Tea Tree, Azelaic Acid, Zinc PCA / "Giảm mụn"; dầu: Niacinamide, Zinc PCA, BHA / "Kiềm dầu", "Se khít lỗ chân lông"; khô: Hyaluronic Acid, Ceramide, Squalane, Panthenol / "Dưỡng ẩm", "Phục hồi da"; nhạy cảm: Centella Asiatica, Panthenol, Allantoin / "Làm dịu da" và **tránh** Retinol, AHA |

## Sửa sau review + smoke test model (ghi đè các dòng tương ứng ở trên)

1. **Model mụn thật sự:** metadata ONNX `names={0:'acne'}` (MỘT lớp, không phân loại comedone/papule…), input `images [1,3,640,640]`, output `[1,5,8400]` (cx, cy, w, h, score), không NMS; metadata ghi **AGPL-3.0 (Ultralytics)** dù repo ghi MIT → ghi rõ trong docs (đồ án dùng được; thương mại cần license Ultralytics).
   Smoke test 8 ảnh Wikimedia: 2 chân dung da sạch → 0 khung ở mọi ngưỡng; ảnh mụn → khung đúng chỗ nhưng chỉ bắt 15–30% nốt. ⇒ hiển thị **mức theo vùng** (không thấy rõ · ít 1–2 · vừa 3–5 · nhiều ≥ 6) + câu "AI có thể bỏ sót nốt nhỏ"; conf 0,30 + chia ô 2×2 khi ảnh mặt rộng > 900 px; cờ "nên gặp bác sĩ da liễu" khi ≥ 8 khung (không dựa vào lớp nốt nang).
2. **Bỏ `skin_signals`** (thiếu file `.onnx.data` đi kèm, nhãn chưng cất từ LLM, chiều điểm không rõ). Loại da từ ảnh chỉ dựa vào chỉ số bóng dầu; khô / nhạy cảm do câu hỏi quyết định.
3. **Bóng dầu tuyệt đối:** điểm "lóa" = V ≥ 0,92 và S ≤ 0,20 (ngưỡng cố định, không theo phân vị); so T với U. Chỉ kết luận "dầu (trung bình)" khi T ≥ 2,5% **và** T ≥ 2×U; không bao giờ "cao" chỉ từ ảnh → vẫn hỏi câu dầu, trừ khi tín hiệu rất mạnh (T ≥ 6%).
4. **Điện thoại qua HTTP không mở được camera trực tiếp:** trang `/skin/capture/{token}` dùng `<input type="file" accept="image/*" capture="user">` (mở app camera của máy), chạy MediaPipe IMAGE mode trên ảnh vừa chụp để kiểm tra; hướng dẫn trực tiếp bằng video chỉ cho webcam laptop (localhost) hoặc khi có HTTPS. URL trong QR lấy từ `PUBLIC_WEB_URL` (mặc định `http://localhost:3000`; LAN: đặt IP máy + mở cổng 0.0.0.0).
5. **EXIF:** trình duyệt luôn vẽ ảnh ra canvas (đã xoay đúng) rồi mã hoá lại JPEG (mất EXIF/GPS) trước khi gửi; server vẫn `ImageOps.exif_transpose`; kiểm đủ 478 điểm trong [0,1].
6. **Một routine duy nhất:** routine dựng lúc hoàn tất soi da được LƯU cùng lần soi; `get_my_skin_profile` trả đúng routine đó; `build_my_routine` chỉ lấy loại da mặc định từ hồ sơ.
7. **Kiểm thử đầu-cuối bằng KH0007** (không phải KH0169 — persona của eval/test), xoá lần soi sau khi thử.
8. `landmarks_outline` chỉ lưu khi khách đồng ý lưu ảnh; crop mặt resize về bề rộng 512 px trước khi đo độ nét; thẻ sản phẩm lấy `image_url` từ Postgres; da nhạy cảm ưu tiên sản phẩm CÓ thành phần đã biết và không chứa Retinol/AHA; Docker: volume cho ảnh + `chatbot skin-models` chạy trong container.
9. Thứ tự làm: lát dọc (tải ảnh → phân tích → báo cáo) trước, rồi câu hỏi, routine, agent, QR, hành trình.

## File Structure

| File | Trách nhiệm |
|---|---|
| `backend/src/chatbot/skin/__init__.py` | |
| `skin/regions.py` | chỉ số landmark → đa giác vùng, mask, gán điểm vào vùng, ước lượng góc mặt |
| `skin/quality.py` | giải mã ảnh, cắt mặt, độ nét / độ sáng / kích thước → `QualityReport` |
| `skin/models.py` | nạp ONNX một lần; `detect_acne(crop)`, `skin_signals(crop)`; NMS numpy |
| `skin/analysis.py` | ghép: quality → regions → acne → shine → hydration → `ZoneResult`, `questions_needed` |
| `skin/classify.py` | quy tắc loại da + áp câu trả lời, vấn đề, mức độ, câu giải thích |
| `skin/routine.py` + `knowledge/cypher/skin.py` | dựng routine sáng/tối/tuần từ graph, lý do, xung đột |
| `skin/store.py` | Postgres CRUD + ảnh trên đĩa + đồng bộ Neo4j; `resync_graph()` cho build-kg |
| `skin/sessions.py` | phiên QR trên Redis |
| `api/routes/skin.py`, `schemas/skin.py` | REST `/api/v1/skin/...` |
| `db/migrations/versions/0005_skin_analyses.py` | bảng + quyền |
| `agent/tools/skin.py`, sửa `agent/tools/__init__`/builder, `prompts.py`, `tools/personal.py` (routine mặc định) | |
| `cli.py` | `chatbot skin-models` |
| Frontend `src/app/skin/page.tsx`, `skin/capture/[token]/page.tsx`, `skin/report/[id]/page.tsx`, `skin/journey/page.tsx` | |
| `src/components/skin/*` | `skin-studio`, `camera-capture`, `face-guide`, `qr-handoff`, `questions`, `face-map`, `zone-cards`, `routine-board`, `journey-chart`, `before-after` |
| `src/lib/skin/*` | `landmarker.ts` (MediaPipe), `quality.ts`, `api.ts`, `types.ts` |
| sửa `app/api/[...path]/route.ts` (DELETE + body nhị phân an toàn), `site-header.tsx` (menu "Soi da") | |
| Tests `backend/tests/unit/test_skin_*.py`, `tests/integration/test_skin_routine.py`, `tests/api/test_skin_api.py` | |

## Tasks

### Task 1: Hạ tầng + model
- [ ] `pyproject`: thêm `onnxruntime>=1.22`, `pillow>=11`; `uv sync`.
- [ ] `chatbot skin-models` tải 2 file ONNX (bỏ qua nếu đã có, kiểm kích thước); `Settings.skin_model_dir` (mặc định `backend/var/models/skin`, Docker `/models/skin`).
- [ ] Đọc metadata ONNX (input shape, `names`) → hằng số lớp; test unit: `load_models()` chạy được trên ảnh 640 đen → 0 khung.

### Task 2: Vùng + chất lượng — TDD
- [ ] Test: landmark tổng hợp (478 điểm từ một mặt chuẩn hoá) → 5 vùng có diện tích > 0, không chồng lên vùng mắt/môi; điểm (0,0) không thuộc vùng nào; yaw ≈ 0 với mặt đối xứng.
- [ ] Test: ảnh numpy sắc nét (bàn cờ) vs làm mờ → Laplacian giảm mạnh; ảnh tối → lỗi `too_dark`; mặt nhỏ → `face_too_small`.
- [ ] Code `regions.py`, `quality.py`.

### Task 3: Model + phân tích + phân loại — TDD
- [ ] Test NMS + giải mã đầu ra YOLO giả (tensor dựng tay) → đúng số khung, đúng lớp, toạ độ quy về ảnh gốc.
- [ ] Test chỉ số bóng dầu trên ảnh tổng hợp (vùng T có đốm sáng).
- [ ] Test `classify`: các tổ hợp T/U + câu trả lời → loại da chuẩn; nhạy cảm "có" → thêm; mụn ≥ 5 → "Da mụn"; nodule → cờ y khoa; `questions_needed`.
- [ ] Code `models.py`, `analysis.py`, `classify.py`.

### Task 4: Routine từ graph — TDD (integration trên Neo4j thật)
- [ ] Cypher `SKIN_STEP_CANDIDATES`: theo bước (danh mục), ngành Da Mặt, còn hàng, giá ≤ ngân sách; điểm = 3·hoạt chất khớp + 2·công dụng khớp + 2·loại da khớp + 1·mọi loại da; loại trừ hoạt chất cần tránh; trả lý do.
- [ ] `build_skin_routine(profile, budget)` → `{am:[…], pm:[…], weekly:[…], conflicts:[…]}`; test: da dầu mụn → bước đặc trị có BHA/Niacinamide; da nhạy cảm → không có Retinol/AHA; mọi sản phẩm còn hàng; xung đột Retinol × AHA cùng buổi được ghi chú.

### Task 5: Lưu trữ + phiên QR + API
- [ ] Migration 0005 `skin_analyses` (id, customer_id FK, created_at, status draft|final, source, consent_photo, photo_path, quality, zones, detections, landmarks_outline, answers, skin_types text[], concerns, routine, model_versions jsonb; index (customer_id, created_at)); GRANT cho `booking_rw` (pool của API) và `app_rw`.
- [ ] `store.py`: tạo draft, hoàn tất, liệt kê, lấy, xoá (kèm ảnh); đồng bộ Neo4j khi hoàn tất; `resync_graph()` gọi ở cuối `build_knowledge_graph`.
- [ ] `sessions.py` (Redis TTL 600 s, token `secrets.token_urlsafe(24)`, gắn customer_id).
- [ ] Routes: `POST /skin/sessions`, `GET /skin/sessions/{token}`, `POST /skin/sessions/{token}/photo` (không JWT — token là quyền), `POST /skin/analyses`, `POST /skin/analyses/{id}/answers`, `GET /skin/analyses`, `GET /skin/analyses/{id}`, `GET /skin/analyses/{id}/photo`, `DELETE /skin/analyses/{id}`. Giới hạn body 6 MB; lỗi chất lượng → 422 `{code, message}` tiếng Việt.
- [ ] Test API: luồng draft → answers → final; khách khác → 404; phiên hết hạn → 410; ảnh không lưu khi không đồng ý.

### Task 6: Agent
- [ ] Tool `get_my_skin_profile`; `build_my_routine` dùng hồ sơ da mới nhất; prompt: phân biệt soi da AI và đặt lịch soi da; cập nhật test số tool (11 → 12) và scope tool.
- [ ] Test integration với ScriptedModel: khách có hồ sơ → tool trả đúng loại da / vấn đề.

### Task 7: Frontend
- [ ] Proxy: thêm DELETE; body đọc `arrayBuffer`. Header: mục "Soi da".
- [ ] `lib/skin/landmarker.ts` (VIDEO + IMAGE mode, model tại `public/models/face_landmarker.task`, wasm CDN ghim phiên bản), `quality.ts` (độ sáng, kích thước, góc từ landmark).
- [ ] Trang + component theo luồng nghiệp vụ; `qrcode` sinh QR SVG; poll phiên.
- [ ] `npm run lint`, `npm run build`.

### Task 8: Kiểm thử đầu-cuối + docs
- [ ] Playwright: đăng nhập KH0169 → /skin → tải ảnh chân dung công khai (ảnh NASA, public domain, chỉ dùng thử) → câu hỏi → báo cáo → routine → hỏi trợ lý → hành trình; chụp màn hình kiểm tra UI desktop + mobile.
- [ ] Chat thật: "soi da cho mình", "routine theo kết quả soi da".
- [ ] Docs: README, tài liệu 2 (hướng dẫn sử dụng) mục Soi da, tài liệu 3 (luồng + công nghệ), `docs/api.md` (route mới).
