"use client";

import { useSyncExternalStore } from "react";
import { readPreview } from "./api";
import { photoUrl } from "./views";

const noop = () => () => {};

/** Giá trị chỉ có ở trình duyệt (sessionStorage): server render trả `fallback`, client đọc giá trị thật. */
function useClientValue<T>(read: () => T, fallback: T): T {
  return useSyncExternalStore(noop, read, () => fallback);
}

/** Nguồn của ảnh ĐẦU TIÊN (`first`) trong lần phân tích: ảnh vừa chọn còn trong tab, nếu không thì ảnh đã lưu (`stored`), không
 *  có thì null (giao diện vẽ sơ đồ thay ảnh). */
function usePreview(analysisId: string, first: string | undefined, stored: boolean): string | null {
  return useClientValue(() => readPreview(analysisId) ?? (stored && first ? photoUrl(analysisId, first) : null), null);
}

/** Nguồn của mọi ảnh theo đúng thứ tự `photos`: ảnh đầu dùng `usePreview`, các ảnh sau lấy ảnh đã lưu. `stored` = máy chủ còn
 *  giữ ảnh (khách chọn lưu, hoặc đang ở bước câu hỏi). */
export function usePhotoUrls(analysisId: string, photos: string[], stored: boolean): (string | null)[] {
  const first = usePreview(analysisId, photos[0], stored);
  return photos.map((name, i) => (i === 0 ? first : stored ? photoUrl(analysisId, name) : null));
}
