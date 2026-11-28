"use client";

// Gọi /api/v1/vision qua proxy của Next.js: phân loại ảnh sản phẩm / ảnh da, tìm sản phẩm của cửa hàng từ ảnh.
import type { ProductCard } from "./sse";

export type ProductMatch = ProductCard & { score: number };

/** `matches`: sản phẩm giống ảnh nhất để khách tự chọn; `category`: nhóm sản phẩm (công dụng) đoán từ các sản phẩm đó. */
export type ProductSearch = { category: string | null; matches: ProductMatch[] };

export class VisionError extends Error {
  constructor(public code: string, message: string) {
    super(message);
  }
}

async function post<T>(path: string, image: string): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api/vision${path}`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ image }),
      cache: "no-store",
    });
  } catch {
    throw new VisionError("NETWORK", "Mất kết nối. Kiểm tra mạng rồi thử lại.");
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new VisionError(body?.code ?? "ERROR", body?.message ?? "Chưa xem được ảnh này, bạn thử lại nhé.");
  return body as T;
}

export const photoKind = (image: string) => post<{ kind: "product" | "skin" }>("/kind", image).then((r) => r.kind);

export const searchProducts = (image: string) => post<ProductSearch>("/products", image);
