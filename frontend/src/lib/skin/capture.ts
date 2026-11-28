"use client";

// Chuẩn bị ảnh + kiểm tra nhanh phía trình duyệt (cùng ngưỡng với backend/src/chatbot/skin/quality.py).
import type { NormalizedLandmark } from "@mediapipe/tasks-vision";

// Không thu nhỏ quá tay: ảnh mất chi tiết (mờ đi) làm mô hình mụn bỏ sót mạnh — ở cỡ mặt ~400 px, làm mịn nhẹ đã giảm tỉ lệ
// bắt được nốt từ 63 % xuống 35 % (ml/skin/runs/acne_resolution*.json). 3000 px cạnh dài: ảnh gửi đi ~1-2 MB.
const MAX_SIDE = 3000;
const MIN_FACE_RATIO = 0.35;

export type Issue = "no_face" | "many_faces" | "too_small" | "off_center" | "not_frontal" | "too_dark" | "too_bright";

export const ISSUE_TEXT: Record<Issue, string> = {
  no_face: "Chưa thấy khuôn mặt — đưa mặt vào giữa khung",
  many_faces: "Chỉ để một khuôn mặt trong khung",
  too_small: "Lại gần hơn để mặt lấp đầy khung",
  off_center: "Đưa mặt vào giữa khung",
  not_frontal: "Nhìn thẳng vào camera, giữ đầu thẳng",
  too_dark: "Hơi tối — ra chỗ có ánh sáng tự nhiên",
  too_bright: "Bị chói — tránh đèn chiếu thẳng vào mặt",
};

/** Một khung hình đã lấy: ảnh (chưa lật gương) + 478 điểm mặt. */
export type Captured = { canvas: HTMLCanvasElement; landmarks: number[][] };

export type FrameCheck = { landmarks: number[][] | null; issues: Issue[] };

/** Vẽ ảnh / khung video ra canvas đúng chiều (trình duyệt đã xoay theo EXIF), thu nhỏ nếu cạnh dài quá `maxSide`, không lật gương. */
export function toCanvas(source: CanvasImageSource, width: number, height: number, maxSide = MAX_SIDE): HTMLCanvasElement {
  const scale = Math.min(1, maxSide / Math.max(width, height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  canvas.getContext("2d")!.drawImage(source, 0, 0, canvas.width, canvas.height);
  return canvas;
}

/** JPEG mã hoá lại từ canvas: không còn EXIF / GPS của ảnh gốc. */
export const toJpeg = (canvas: HTMLCanvasElement) => canvas.toDataURL("image/jpeg", 0.92);

export async function loadFile(file: File): Promise<HTMLCanvasElement> {
  try {
    const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
    const canvas = toCanvas(bitmap, bitmap.width, bitmap.height);
    bitmap.close();
    return canvas;
  } catch {
    // Safari cũ không nhận tham số của createImageBitmap: đọc qua thẻ <img> (trình duyệt tự xoay theo EXIF).
    const url = URL.createObjectURL(file);
    try {
      const img = new Image();
      img.src = url;
      await img.decode();
      return toCanvas(img, img.naturalWidth, img.naturalHeight);
    } finally {
      URL.revokeObjectURL(url);
    }
  }
}

function brightness(ctx: CanvasRenderingContext2D, pts: NormalizedLandmark[], w: number, h: number): number {
  // Vùng giữa mặt (giữa hai gò má, từ trán xuống cằm) — đủ đại diện cho độ sáng da
  const x1 = pts[234].x * w, x2 = pts[454].x * w, y1 = pts[10].y * h, y2 = pts[152].y * h;
  const sx = Math.max(0, Math.round(x1 + (x2 - x1) * 0.25)), sy = Math.max(0, Math.round(y1 + (y2 - y1) * 0.2));
  const sw = Math.max(1, Math.round((x2 - x1) * 0.5)), sh = Math.max(1, Math.round((y2 - y1) * 0.6));
  const { data } = ctx.getImageData(sx, sy, sw, sh);
  let sum = 0;
  for (let i = 0; i < data.length; i += 16) sum += 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2];
  return sum / (data.length / 16);
}

export function evaluate(faces: NormalizedLandmark[][], canvas: HTMLCanvasElement | null): FrameCheck {
  if (faces.length === 0) return { landmarks: null, issues: ["no_face"] };
  if (faces.length > 1) return { landmarks: null, issues: ["many_faces"] };
  const pts = faces[0];
  const issues: Issue[] = [];
  const width = pts[454].x - pts[234].x;
  if (width < MIN_FACE_RATIO) issues.push("too_small");
  const cx = (pts[454].x + pts[234].x) / 2, cy = (pts[10].y + pts[152].y) / 2;
  if (Math.abs(cx - 0.5) > 0.15 || Math.abs(cy - 0.5) > 0.18) issues.push("off_center");
  const yaw = ((pts[1].x - pts[234].x) / Math.max(width, 1e-6) - 0.5) * 180;
  const pitch = ((pts[1].y - pts[168].y) / Math.max(pts[152].y - pts[168].y, 1e-6) - 0.38) * 180;
  if (Math.abs(yaw) > 15 || Math.abs(pitch) > 18) issues.push("not_frontal");
  if (canvas) {
    const b = brightness(canvas.getContext("2d", { willReadFrequently: true })!, pts, canvas.width, canvas.height);
    if (b < 75) issues.push("too_dark");
    else if (b > 205) issues.push("too_bright");
  }
  return { landmarks: pts.map((p) => [p.x, p.y, p.z]), issues };
}
