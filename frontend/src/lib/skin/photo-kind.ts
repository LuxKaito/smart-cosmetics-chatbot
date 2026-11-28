// Xếp loại một ảnh da ngay trên trình duyệt, cùng luật với máy chủ: góc quay như backend/src/chatbot/skin/analysis.py,
// "có phải ảnh da không" như skin_coverage trong backend/src/chatbot/skin/quality.py. Máy chủ vẫn kiểm tra lại.

/** `product`: ảnh chụp sản phẩm (máy chủ phân loại) -> tìm sản phẩm, không phân tích da. */
export type PhotoKind = "front" | "left" | "right" | "closeup" | "product" | "not_skin" | "many_faces" | "unreadable";

/** Giới hạn góc đầu của phép đo theo vùng mặt (quality.MAX_YAW / MAX_PITCH, SIDE_MAX_YAW / SIDE_MAX_PITCH): vượt quá thì ảnh
 *  được phân tích như ảnh cận da (không gửi điểm mốc) thay vì bị từ chối. */
const FRONT_MAX_YAW = 18;
const FRONT_MAX_PITCH = 20;
const SIDE_MAX_YAW = 130;
const SIDE_MAX_PITCH = 25;
/** Tỉ lệ điểm ảnh màu da và mảng da liền lớn nhất, đo trên ảnh thu nhỏ còn THUMB px (quality.MIN_SKIN_RATIO / MIN_SKIN_BLOB). */
const MIN_SKIN_RATIO = 0.25;
const MIN_SKIN_BLOB = 0.15;
export const THUMB = 256;

export const USABLE: ReadonlySet<PhotoKind> = new Set(["front", "left", "right", "closeup"]);

/** Ảnh có đúng một khuôn mặt: góc chụp theo yaw (yaw > 0 = quay sang trái của chính người trong ảnh) và pitch (cúi / ngửa). */
export function kindOfFace(yaw: number, pitch = 0): "front" | "left" | "right" | "closeup" {
  const a = Math.abs(yaw);
  if (a <= FRONT_MAX_YAW) return Math.abs(pitch) <= FRONT_MAX_PITCH ? "front" : "closeup";
  if (a > SIDE_MAX_YAW || Math.abs(pitch) > SIDE_MAX_PITCH) return "closeup";
  return yaw > 0 ? "left" : "right";
}

/** Khuôn mặt nằm trọn trong ảnh (cho lệch 5 % ở mép). Bị khung hình cắt mất một phần thì ảnh được phân tích như ảnh cận da. */
export const faceInFrame = (points: { x: number; y: number }[]) =>
  points.every((p) => p.x >= -0.05 && p.x <= 1.05 && p.y >= -0.05 && p.y <= 1.05);

/** Điểm ảnh màu da theo khung YCrCb (Chai & Ngan 1999; Cr từ 130 để nhận cả da dưới ánh sáng ngả vàng / xanh), bỏ đốm lẻ bằng phép mở với phần tử chữ thập 3x3 như
 *  scipy.ndimage.binary_opening; trả tỉ lệ da và tỉ lệ của mảng da liền (4 lân cận) lớn nhất. `rgba`: ảnh đã thu nhỏ. */
export function skinCoverage(rgba: ArrayLike<number>, width: number, height: number): { ratio: number; blob: number } {
  const n = width * height;
  const skin = new Uint8Array(n);
  for (let i = 0; i < n; i++) {
    const r = rgba[i * 4], g = rgba[i * 4 + 1], b = rgba[i * 4 + 2];
    const y = 0.299 * r + 0.587 * g + 0.114 * b;
    const cb = 128 - 0.168736 * r - 0.331264 * g + 0.5 * b;
    const cr = 128 + 0.5 * r - 0.418688 * g - 0.081312 * b;
    skin[i] = cr >= 130 && cr <= 175 && cb >= 80 && cb <= 125 && y >= 40 && y <= 245 ? 1 : 0;
  }
  const at = (m: Uint8Array, x: number, y: number) => (x >= 0 && y >= 0 && x < width && y < height ? m[y * width + x] : 0);
  const eroded = new Uint8Array(n);
  for (let y = 0; y < height; y++)
    for (let x = 0; x < width; x++)
      eroded[y * width + x] = at(skin, x, y) & at(skin, x - 1, y) & at(skin, x + 1, y) & at(skin, x, y - 1) & at(skin, x, y + 1);
  const mask = new Uint8Array(n);
  let count = 0;
  for (let y = 0; y < height; y++)
    for (let x = 0; x < width; x++) {
      const v = at(eroded, x, y) | at(eroded, x - 1, y) | at(eroded, x + 1, y) | at(eroded, x, y - 1) | at(eroded, x, y + 1);
      mask[y * width + x] = v;
      count += v;
    }
  let biggest = 0;
  const stack: number[] = [];
  for (let start = 0; start < n; start++) {
    if (!mask[start]) continue;
    mask[start] = 0;
    stack.push(start);
    let size = 0;
    while (stack.length) {
      const i = stack.pop()!;
      size++;
      const x = i % width;
      for (const j of [x > 0 ? i - 1 : -1, x < width - 1 ? i + 1 : -1, i - width, i + width]) {
        if (j >= 0 && j < n && mask[j]) {
          mask[j] = 0;
          stack.push(j);
        }
      }
    }
    biggest = Math.max(biggest, size);
  }
  return { ratio: count / n, blob: biggest / n };
}

export const looksLikeSkin = ({ ratio, blob }: { ratio: number; blob: number }) => ratio >= MIN_SKIN_RATIO && blob >= MIN_SKIN_BLOB;
