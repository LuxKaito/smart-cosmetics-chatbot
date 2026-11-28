import { cookies } from "next/headers";
import { API_PREFIX, BACKEND_URL, TOKEN_COOKIE } from "@/lib/constants";

// The browser only ever talks to this handler; it adds the JWT from the httpOnly
// cookie and forwards the request to FastAPI. SSE bodies are passed through as-is.
export const dynamic = "force-dynamic";

type Ctx = { params: Promise<{ path: string[] }> };

async function proxy(req: Request, ctx: Ctx): Promise<Response> {
  const { path } = await ctx.params;
  const url = new URL(req.url);
  const target = `${BACKEND_URL}${API_PREFIX}/${path.map(encodeURIComponent).join("/")}${url.search}`;

  const headers = new Headers();
  const contentType = req.headers.get("content-type");
  if (contentType) headers.set("content-type", contentType);
  headers.set("accept", req.headers.get("accept") ?? "application/json");
  const token = (await cookies()).get(TOKEN_COOKIE)?.value;
  if (token) headers.set("authorization", `Bearer ${token}`);

  let upstream: Response;
  try {
    upstream = await fetch(target, {
      method: req.method,
      headers,
      // arrayBuffer: chuyển nguyên byte (ảnh, JSON lớn) — không giải mã như văn bản
      body: req.method === "GET" || req.method === "HEAD" ? undefined : await req.arrayBuffer(),
      signal: req.signal,
      cache: "no-store",
    });
  } catch {
    return Response.json(
      {
        code: "BACKEND_UNREACHABLE",
        message: "Không kết nối được tới máy chủ tư vấn. Bạn thử lại sau ít phút nhé.",
      },
      { status: 503 },
    );
  }

  const upstreamType = upstream.headers.get("content-type") ?? "application/json";
  const out = new Headers({ "content-type": upstreamType });
  if (upstreamType.startsWith("text/event-stream")) {
    out.set("cache-control", "no-cache, no-transform");
    out.set("x-accel-buffering", "no");
    out.set("connection", "keep-alive");
  }
  const cacheControl = upstream.headers.get("cache-control");
  if (cacheControl && !out.has("cache-control")) out.set("cache-control", cacheControl);
  // Return the upstream ReadableStream untouched so events arrive incrementally.
  return new Response(upstream.status === 204 ? null : upstream.body, { status: upstream.status, headers: out });
}

export const GET = proxy;
export const POST = proxy;
export const DELETE = proxy;
