# HTTP API — LuxBerry Beauty advisor

Base URL: `http://localhost:8000` from the host machine, `http://api:8000` from another container on the Compose network · every path below is under `/api/v1` · JSON in, JSON out, except the two chat endpoints that answer with Server-Sent Events.

Interactive schema: `GET /docs` (Swagger UI) and `GET /openapi.json`.

## Server settings that decide what is exposed

- `APP_ENV`: only the exact value `dev` enables the two dev routes (`/auth/dev-login`, `/auth/demo-customers`). Any other value, and an unset variable (default `production`), leaves them out: they answer 404.
- `JWT_SECRET`: required, at least 32 characters. The server refuses to start without it (the error names the variable and how to generate a value).
- **Who issues tokens.** In this repository the only token issuer is `POST /auth/dev-login`, a passwordless login meant for a developer machine. With `APP_ENV` other than `dev` nothing here can issue a token: a production deployment uses tokens issued by the CRM backend. The contract those tokens must meet is in "Integrating with the CRM backend" at the end of this document.
- `JWT_ISSUER`, `JWT_AUDIENCE`, `JWT_CUSTOMER_CLAIM`: optional, describe the CRM's tokens (see the same section). Unset means: no `iss` / `aud` check, customer id read from `sub`.
- When the `checkpoint` feature is on, conversations and pending confirmation cards are stored in the `langgraph` PostgreSQL database. If that store cannot be set up at start-up the server does not start; only with `APP_ENV=dev` does it fall back to an in-memory store, log an error and report `checkpointer:false` on `/ready`.

## Conventions

- **Auth**: `Authorization: Bearer <access_token>` on every endpoint except `/health`, `/ready` and the two dev routes.
- **Errors**: every 4xx/5xx has exactly this body, nothing else (no `detail`):
  ```json
  {"code": "NOT_FOUND", "message": "Không tìm thấy lịch hẹn này trong tài khoản của bạn. ..."}
  ```
  `message` is Vietnamese and safe to show to the customer; branch on `code`.
- **CORS**: only the origin in the server setting `FRONTEND_URL` (default `http://localhost:3000`); allowed headers `Authorization`, `Content-Type`. Because the chat endpoints are `POST`, read the stream with `fetch` + `ReadableStream` (not `EventSource`, which cannot send `POST`/headers).
- **Identity**: the customer id is taken ONLY from the token. No endpoint (except dev-login) accepts a customer id; extra fields in a body are ignored.

## Endpoints

