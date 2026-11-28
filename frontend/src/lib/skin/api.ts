"use client";

// Gọi /api/v1/skin qua proxy của Next.js (cookie phiên -> JWT do route handler gắn vào).
import type { SkinAnalysis } from "./types";

export class SkinApiError extends Error {
  /** `photo`: vị trí (đếm từ 0) của ảnh bị máy chủ từ chối trong danh sách đã gửi. */
  constructor(public code: string, message: string, public status: number, public photo?: number) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api/skin${path}`, {
      ...init,
      headers: { "content-type": "application/json", ...(init?.headers ?? {}) },
      cache: "no-store",
    });
  } catch {
    throw new SkinApiError("NETWORK", "Mất kết nối. Kiểm tra mạng rồi thử lại.", 0);
  }
  if (res.status === 204) return undefined as T;
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    throw new SkinApiError(body?.code ?? "ERROR", body?.message ?? "Có lỗi xảy ra, bạn thử lại nhé.", res.status, body?.photo);
  }
  return body as T;
}

/** Một ảnh: có khuôn mặt (kèm 478 điểm mốc, thẳng hoặc nghiêng) hoặc ảnh cận da (`landmarks: null`). */
export type PhotoPayload = { image: string; landmarks: number[][] | null };

export type ImagePayload = {
  /** 1–3 ảnh; máy chủ tự xếp góc thẳng / trái / phải theo điểm mốc. */
  photos: PhotoPayload[];
  source: "webcam" | "upload" | "scan";
};

export const analyze = (body: ImagePayload) =>
  request<SkinAnalysis>("/analyses", { method: "POST", body: JSON.stringify(body) });

export const getAnalysis = (id: string) => request<SkinAnalysis>(`/analyses/${encodeURIComponent(id)}`);

/** `keepPhotos`: khách chọn lưu ảnh; false thì máy chủ xoá ảnh khi chốt kết quả, chỉ giữ số liệu. */
export const answer = (id: string, answers: Record<string, string>, keepPhotos: boolean) =>
  request<SkinAnalysis>(`/analyses/${encodeURIComponent(id)}/answers`, {
    method: "POST",
    body: JSON.stringify({ answers, keep_photos: keepPhotos }),
  });

/** Khách bấm "Xây dựng routine": dựng (hoặc dựng lại với ngân sách khác) routine theo kết quả đã hoàn tất. */
export const buildRoutine = (id: string, maxPrice: number | null) =>
  request<SkinAnalysis>(`/analyses/${encodeURIComponent(id)}/routine`, { method: "POST", body: JSON.stringify({ max_price: maxPrice }) });

/** Nhận xét tiến triển cho Hành trình da; `text: null` khi chưa đủ hai lần phân tích. */
export const getProgress = () => request<{ text: string | null; source: "gemini" | "template" | null }>("/analyses/progress");

export const removeAnalysis = (id: string) =>
  request<void>(`/analyses/${encodeURIComponent(id)}`, { method: "DELETE" });

/** Ảnh vừa phân tích giữ tạm trong tab để trang kết quả vẽ bản đồ da ngay, không phải tải lại từ máy chủ. */
const PREVIEW_KEY = (id: string) => `skin-preview:${id}`;
export function keepPreview(id: string, dataUrl: string) {
  try {
    sessionStorage.setItem(PREVIEW_KEY(id), dataUrl);
  } catch {
    /* quá dung lượng sessionStorage -> báo cáo vẽ bản đồ dạng sơ đồ */
  }
}
export const readPreview = (id: string) => {
  try {
    return sessionStorage.getItem(PREVIEW_KEY(id));
  } catch {
    return null;
  }
};
