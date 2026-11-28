import { cookies } from "next/headers";
import type { TokenResponse } from "@/lib/api";
import {
  API_PREFIX,
  BACKEND_URL,
  TOKEN_COOKIE,
  TOKEN_MAX_AGE,
} from "@/lib/constants";

export const dynamic = "force-dynamic";

/** Dev login: exchanges a customer id (or null for a guest) for a JWT kept in an httpOnly cookie. */
export async function POST(req: Request) {
  const body = (await req.json().catch(() => ({}))) as { customer_id?: string | null };
  const customerId = body.customer_id?.trim() || null;

  let upstream: Response;
  try {
    upstream = await fetch(`${BACKEND_URL}${API_PREFIX}/auth/dev-login`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ customer_id: customerId }),
      cache: "no-store",
    });
  } catch {
    return Response.json(
      { code: "BACKEND_UNREACHABLE", message: "Không kết nối được tới máy chủ tư vấn." },
      { status: 503 },
    );
  }
  if (!upstream.ok) {
    return new Response(upstream.body, {
      status: upstream.status,
      headers: { "content-type": "application/json" },
    });
  }
  const data = (await upstream.json()) as TokenResponse;
  const jar = await cookies();
  const previous = jar.get(TOKEN_COOKIE)?.value;
  if (customerId && previous) {
    // Vừa đăng nhập từ phiên khách vãng lai: chuyển các lần phân tích da đã làm sang tài khoản. Token cũ không phải của
    // khách vãng lai thì máy chủ trả 422 và không có gì thay đổi; lỗi ở bước này không được chặn việc đăng nhập.
    await fetch(`${BACKEND_URL}${API_PREFIX}/skin/analyses/claim`, {
      method: "POST",
      headers: { "content-type": "application/json", Authorization: `Bearer ${data.access_token}` },
      body: JSON.stringify({ guest_token: previous }),
      cache: "no-store",
    }).catch(() => null);
  }
  jar.set(TOKEN_COOKIE, data.access_token, {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production" && process.env.COOKIE_SECURE === "true",
    path: "/",
    maxAge: TOKEN_MAX_AGE,
  });
  return Response.json({ customer: data.customer });
}
