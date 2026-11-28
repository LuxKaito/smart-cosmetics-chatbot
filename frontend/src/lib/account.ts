/** Email nhận thư của khách đang đăng nhập (GET/POST/DELETE /api/account/email). Phản hồi không bao giờ chứa mã xác minh. */
export type EmailState = {
  email: string | null; // đã xác minh; null = chưa có, thư lịch hẹn sẽ không được gửi
  verified_at: string | null;
  pending_email: string | null; // đang chờ nhập mã
  expires_in: number; // giây còn lại của mã
  resend_in: number; // giây phải đợi trước khi xin mã mới
  delivery: "live" | "dry_run";
};

type Result = { ok: true; state: EmailState } | { ok: false; status: number; message: string };

async function call(path: string, method: "GET" | "POST" | "DELETE", body?: unknown): Promise<Result> {
  try {
    const res = await fetch(`/api/account/${path}`, {
      method,
      cache: "no-store",
      headers: body ? { "content-type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
    const data = await res.json().catch(() => null);
    if (res.ok && data) return { ok: true, state: data as EmailState };
    return {
      ok: false,
      status: res.status,
      message: (data && typeof data.message === "string" && data.message) || "Có lỗi xảy ra, bạn thử lại nhé.",
    };
  } catch {
    return { ok: false, status: 503, message: "Không kết nối được tới máy chủ. Bạn thử lại sau ít phút nhé." };
  }
}

export const accountEmail = {
  get: () => call("email", "GET"),
  sendCode: (email: string) => call("email", "POST", { email }),
  verify: (code: string) => call("email/verify", "POST", { code }),
  cancelPending: () => call("email/pending", "DELETE"),
  remove: () => call("email", "DELETE"),
};