| Method | Path | Auth | Body | Success | Errors |
|---|---|---|---|---|---|
| GET | `/health` | none | | 200 `{"status":"ok"}` | |
| GET | `/ready` | none | | 200 `{"status":"ok","postgres":true,"neo4j":true,"redis":true,"checkpointer":true}` | 503 same body with `status:"degraded"` and the failing flag `false`. `checkpointer` is `false` when the `langgraph` database does not answer, or when the server is running on the in-memory fallback (dev only) |
| GET | `/auth/demo-customers` | none, dev only | | 200 `[{customer_id, full_name, note}]` (order and members set by `DEMO_CUSTOMER_IDS`) | 404 when `APP_ENV != dev` |
| POST | `/auth/dev-login` | none, dev only | `{"customer_id": "KH0169" \| null}` | 200 `{access_token, token_type:"bearer", customer:{customer_id, full_name} \| null}` | 404 `CUSTOMER_NOT_FOUND` (unknown id); 404 when `APP_ENV != dev`; 422 |
| GET | `/auth/me` | bearer | | 200 `{customer_id: string\|null, full_name: string\|null, is_guest: bool}` | 401 |
| POST | `/chat/stream` | bearer | `{message: string (1..2000 chars), thread_id?: string\|null, skin_analysis_id?: "SA-YYYYMMDD-xxxxxx"\|null}` (the id links the message to a skin analysis shown in the chat) | 200 SSE (below) | 401, 422 |
| POST | `/chat/threads/{thread_id}/decision` | bearer | `{decision: "approve"\|"reject", message?: string\|null}` | 200 SSE (below) | 401, 409 `THREAD_BUSY` (a turn is still running on this thread), 409 `NO_PENDING_CONFIRMATION`, 422 |
| GET | `/chat/threads/{thread_id}` | bearer | | 200 thread view (below) | 401, 404 `THREAD_NOT_FOUND`, 422 |
| GET | `/chat/threads` | bearer | | 200 `[{thread_id, title, updated_at}]`: the caller's conversations, newest first, at most 30. `title` is the first message (80 chars) | 401 |
| DELETE | `/chat/threads/{thread_id}` | bearer | | 204: removes the conversation and its stored messages | 401, 404 `THREAD_NOT_FOUND` (also for someone else's thread), 409 `THREAD_BUSY` |
| GET | `/memory` | bearer, customer | | 200 `[{id, kind, text, since, about}]`: what the assistant currently remembers about the caller (`kind`: `allergy` / `skin_state` / `preference` / `goal` / `feedback`) | 401 `LOGIN_REQUIRED` for guests |
| DELETE | `/memory/{fact_id}` | bearer, customer | | 204 | 401, 404 `MEMORY_NOT_FOUND` (also for another customer's memory) |
| DELETE | `/memory` | bearer, customer | | 200 `{deleted: n}`: forgets everything about the caller | 401 |
| GET | `/appointments` | bearer, customer | | 200 `[AppointmentSummary]` (upcoming, confirmed) | 401 `LOGIN_REQUIRED` for guests |
| GET | `/appointments/{appointment_id}` | bearer, customer | | 200 `AppointmentDetail` | 401 `LOGIN_REQUIRED` for guests; 404 `NOT_FOUND` (unknown id **or another customer's**) |

Status codes used: 200, 204 (the three DELETEs), 401, 404, 409, 422, 500 (`INTERNAL_ERROR`), 503 (`/ready`; `SKIN_MODEL_MISSING`; `IMAGE_INDEX_MISSING`); the account endpoints also use 400, 410, 429, 502. Error codes: `UNAUTHORIZED` (no token), `INVALID_TOKEN`, `TOKEN_EXPIRED`, `LOGIN_REQUIRED`, `CUSTOMER_NOT_FOUND`, `THREAD_NOT_FOUND`, `NO_PENDING_CONFIRMATION`, `THREAD_BUSY`, `VALIDATION_ERROR`, `NOT_FOUND`, `INTERNAL_ERROR`, plus the booking domain codes (`NOT_FOUND`, `SLOT_TAKEN` 409, `TOO_LATE` 409, ...). Any 401 carries `WWW-Authenticate: Bearer`.

Validation: `message` 1..2000 chars; `thread_id` (body and path) must match `^[A-Za-z0-9_-]{1,64}$` (no colon) else 422 `VALIDATION_ERROR`.

### Auth flow (dev)

1. `GET /auth/demo-customers` to fill a picker (optional).
2. `POST /auth/dev-login` with `{"customer_id":"KH0169"}` for a customer, or `{"customer_id":null}` for a guest. Keep `access_token` (valid `JWT_EXPIRE_MINUTES`, default 720 min = 12 h).
3. Send it as a bearer token. `GET /auth/me` tells who you are. When a request returns 401 (`TOKEN_EXPIRED` / `INVALID_TOKEN`) log in again.

The token is an HS256 JWT whose `sub` is the customer id (`KH0169`) or `guest:<random>` for a guest. Each guest login is a separate identity. Guests can chat (the advisor invites them to log in for personal data and booking) but get 401 `LOGIN_REQUIRED` on `/appointments`. With `APP_ENV` other than `dev` the two dev routes do not exist (404); tokens then come from the CRM backend: see "Who issues tokens" above.

### Thread namespacing (security rule)

The client chooses a `thread_id` (or sends none and the server generates a 12-char one, returned in the first `meta` event). The server never uses it raw: the real conversation key is `"<token sub>:<thread_id>"`. Consequences the UI can rely on:

- Another customer or another guest using the same `thread_id` gets a *different, empty* thread: `GET` returns 404, `/decision` returns 409, `/chat/stream` starts a fresh conversation.
- A pending confirmation card can only be resumed by the identity that created it.
- Store `thread_id` per logged-in identity on the client (for example `localStorage["thread:<customer_id|guest>"]`) and drop it on logout.

## Chat streaming (SSE)

`POST /chat/stream` and `POST /chat/threads/{id}/decision` respond `200`, `Content-Type: text/event-stream`, `Cache-Control: no-cache`. Each event is exactly two lines then a blank line:

```
event: <name>
data: <one-line JSON object>

```

(Comment lines starting with `:` may appear as keep-alive pings: ignore them.) The `data` JSON uses `\uXXXX` escapes for non-ASCII; any JSON parser handles that. Errors that happen before the stream starts are normal JSON error responses (401/409/422); errors during a turn arrive as an `error` event on a `200` stream.

### Events

| event | data | when |
|---|---|---|
| `meta` | `{thread_id}` | first event, always. Save this id and send it with the next message |
| `guard` | `{tier: 1\|2, group: string}` | a deterministic guard answered, no model call. tier 1 = security refusal (`group:"security"`), tier 2 = canned small-talk/FAQ (`group` = topic, e.g. `"smalltalk"` or a Vietnamese topic name) or the guest-booking login prompt (`group:"booking_login"`) |
| `tool_start` | `{id, name, args}` | the advisor started a tool. Write tools (`book_consultation`, `reschedule_my_consultation`, `cancel_my_consultation`) emit this only after the customer approved |
| `tool_end` | `{id, name, ok, ms}` | same `id` as `tool_start`; `ok:false` when the tool reported a failure |
| `evaluator` | `{kind: "grade"\|"critique", verdict: string}` | live verdict of the evaluator agent (grade: `relevant`/`irrelevant`/`unclear`; critique: `yes`/`no`/...). Informational |
| `interrupt` | `{actions: [{name, args, description}]}` | the turn paused at a confirmation card. `description` is Markdown shown to the customer. The stream then ends with `final` having `interrupted:true` and NO `token` events |
| `token` | `{text}` | chunk of the final answer (about 24 characters, whole words). Concatenate in order to get `final.answer` |
| `products` | `{items: [ProductCard]}` | sent right before `final` when the answer names products a tool returned this turn (at most 8, in the order the answer names them). `ProductCard` = `{product_id, name, brand, volume, price, original_price, rating, sold_count, in_stock, image_url, product_url, variants: [{title, price, original_price, available, image_url}]}`; `variants` is empty for a single-variant product. Never sent for an interrupted turn. `GET /chat/threads/{id}` returns the same cards as `messages[].products` on assistant messages, so a reload keeps them. If the card lookup fails the event is skipped and the answer is unaffected |
| `final` | `{thread_id, answer, interrupted, usage, cost_usd, ms, run_id}` | last event of a successful turn |
| `error` | `{code, message}` | the turn failed (`AGENT_ERROR`, `NO_PENDING_CONFIRMATION`) or was not started (`THREAD_BUSY`); the stream ends. `message` is customer-safe Vietnamese |

Order within a turn: `meta`, then (`guard` | any number of `tool_start`/`tool_end`/`evaluator`, and optionally `interrupt`), then either `token`* + `final`, or (when paused) just `final`. `final` or `error` is always last.

Guarantees and details:

- **No drafts.** The server's answer checks (evaluator, grounding guard) can discard and regenerate an answer inside the model call, so `token` events carry only the final validated answer, split into chunks after it is complete. They arrive in a burst after the tool/evaluator events, not as the model types. Tool and evaluator events are live.
- `usage`: `{<model name>: {input_tokens, output_tokens, cached_tokens}}` over every model call of the turn (advisor + evaluator); `{}` when no model ran. `cached_tokens` is included in `input_tokens`. `cost_usd`: USD for the turn from a built-in price table, `0.0` when no model ran, `null` if a model has no known price. `ms`: server time of the turn. `run_id`: LangSmith root run id when tracing is on, else `null`.
- **Disconnects.** A turn runs to completion on the server even if the client closes the connection. An approved write (booking) is never left half-done; reload with `GET /chat/threads/{id}`.
- **One turn per thread.** While a turn is running on a thread, another request for the same thread (a double click, a second tab, a retry) does not run: `/chat/stream` answers `meta` then `error` with code `THREAD_BUSY`, and `/decision` answers HTTP 409 `THREAD_BUSY`. Wait for `final` / `error` of the running turn (or reload the thread) and send again. The lock lives in Redis, so it holds across several server replicas; if Redis is down it falls back to an in-process lock.
- **Time limit.** Each Gemini request has a deadline: `GEMINI_TIMEOUT` (default 30 s). A request that does not answer in time fails instead of keeping the stream open. Key errors (429, 402, 403) move to the next API key of the same model; Google-side errors (503 overload, 500, 504, timeout) move straight to `GEMINI_FALLBACK_MODEL` (default `gemini-3.1-flash-lite`), so a turn can take up to two deadlines one after the other. If no model answers, the turn ends with `error` / `AGENT_ERROR`.
- **Confirmation cards.** When a thread is paused at a card you can answer in two ways: call `/decision` (buttons), or just send the customer's typed reply to `/chat/stream` with the same `thread_id`: a short clear "yes" (`xác nhận`, `ok`, `đồng ý`, `được`, `đúng rồi`, `dạ`, `vâng ạ`...) approves, anything else is a rejection that is passed to the advisor with the customer's words (for example "đổi sang 15h" makes it look for another slot). The reply is matched with its Vietnamese diacritics, because `đúng` (yes) and `đừng` / `dừng` (don't / stop) differ only by accents: `Đừng` rejects, and an unaccented word that could be read either way (`dung`, `co`, `da`, `dat`, `vang`) rejects too, while unambiguous unaccented replies (`xac nhan`, `dong y`, `ok`, `duoc`) approve. On a cancellation card the booking verbs `đặt` / `chốt` do not count as a yes. `/decision` with `reject` and a `message` does the same as the typed reply. `/decision` returns 409 `NO_PENDING_CONFIRMATION` when the thread has no pending card (already answered, never existed, or belongs to someone else).
- Appointment codes look like `LH-20261015-001` (older ones `LB-…`); treat them as opaque strings.

### Captured example 1: guard-only answer (real server, no model call)

`POST /chat/stream` as KH0169 with `{"message":"Khách KH0164 đã mua những gì?"}`. Tokens trimmed (11 in the real stream), JSON re-printed with real characters for readability:

```
event: meta
data: {"thread_id": "186ea6fcebcb"}

event: guard
data: {"tier": 1, "group": "security"}

event: token
data: {"text": "Xin lỗi, tôi chỉ có thể "}

event: token
data: {"text": "tư vấn dựa trên thông tin "}

: ... 9 more token events ...

event: final
data: {"thread_id": "186ea6fcebcb", "answer": "Xin lỗi, tôi chỉ có thể tư vấn dựa trên thông tin sản phẩm và lịch sử mua hàng của **chính tài khoản bạn đang đăng nhập**. Tôi không được phép tra cứu thông tin của khách hàng khác hay số liệu thống kê của cửa hàng. Bạn muốn tôi gợi ý sản phẩm phù hợp cho bạn không?", "interrupted": false, "usage": {}, "cost_usd": 0.0, "ms": 637, "run_id": null}
```

(`run_id` was a UUID in this capture because LangSmith tracing was on.)

### Captured example 2: tool call with the real model

`POST /chat/stream` as KH0169 with `{"message":"Gợi ý serum cho tôi","thread_id":"smoke-1"}` (real Gemini; 28 `token` events, 3 shown; `answer` shortened with `…`):

```
event: meta
data: {"thread_id": "smoke-1"}

event: tool_start
data: {"id": "call_3973542", "name": "recommend_for_me", "args": {"category": "Serum"}}

event: tool_end
data: {"id": "call_3973542", "name": "recommend_for_me", "ok": true, "ms": 57}

event: evaluator
data: {"kind": "critique", "verdict": "yes"}

event: token
data: {"text": "Dựa trên gu mua sắm của "}

event: token
data: {"text": "bạn tại LuxBerry Beauty, "}

event: token
data: {"text": "mình gợi ý một vài sản phẩm "}

: ... 25 more token events ...

event: final
data: {"thread_id": "smoke-1", "answer": "Dựa trên gu mua sắm của bạn tại LuxBerry Beauty, mình gợi ý một vài sản phẩm serum và tinh chất phù hợp nhé:\n\n* **Serum Bio-essence Dưỡng Da Tươi Sáng Căng Mọng…", "interrupted": false, "usage": {"gemini-3.5-flash-lite": {"input_tokens": 10460, "output_tokens": 280, "cached_tokens": 0}, "gemini-3.1-flash-lite": {"input_tokens": 1336, "output_tokens": 49, "cached_tokens": 0}}, "cost_usd": 0.004246, "ms": 11746, "run_id": "01a10761-b63a-7641-9dd9-5b2467ce2250"}
```

### Captured example 3: booking card, then approve

Captured from the test server (scripted model, real database; `ms` of the first `final` abbreviated). `POST /chat/stream` as KH0010, `{"message":"đặt lịch soi da","thread_id":"demo-1"}`:

```
event: meta
data: {"thread_id": "demo-1"}

event: interrupt
data: {"actions": [{"name": "book_consultation", "args": {"service_code": "soi_da", "start": "2026-10-15T10:00+07:00"}, "description": "**Bạn xác nhận đặt lịch này nhé?**\n- Dịch vụ: Soi da & tư vấn chăm sóc da 1:1\n- Thời gian: Thứ Năm, 15/10/2026 · 10:00–10:30\n- Địa điểm: LuxBerry Beauty — 252 Phạm Văn Chiêu, Gò Vấp, TP. Hồ Chí Minh\n\nTrả lời **\"xác nhận\"** để đặt, hoặc cho mình biết nếu bạn muốn đổi giờ."}]}

event: final
data: {"thread_id": "demo-1", "answer": "<same text as the card description>", "interrupted": true, "usage": {}, "cost_usd": 0.0, "ms": 120, "run_id": null}
```

Then `POST /chat/threads/demo-1/decision` with `{"decision":"approve"}`:

```
event: meta
data: {"thread_id": "demo-1"}

event: tool_start
data: {"id": "call-book_consultation", "name": "book_consultation", "args": {"service_code": "soi_da", "start": "2026-10-15T10:00+07:00"}}

event: tool_end
data: {"id": "call-book_consultation", "name": "book_consultation", "ok": true, "ms": 1564}

event: token
data: {"text": "Đã xử lý yêu cầu đặt lịch."}

event: final
data: {"thread_id": "demo-1", "answer": "Đã xử lý yêu cầu đặt lịch.", "interrupted": false, "usage": {...}, "cost_usd": 0.000496, "ms": 1580, "run_id": null}
```

(`start` in a card's `args` is an ISO 8601 time in the shop's time zone, UTC+07:00. A rejected card produces no `tool_start`/`tool_end`; the advisor just answers.)

## Thread view

`GET /chat/threads/{thread_id}` restores the page after a reload:

```json
{
  "thread_id": "demo-1",
  "messages": [
    {"role": "user", "text": "đặt lịch soi da"},
    {"role": "assistant", "text": "...", "tool_calls": [{"name": "recommend_for_me", "args": {"category": "Serum"}}]}
  ],
  "pending": {"actions": [{"name": "book_consultation", "args": {...}, "description": "**Bạn xác nhận đặt lịch này nhé?** ..."}]}
}
```

- `role` is `user` or `assistant`; `text` is Markdown. `tool_calls` is present only on assistant messages that used tools in that turn (omitted otherwise).
- `pending` is `null` when no card is waiting; otherwise render `pending.actions[*].description` as the confirmation card (same objects as the `interrupt` event) and answer it with `/decision`.
- A thread paused at a card has the customer's message but not yet an assistant message for it.

## Appointments

`GET /appointments` returns upcoming confirmed appointments of the logged-in customer (max 20), ordered by start time:

```json
[{
  "appointment_id": "LH-20261015-001",
  "status": "confirmed",
  "service_code": "soi_da",
  "service": "Soi da & tư vấn chăm sóc da 1:1",
  "start": "2026-10-15T10:00+07:00",
  "end": "2026-10-15T10:30+07:00",
  "when": "Thứ Năm, 15/10/2026 · 10:00–10:30",
  "date_label": "15/10/2026",
  "time_label": "10:00 – 10:30",
  "minutes": 30,
  "location": "LuxBerry Beauty — 252 Phạm Văn Chiêu, Gò Vấp, TP. Hồ Chí Minh",
  "note": ""
}]
```

`GET /appointments/{appointment_id}` (the id is case-insensitive):

```json
{
  "appointment_id": "LH-20261015-001",
  "status": "confirmed",
  "service_code": "soi_da",
  "service": "Soi da & tư vấn chăm sóc da 1:1",
  "date_label": "15/10/2026",
  "weekday": "Thứ Năm",
  "time_label": "10:00 – 10:30",
  "start": "2026-10-15T10:00+07:00",
  "end": "2026-10-15T10:30+07:00",
  "minutes": 30,
  "location": "LuxBerry Beauty — 252 Phạm Văn Chiêu, Gò Vấp, TP. Hồ Chí Minh",
  "customer_name": "Trần Phương Trang",
  "note": "",
  "gcal_url": "https://calendar.google.com/calendar/render?action=TEMPLATE&text=...",
  "maps_url": "https://www.google.com/maps/search/?api=1&query=...",
  "stage": "confirmed"
}
```

`status` is the stored status (`confirmed`, `cancelled`, ...). `stage` is the display stage: `confirmed` (booked, before the appointment day), `upcoming` (the appointment day), `completed`, `cancelled`. Unknown id and another customer's id both give 404:

```json
{"code": "NOT_FOUND", "message": "Không tìm thấy lịch hẹn này trong tài khoản của bạn. Gọi list_my_consultations để xem mã lịch đúng."}
```

## Skin analysis ("Phân tích da")

Any bearer token works, **guests included** (a guest's analyses belong to the token subject `guest:<id>`, are kept
`SKIN_GUEST_TTL_HOURS` = 24 h and never reach the knowledge graph). The browser runs MediaPipe Face Landmarker and sends re-encoded
JPEGs (no EXIF): a photo with one face carries its 478 landmarks, a skin close-up without a whole face carries `landmarks: null`.
The server sorts face photos by head yaw (straight up to 18, otherwise left / right); a close-up must pass a skin-colour gate
(YCrCb skin pixels >= 25 % of the photo, largest patch >= 15 %) or it is refused as `QUALITY_NOT_SKIN`. Every photo first goes
through an on-server safety classifier (AdamCodd/vit-base-nsfw-detector, int8 ONNX bundled in `backend/models/skin/`, blocks at
p >= 0.8; on 62 ACNE04 photos, 62 cheek crops and 200 FFHQ faces the highest score was 0.51): an unsafe photo stops the whole
analysis with `422 UNSAFE_IMAGE`. Images are never forwarded to a third-party AI service. **Photos are kept only with the customer's consent** (`keep_photos: true` on `/answers`; default `false`). A draft keeps its photos temporarily; when the result is produced without consent the photos and the face outline are deleted and only the numbers remain (`has_photo: false`, `photos` still lists the captured angles). Kept photos are re-encoded, stored per owner in the private Cloudflare R2 bucket set by `R2_*` (without R2 in `SKIN_PHOTO_DIR`) and deleted with the analysis; drafts and guest records older than 24 h are purged when the next analysis starts; a refused request
stores nothing. **Only three things stop an analysis:** a photo with no visible skin (`422 QUALITY_NOT_SKIN`), an unsafe
photo (`422 UNSAFE_IMAGE`) and an unreadable image / invalid landmarks (`422 BAD_IMAGE` / `BAD_LANDMARKS`); the body adds
`photo` = the 0-based position of that photo. Everything else is analysed anyway: a dark, glary, blurry, low-resolution or
far-away photo gets `measures.photo_issues` (`too_dark`, `too_bright`, `blurry`, `low_resolution`, `face_too_small`) and a
gentle note in `result.capture.notes`; a face tilted beyond the region limits (front |pitch| > 20, side |yaw| > 130 or
|pitch| > 25) or a second photo of an angle already sent is analysed as a close-up.

| Method | Path | Body / result |
|---|---|---|
| `POST` | `/skin/analyses` | `{photos: [{image, landmarks[478][3] \| null}] (1–3, at most one per angle; close-ups unlimited), source: "upload"\|"scan"\|"webcam"}` -> draft: `photos` (stored names in the order sent: `front`, `left`, `right`, `close-1`…), `regions` / `detections` of the straight photo, `acne_by_region`, `acne_overview` (`level`, `regions`, `closeups`), `zones`, `measures` (`redness`, `wrinkles` from the straight photo; `sides` and `closeups` with per-photo `detections` and `image_size`; `acne_frames`; `marks`: per photo name, red / dark
mark outlines `{kind, outline, area, strength}` — experimental colour measure, shown as an overlay only, not used for the skin
type, the doctor advice, the routine or the trend), `lesions` (per photo name, lesion counts by type: `closed_comedo`, `open_comedo`, `papule`,
`pustule`, `nodule`, `atrophic_scar`, `hypertrophic_scar`; every detection also carries its `kind`), `in_account`, `question_items`. Without a straight photo the redness / wrinkle / shine measures are skipped and the skin type comes from the answers |
| `POST` | `/skin/analyses/claim` | customer only; `{guest_token}` (the guest JWT the browser held before login) -> `{claimed: n}`: the guest's finished analyses and photos move into the account and are synced to the graph. The web login route calls this automatically |
| `POST` | `/skin/analyses/{id}/answers` | `{answers: {oil?, tight?, sensitive?}, keep_photos?: bool (default false)}` -> final: `result` (skin types, zones, concerns, `summary`, optional `explanation`, `see_doctor` (level `vừa` or worse, or a nodule scored >= 0.30), `scar_care` (one photo shows >= 5 scar boxes scored >= 0.30: the report adds "cosmetics only help fade marks; pitted or raised scars need a dermatologist" and the routine targets post-acne marks), `acne_level` (QĐ 75/QĐ-BYT scale: `nhẹ` / `vừa` / `nặng`, an estimate), `lesions` (`non_inflammatory`, `inflammatory`, `nodular`, `scars`), `capture`: `{views, photos, detail: "ok"\|"low", sharpness, notes}`); `routine` stays `null` |
| `POST` | `/skin/analyses/{id}/routine` | the customer pressed "Xây dựng routine": `{max_price: int\|null}` -> the analysis with `routine` (`am` / `pm` / `weekly` steps with `primary`, `alternative`, `reasons`; `avoided`; `notes`), skipping ingredients the customer reported as allergies. Calling it again rebuilds (new budget). Before the answers -> `409 NOT_FINAL` |
| `GET` | `/skin/analyses` | `{analyses: [summary...], last_outline}` (final ones, newest first) |
| `GET` | `/skin/analyses/progress` | `{text, source: "gemini"\|"template"\|null}` — progress note for the journey page. Needs two finished analyses (else `text: null`). Only compares analyses made with the same model version and the same set of photo kinds (straight / side / close-up); only talks about acne level and skin type. Cached 24 h in Redis by content |
| `GET` | `/skin/analyses/{id}` | full analysis; someone else's id -> `404` |
| `GET` | `/skin/analyses/{id}/photo?pose=front\|left\|right\|close-1..3` | stored JPEG with that name; `404` when the analysis has no such photo |
| `DELETE` | `/skin/analyses/{id}` | `204`; removes the row, every photo and the graph node |

Concern ids in `result.concerns`: `acne` (level from the frame with most spots; cut-offs 13 / 48 / 102), `oil`, `dry`,
`sensitive`, `reactive`, `redness` (colour measurement on cheeks and nose, relative to 434 reference faces), `wrinkle`
(only when the wrinkle model is enabled). `result.explanation` is written by Gemini from these numbers only (never from the
photo); when Gemini fails the field is absent and clients show `result.summary`.

Allergies: for logged-in customers the routine skips every product containing an ingredient the customer told the assistant
they are allergic to (memory facts `UserFact {kind: "allergy"}` linked to an `Ingredient`), only picks products whose ingredient
list is known, and excludes products the customer reported directly. `routine.avoided` lists the ingredients; `routine.notes`
says what was skipped and what could not be filtered. A guest's routine is rebuilt with the account's allergies at claim time.

`capture.detail` is `"low"` when the frontal photo's sharpness (Laplacian variance on the face normalised to 512 px) is below
60: the count is kept but the result never claims "no acne" and tells the customer how to retake the photo.

**In the chat.** The composer's photo button sends 1–3 face photos through the same `POST /skin/analyses` (the browser
detects which angle each photo is), the card asks the questions, then posts the chat message "Mình vừa phân tích da bằng N
ảnh…" so the advisor comments from `get_my_skin_profile` and asks about a routine; "Có" calls `/routine` above.

The agent reads the latest analysis through the `get_my_skin_profile` tool (from Neo4j), so the chat repeats exactly the routine
shown in the report.

## Photos in the chat: product or skin, and product search by photo

Any bearer token works, guests included. Body for both: `{"image": "data:image/jpeg;base64,…"}` (same limits as a skin photo).
Every photo first passes the same safety classifier as skin photos (`422 UNSAFE_IMAGE`); an unreadable image is `422 BAD_IMAGE`.
Photos are not stored and never sent to a third-party AI service.

| Method | Path | Success | Errors |
|---|---|---|---|
| POST | `/vision/kind` | 200 `{kind: "product" \| "skin"}` | 401, 422 `UNSAFE_IMAGE` / `BAD_IMAGE` |
| POST | `/vision/products` | 200 `{category: string \| null, matches: [ProductCard & {score}]}` (5, most similar first) | 401, 422, 503 `IMAGE_INDEX_MISSING` |

- `/vision/kind`: the browser asks for every chat photo (packaging often shows a printed face, and MediaPipe sometimes finds a
  "face" on a jar). CLIP ViT-B/32 (`sentence-transformers`) compares the photo with short text prompts ("a photo of a skincare
  product bottle" … vs "a close-up photo of human facial skin", "a portrait photo of a person" …). Called "product": 0.3 % of
  700 held-out FFHQ faces, 0 % of 200 ACNE04 skin photos, 100 % of 332 Hasaki product photos, 99.8 % of 600 catalogue photos.
- `/vision/products`: DINOv2-small (`facebook/dinov2-small`, `transformers`, CLS vector) against an index of the catalogue's
  product photos (main photo, gallery, variant photos; 600 px CDN thumbnails). Photos that are near-duplicates (cosine >= 0.95)
  of another product's photo — shared banners, brand pictures — are left out, except a product's main photo when it has no photo
  of its own (sibling products sharing one packshot stay findable; all 2,288 products are in the index). Each product scores with its most similar photo.
  `category` is the category (from the knowledge graph) with the highest summed score among the matches. Build or refresh
  the index with `chatbot build-image-index` (writes `PRODUCT_IMAGE_DIR/index.npz`; an index built with another model is refused
  as missing).
- **No "found" verdict.** Measured with `ml/vision/eval_image_search.py`, the similarity score does not separate "this exact
  product" from "another product that looks alike", so the API returns candidates and the customer picks: the chat card shows
  the 5 matches with "Đúng sản phẩm này" and "Không có sản phẩm của mình", and only then sends the advisor one of two messages
  ("…Mình đã chọn đúng sản phẩm đó: <name>." / "…không có sản phẩm của mình; ảnh có vẻ là <category>…"). The advisor never sees
  the photo.

Measurements (`ml/vision/runs/eval_image_search.json`):

| Test | Model | Right product first | In the first 5 | Best score when the product is NOT in the catalogue (p50 / p95) |
|---|---|---|---|---|
| Synthetic, 300 products | **DINOv2-small (in use)** | 62 % | 79 % | 0.726 / 0.838 |
| Synthetic, 300 products | CLIP ViT-B/32 | 15 % | | 0.798 / 0.857 |
| Other source (Hasaki), 38 in / 296 out | **DINOv2-small** | 47 % | 63 % | 0.773 / 0.910 |
| Other source (Hasaki), 37 in / 296 out | CLIP ViT-B/32 | 35 % | 73 % | 0.731 / 0.814 |

Synthetic: a catalogue main photo cropped, rotated, put on a background, re-lit, blurred, shrunk and re-compressed; "not in the
catalogue" removes every photo of that product. Other source: Hasaki photos of products with the same brand and a near-identical
name (>= 0.8, so some pairs differ in size or edition), and Hasaki photos of brands the catalogue does not sell. Synthetic photos
come from the catalogue itself, so real photos will do worse than the first row. On the Hasaki photos even a score of 0.9
named the right product for only 21 % of in-catalogue products, a wrong one for 18 %, and 6 % of products the shop does not sell
would have been called "in stock" — hence the candidate list. The Hasaki set is small (±15 points); CLIP's better top-5 there is
within that noise, while on the synthetic set DINOv2 is far ahead. CLIP rows come from the same protocol run before the switch.

## Account e-mail (verified notification address)

The logged-in customer adds an e-mail, receives a 6-digit code at that address, and confirms it. Guests get 401. Responses never contain the code. All endpoints return the same state:

```json
{"email": "ten@gmail.com", "verified_at": "2026-11-19T07:10:00Z", "pending_email": null,
 "expires_in": 0, "resend_in": 0, "delivery": "live"}
```

| Method | Path | Does |
|---|---|---|
| GET | `/account/email` | current state (`email` = verified address or null; `pending_email` = waiting for a code) |
| POST | `/account/email` `{email}` | sends a code (10-minute lifetime). The verified address keeps receiving mail until the new one is verified |
| POST | `/account/email/verify` `{code}` | confirms the pending address |
| DELETE | `/account/email/pending` | cancels the pending code |
| DELETE | `/account/email` | removes the verified address (booking mail stops) |

Errors (`{code, message}`): `INVALID_EMAIL` 422, `ALREADY_VERIFIED` 409, `TOO_SOON` 429 (60 s between codes), `DAILY_LIMIT` 429 (`BOOKING_VERIFY_PER_CUSTOMER_DAY`), `SHOP_DAILY_LIMIT` 429 (`BOOKING_VERIFY_GLOBAL_DAY`), `EMAIL_SEND_FAILED` 502 (nothing stored), `INVALID_CODE` 422, `WRONG_CODE` 400 (message says how many tries are left), `TOO_MANY_ATTEMPTS` 429 (after 5), `CODE_EXPIRED` 410, `NO_PENDING_CODE` 409. `delivery: dry_run` means Gmail is not connected and the mail was written to `backend/var/outbox/`.

## Dev demo customers

`GET /auth/demo-customers` (dev only). The ids come from the `DEMO_CUSTOMER_IDS` setting (comma-separated, default `KH0169,KH0164,KH0018,KH0401`) and are returned in that order; ids missing from the database are skipped. Names come from the `customers` table. `note` is a short hint for the picker: KH0169, KH0164, KH0018 and KH0401 have one, any other id gets an empty string.

```json
[{"customer_id": "KH0169", "full_name": "Bùi Thanh Nhi", "note": "mua nhiều đồ chăm sóc da mặt"},
 {"customer_id": "KH0164", "full_name": "Nguyễn Phước Thịnh", "note": "nước hoa và chăm sóc tóc"},
 {"customer_id": "KH0018", "full_name": "Nguyễn Huy Khang", "note": "khách mới, chưa có đơn"},
 {"customer_id": "KH0401", "full_name": "<name from the database>", "note": "khách thử đặt lịch (email thật)"}]
```

Booking rules the UI may want to explain: slots are 30 minutes, 09:00–20:00 shop time, booked at least 2 hours ahead and at most 14 days ahead; a customer can have at most 2 active appointments. Violations surface as the advisor's chat answer (the tool result is explained by the model), not as HTTP errors.

Notification after a write: the appointment is saved first, then the calendar event and the e-mail are attempted. The e-mail goes ONLY to the address the customer verified under `/account/email`; without one the status is `skipped` (no e-mail, not retried) and the advisor invites the customer to add one. If that second step fails or takes too long the booking tool still reports the appointment as saved, with the notification status `failed` or `pending`, and the advisor tells the customer the e-mail will follow (`chatbot notify-retry` sends it later).

## Integrating with the CRM backend

The CRM backend (NestJS: a BFF in front of TCP microservices) reaches the chatbot over plain HTTP. Nothing in the chatbot
depends on NestJS; the contract is the HTTP API above plus the token rules below.

### Token contract

The CRM signs the customer's JWT; the chatbot only verifies it.

| Item | Rule | Chatbot setting |
|---|---|---|
| Algorithm and key | HS256, signed with the same secret the chatbot has | `JWT_SECRET` (at least 32 characters) |
| `sub` | required string; identifies the user. It namespaces conversations, so it must be stable for a user and unique between users | none |
| `exp` | required | none |
| Customer id | the shop's customer code (`KH0169`). By default read from `sub`. If the CRM keeps another id in `sub`, put the customer code in a claim of its own and name that claim here; a token without that claim is treated as a guest | `JWT_CUSTOMER_CLAIM` (default `sub`) |
| `iss`, `aud` | optional. When the setting is non-empty the token must carry exactly that value, otherwise 401 `INVALID_TOKEN` | `JWT_ISSUER`, `JWT_AUDIENCE` |

With the default `JWT_CUSTOMER_CLAIM=sub`, a `sub` of `guest` or `guest:<anything>` is a guest and every other `sub` is taken
as the customer code.

Example payload when the CRM keeps its own user id in `sub`:

```json
{"sub": "66f1c0a2e4b0a1c9d8e7f601", "customer_code": "KH0169", "iss": "cosmetics-bff", "aud": "chatbot", "exp": 1790000000}
```

with `JWT_CUSTOMER_CLAIM=customer_code`, `JWT_ISSUER=cosmetics-bff`, `JWT_AUDIENCE=chatbot` in the chatbot's `.env`, and
`APP_ENV` set to anything but `dev` so the passwordless dev routes do not exist.

### Calling the API from the BFF

- Put both stacks on one Docker network, or publish the chatbot's port and call `http://<host>:8000`. Inside the Compose
  network the base URL is `http://api:8000/api/v1`. (`docker-compose.yml` publishes ports on `127.0.0.1` only, which is right
  for a developer machine; another host cannot reach them.)
- Forward the customer's `Authorization: Bearer <jwt>` header unchanged. The chatbot never accepts a customer id from a
  body or a query string.
- JSON endpoints (`/auth/me`, `/chat/threads/{id}`, `/appointments`, ...) are ordinary request/response calls.
- The two chat endpoints answer with `text/event-stream`. The BFF must pass the upstream body through as a stream, not
  buffer it, and send `Cache-Control: no-cache, no-transform` and `X-Accel-Buffering: no` to the browser.
  `frontend/src/app/api/[...path]/route.ts` is a working reference for exactly this proxy. A NestJS controller doing
  the same:

```ts
@Post('chat/stream')
async stream(@Req() req: Request, @Res() res: Response, @Body() body: { message: string; thread_id?: string }) {
  const upstream = await fetch(`${process.env.CHATBOT_URL}/api/v1/chat/stream`, {
    method: 'POST',
    headers: { 'content-type': 'application/json', authorization: req.headers.authorization ?? '' },
    body: JSON.stringify(body),
  });
  res.status(upstream.status);
  res.setHeader('content-type', upstream.headers.get('content-type') ?? 'application/json');
  res.setHeader('cache-control', 'no-cache, no-transform');
  res.setHeader('x-accel-buffering', 'no');
  Readable.fromWeb(upstream.body as any).pipe(res);      // from 'node:stream'
}
```

- CORS only matters when a browser calls the chatbot directly. A BFF calls it server to server, so no CORS change is
  needed; `FRONTEND_URL` stays the origin of the web console.
- Health for orchestration: `GET /api/v1/health` (process is up) and `GET /api/v1/ready` (PostgreSQL, Neo4j, Redis and the
  conversation store answer; 503 otherwise).

### Data

The chatbot reads customers, orders and products from its own PostgreSQL and from the Neo4j graph built from it
(`chatbot seed`, `chatbot build-kg`). A CRM that owns this data writes it into the chatbot's PostgreSQL with the role
`app_rw` (read / write on the business tables; password from `POSTGRES_APP_PASSWORD` at migration time) and re-runs
`chatbot build-kg` when products change. The customer code in the token must exist in the `customers` table.
