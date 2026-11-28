import "server-only";
import { cache } from "react";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import type {
  AppointmentDetail,
  AppointmentSummary,
  DemoCustomer,
  MeResponse,
} from "@/lib/api";
import { API_PREFIX, BACKEND_URL, TOKEN_COOKIE } from "@/lib/constants";

export type ApiError = { code: string; message: string };
export type ApiResult<T> =
  | { ok: true; data: T }
  | { ok: false; status: number; error: ApiError };

/** Server-side call to the backend with the session JWT (never runs in the browser). */
async function backend<T>(path: string): Promise<ApiResult<T>> {
  const token = (await cookies()).get(TOKEN_COOKIE)?.value;
  try {
    const res = await fetch(`${BACKEND_URL}${API_PREFIX}${path}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      cache: "no-store",
    });
    if (res.ok) return { ok: true, data: (await res.json()) as T };
    const error = (await res.json().catch(() => null)) as ApiError | null;
    return {
      ok: false,
      status: res.status,
      error: error ?? { code: "ERROR", message: "Có lỗi xảy ra, bạn thử lại nhé." },
    };
  } catch {
    return {
      ok: false,
      status: 503,
      error: {
        code: "BACKEND_UNREACHABLE",
        message: "Không kết nối được tới máy chủ tư vấn. Bạn thử lại sau ít phút nhé.",
      },
    };
  }
}

export const getMe = cache(async (): Promise<MeResponse | null> => {
  const token = (await cookies()).get(TOKEN_COOKIE)?.value;
  if (!token) return null;
  const res = await backend<MeResponse>("/auth/me");
  return res.ok ? res.data : null;
});

/** Page guard: sends visitors without a session to the identity picker, keeping a return URL. */
export async function requireMe(returnTo: string): Promise<MeResponse> {
  const me = await getMe();
  if (!me) redirect(`/?next=${encodeURIComponent(returnTo)}`);
  return me;
}

export const getDemoCustomers = () => backend<DemoCustomer[]>("/auth/demo-customers");
export const getAppointments = () => backend<AppointmentSummary[]>("/appointments");
export const getAppointment = (id: string) =>
  backend<AppointmentDetail>(`/appointments/${encodeURIComponent(id)}`);

export const getSkinAnalysis = (id: string) =>
  backend<import("@/lib/skin/types").SkinAnalysis>(`/skin/analyses/${encodeURIComponent(id)}`);
export const getSkinJourney = () => backend<import("@/lib/skin/types").Journey>("/skin/analyses");
