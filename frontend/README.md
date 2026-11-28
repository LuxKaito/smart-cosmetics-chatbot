# LuxBerry Beauty — bàn thử chatbot

Web console (Next.js 16, App Router, TypeScript, Tailwind CSS v4, shadcn/ui) used to try the
LuxBerry advisor API. All UI text is Vietnamese.

Screens: `/` pick who you are · `/chat` conversation with a "Luồng xử lý" tab · `/skin`, `/skin/report/[id]`, `/skin/journey` skin analysis · `/account` verified e-mail · `/appointments`
list · `/appointments/[id]` appointment detail (target of the "Xem chi tiết lịch hẹn" e-mail button).

## Run

In Docker, with the rest of the stack (from the repository root): `docker compose up -d --build`, then open
http://localhost:3000. The image is built from `Dockerfile` in this folder using Next.js `output: "standalone"`; the `web`
service gets `BACKEND_URL=http://api:8000` from `docker-compose.yml`.

On the host, for development — prerequisites: Node 22.6+ (`npm test` uses Node's built-in TypeScript type stripping), the
backend running on http://localhost:8000 (`cd ../backend && uv run fastapi dev`, or the `api` container).

```bash
npm install
npm run dev          # http://localhost:3000
npm run lint
npm test             # checks the return-URL filter (src/lib/safe-next.ts); needs no backend
npm run build && npm start
```

The backend allows CORS only for `FRONTEND_URL` (default `http://localhost:3000`), but the browser
never calls it directly (see "Proxy"), so no CORS setup is needed for this console.

## Environment

| Variable | Default | Meaning |
|---|---|---|
| `BACKEND_URL` | `http://localhost:8000` | FastAPI base URL. Server-side only, never sent to the browser. |
| `COOKIE_SECURE` | unset | Set to `true` in production builds served over HTTPS to mark the session cookie `Secure`. |

Copy `.env.example` to `.env.local` to override them.

## Project layout

```
src/app/                 routing files only (pages, route handlers)
src/components/ui/       shadcn components in use (button, input, textarea)
src/components/chat/     conversation, confirmation card, inspector, composer
src/components/appointments/
src/hooks/use-chat-stream.ts
src/lib/                 constants, server-side fetch helpers, SSE client, labels, generated API types
```

Server Components are the default; `"use client"` is only on interactive leaves (identity picker,
chat console and its parts, logout button).

## Proxy and session

- `src/app/api/[...path]/route.ts` is a catch-all Route Handler. It forwards `GET`/`POST` to
  `${BACKEND_URL}/api/v1/...`, adds `Authorization: Bearer <JWT>` taken from the httpOnly cookie
  `lb_token`, and returns the upstream `ReadableStream` untouched with the upstream `Content-Type`
  (plus `Cache-Control: no-cache, no-transform` and `X-Accel-Buffering: no` for SSE), so events reach the
  browser as they are produced.
- `src/app/api/auth/login` calls the dev-only `/auth/dev-login` (`customer_id` or `null` for a guest) and sets
  the cookie; `src/app/api/auth/logout` deletes it. This console therefore needs a backend running with
  `APP_ENV=dev`: with any other value the backend has no dev routes and nothing issues tokens yet (a real login
  would replace this handler).
- Pages read the session on the server (`src/lib/server.ts`). Pages that need a customer redirect to
  `/?next=<return url>`; after choosing an identity the picker sends you back. The return URL goes through
  `safeNext` (`src/lib/safe-next.ts`): only a path of this site is followed, anything else becomes `/chat`.
- The current thread id lives in the URL (`/chat?thread=…`) and in `sessionStorage` per identity; both are dropped
  by "Đổi khách". `GET /chat/threads/{id}` restores messages and a pending confirmation card on reload.
  `?prefill=…` pre-fills the composer (used by "Đổi lịch" / "Huỷ lịch" on the detail page).

## Stream hook

`src/lib/sse.ts` holds the hand-written event types from `../docs/api.md` and `streamEvents()`: `fetch` (POST) +
`ReadableStream` + `eventsource-parser`, yielding typed events (`EventSource` cannot POST).
`src/hooks/use-chat-stream.ts` wraps it:

- `send(text)` → `POST /api/chat/stream`; `decide("approve" | "reject", message?)` →
  `POST /api/chat/threads/{id}/decision`.
- It keeps `messages`, the pending confirmation `actions`, the running turn (`guard`, `tools`, `evaluators`, final
  usage/cost/`run_id`), `busy` and `error`.
- The backend never streams drafts: `token` events arrive as a burst once the answer is final, while tool, guard
  and evaluator events are live. The UI therefore shows a "đang xử lý…" bubble with live chips until the first token,
  then renders tokens progressively and replaces the text with `final.answer`.
- A 401 sends you back to `/`; `409 NO_PENDING_CONFIRMATION` and other errors are shown inline.

## API types

Types for the JSON endpoints are generated from the backend's OpenAPI document into `src/lib/api/` with
`@hey-api/openapi-ts` (types only). With the backend running:

```bash
npm run api:gen                                   # reads http://localhost:8000/openapi.json
OPENAPI_URL=http://host:8000/openapi.json npm run api:gen
```

## Brand assets

`public/brand/`: `logo-luxberry.png` (full resolution), `logo-luxberry-480.png` (header), `bg-email-confirmation.png`
(home / identity picker) and `bg-appointment-detail.png` (appointment pages).
