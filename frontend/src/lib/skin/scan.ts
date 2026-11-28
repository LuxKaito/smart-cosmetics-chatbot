// Logic của màn hình quét ba góc — tách khỏi giao diện để kiểm thử được bằng `node --test` (không cần trình duyệt).
// Góc đầu tính giống backend/src/chatbot/skin/regions.py (head_pose); máy chủ xếp ảnh thẳng khi |yaw| <= 18, nghiêng tới 130.
// `yaw` là số ƯỚC LƯỢNG, không phải độ thật: quay thật 10° -> ~20, 20° -> ~42, 30° -> ~67, 45° -> ~116 (đo trên mô hình mặt 3D
// chuẩn của MediaPipe).

export type Pose = "front" | "left" | "right";
export type Lm = { x: number; y: number };

const FRONT_MAX_YAW = 10; // chặt hơn máy chủ (18°) để ảnh thẳng thật sự thẳng
export const SIDE_YAW: [number, number] = [20, 120]; // quay thật ~10°–46°: máy chủ xếp là ảnh nghiêng
const SIDE_START_YAW = 5; // từ góc này vạch bên bắt đầu sáng
const MAX_PITCH = 18;
export const SIDE_MIN_FACE_HEIGHT = 0.5; // chiều cao mặt / bề rộng khung hình (máy chủ: 0,47)
/** Ảnh thẳng: bề rộng mặt >= tỉ lệ này của CẠNH NGẮN khung hình — mặt to trong khung thì nhiều điểm ảnh trên da hơn. */
export const FRONT_MIN_FACE_WIDTH = 0.5;
export const STEADY_MOVE = 0.012; // chóp mũi dịch tối đa giữa hai lần đo (theo bề rộng khung) để coi là "giữ yên"
export const HOLD_MS: Record<Pose, number> = { front: 700, left: 350, right: 350 };

/** Góc quay ngang / dọc ước lượng (độ) — cùng công thức với `head_pose` ở backend.
 *  yaw > 0: khách quay sang TRÁI của chính họ (trên khung hình chưa lật gương, chóp mũi lệch về phía phải ảnh). */
export function headPose(pts: Lm[]): { yaw: number; pitch: number } {
  const width = Math.max(pts[454].x - pts[234].x, 1e-6);
  const yaw = ((pts[1].x - pts[234].x) / width - 0.5) * 180;
  const pitch = ((pts[1].y - pts[168].y) / Math.max(pts[152].y - pts[168].y, 1e-6) - 0.38) * 180;
  return { yaw, pitch };
}

export const sideOf = (yaw: number): "left" | "right" => (yaw > 0 ? "left" : "right");

/** Khung hình này đã đúng tư thế của bước `pose` chưa (chưa xét giữ yên). */
export function poseReached(pose: Pose, yaw: number, pitch: number): boolean {
  if (Math.abs(pitch) > MAX_PITCH) return false;
  if (pose === "front") return Math.abs(yaw) <= FRONT_MAX_YAW;
  const a = Math.abs(yaw);
  return sideOf(yaw) === pose && a >= SIDE_YAW[0] && a <= SIDE_YAW[1];
}

/** 0..1: khách đã quay được bao nhiêu phần đường tới góc cần lấy — dùng để vạch sáng dần theo chuyển động. */
export function turnProgress(pose: "left" | "right", yaw: number): number {
  if (sideOf(yaw) !== pose) return 0;
  return Math.min(1, Math.max(0, (Math.abs(yaw) - SIDE_START_YAW) / (SIDE_YAW[0] - SIDE_START_YAW)));
}

/** Bước kế tiếp: thẳng trước, rồi bên nào khách quay tới trước cũng nhận, rồi bên còn lại. */
export function nextPose(done: Pose[]): Pose | "any-side" | null {
  if (!done.includes("front")) return "front";
  const left = done.includes("left"), right = done.includes("right");
  if (!left && !right) return "any-side";
  if (!left) return "left";
  if (!right) return "right";
  return null;
}

// Vòng vạch quanh khuôn mặt
export const TICKS = 60;

/** Cung của vạch thứ i (0 = đỉnh, tăng theo chiều kim đồng hồ TRÊN MÀN HÌNH). Hình hiển thị lật gương nên bên trái của khách
 *  cũng là bên trái màn hình: cung "left" nằm bên trái. */
export function arcOf(i: number): Pose {
  const deg = (i * 360) / TICKS;
  if (deg <= 60 || deg >= 300) return "front";
  return deg < 180 ? "right" : "left";
}

/** Thứ tự sáng trong một cung: cung thẳng sáng từ đỉnh toả ra hai bên, cung bên sáng từ trên xuống dưới. 0 = sáng đầu tiên. */
export function arcRank(i: number): number {
  const deg = (i * 360) / TICKS;
  const arc = arcOf(i);
  if (arc === "front") return Math.min(deg, 360 - deg) / 60;
  return arc === "right" ? (deg - 60) / 120 : (300 - deg) / 120;
}

/** Vạch i có sáng không khi cung của nó đã xong `progress` (0..1). */
export const tickLit = (i: number, progress: Record<Pose, number>) => arcRank(i) < progress[arcOf(i)] - 1e-9 || progress[arcOf(i)] >= 1;

// Độ nét
/** Phương sai của toán tử Laplace 4 lân cận trên ảnh xám `w` x `h` — cùng công thức với `laplacian_variance` ở backend.
 *  Chỉ dùng để SO SÁNH các khung hình của cùng một lần giữ yên (khung nào nét hơn), không so với một ngưỡng cố định. */
export function laplacianVariance(gray: ArrayLike<number>, w: number, h: number): number {
  if (w < 3 || h < 3) return 0;
  let sum = 0, sumSq = 0;
  const n = (w - 2) * (h - 2);
  for (let y = 1; y < h - 1; y++) {
    for (let x = 1; x < w - 1; x++) {
      const i = y * w + x;
      const lap = gray[i - w] + gray[i + w] + gray[i - 1] + gray[i + 1] - 4 * gray[i];
      sum += lap;
      sumSq += lap * lap;
    }
  }
  const mean = sum / n;
  return sumSq / n - mean * mean;
}

/** Kênh xám (0..255) từ dữ liệu RGBA của canvas. */
export function toGray(rgba: ArrayLike<number>): Float32Array {
  const out = new Float32Array(rgba.length / 4);
  for (let i = 0; i < out.length; i++) out[i] = 0.299 * rgba[4 * i] + 0.587 * rgba[4 * i + 1] + 0.114 * rgba[4 * i + 2];
  return out;
}
