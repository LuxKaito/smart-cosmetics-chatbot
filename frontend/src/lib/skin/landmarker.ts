"use client";

// MediaPipe Face Landmarker chạy ngay trên trình duyệt: ảnh / video KHÔNG rời máy ở bước này.
// Runtime wasm và model được phục vụ từ chính web này (public/mediapipe, public/models) — xem scripts/copy-mediapipe.mjs.
import type { FaceLandmarker } from "@mediapipe/tasks-vision";

type Mode = "IMAGE" | "VIDEO";
const cache: Partial<Record<Mode, Promise<FaceLandmarker>>> = {};

/** Lỗi có mã ngắn để hiện cho khách chụp màn hình gửi lại (điện thoại không mở được bảng điều khiển). */
export class LandmarkerError extends Error {
  constructor(public code: "LOAD_TIMEOUT" | "LOAD_FAILED", cause?: unknown) {
    super(code, { cause });
  }
}

const LOAD_TIMEOUT_MS = 45_000; // wasm ~10 MB + model ~4 MB qua mạng di động

function withTimeout<T>(work: Promise<T>, ms: number): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const timer = setTimeout(() => reject(new LandmarkerError("LOAD_TIMEOUT")), ms);
    work.then(
      (v) => { clearTimeout(timer); resolve(v); },
      (e) => { clearTimeout(timer); reject(e); },
    );
  });
}

async function create(mode: Mode, cpuOnly = false): Promise<FaceLandmarker> {
  const { FaceLandmarker, FilesetResolver } = await import("@mediapipe/tasks-vision");
  const fileset = await FilesetResolver.forVisionTasks("/mediapipe");
  const options = (delegate: "GPU" | "CPU") => ({
    baseOptions: { modelAssetPath: "/models/face_landmarker.task", delegate },
    runningMode: mode,
    numFaces: 2, // phát hiện được "có hơn một khuôn mặt" để nhắc khách
  });
  // Ảnh tĩnh: luôn chạy CPU. Một ảnh chỉ mất vài trăm mili giây, còn GPU (WebGL) trên Safari iOS có máy khởi tạo xong rồi
  // treo ở lần detect đầu tiên mà không báo lỗi. Video (quét trực tiếp) mới cần GPU, lỗi thì lùi về CPU.
  if (mode === "IMAGE" || cpuOnly) return FaceLandmarker.createFromOptions(fileset, options("CPU"));
  try {
    return await FaceLandmarker.createFromOptions(fileset, options("GPU"));
  } catch {
    return FaceLandmarker.createFromOptions(fileset, options("CPU"));
  }
}

export function getLandmarker(mode: Mode): Promise<FaceLandmarker> {
  cache[mode] ??= withTimeout(create(mode), LOAD_TIMEOUT_MS).catch((err) => {
    delete cache[mode];
    throw err instanceof LandmarkerError ? err : new LandmarkerError("LOAD_FAILED", err);
  });
  return cache[mode]!;
}

/** Bộ nhận diện cho video chạy hẳn trên CPU — dùng khi bản GPU khởi tạo được nhưng không nhận ra khuôn mặt nào
 *  (đã gặp trên một số máy iOS: WebGL chạy nhưng trả kết quả rỗng). Thay luôn bản đang lưu để các lần sau dùng CPU. */
export function getCpuVideoLandmarker(): Promise<FaceLandmarker> {
  cache.VIDEO = withTimeout(create("VIDEO", true), LOAD_TIMEOUT_MS).catch((err) => {
    delete cache.VIDEO;
    throw err instanceof LandmarkerError ? err : new LandmarkerError("LOAD_FAILED", err);
  });
  return cache.VIDEO;
}
