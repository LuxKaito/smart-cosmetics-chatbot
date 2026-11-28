"use client";

// Chuẩn bị ảnh khách chọn trong khung chat trước khi gửi: đọc ảnh, tìm khuôn mặt, xếp loại góc chụp, nhận ra ảnh sản phẩm.
import { photoKind } from "@/lib/vision";
import { loadFile, toCanvas, toJpeg } from "./capture";
import { getLandmarker } from "./landmarker";
import { faceInFrame, kindOfFace, looksLikeSkin, skinCoverage, THUMB, USABLE, type PhotoKind } from "./photo-kind";
import { headPose } from "./scan";
import type { PhotoPayload } from "./api";

export type PreparedPhoto = {
  id: string;
  kind: PhotoKind;
  /** JPEG vẽ lại từ canvas (đúng chiều, không còn EXIF / GPS). Rỗng khi không đọc được ảnh. */
  preview: string;
  /** 478 điểm mốc khi ảnh có khuôn mặt; null với ảnh cận da. */
  landmarks: number[][] | null;
};

export const KIND_LABEL: Record<PhotoKind, string> = {
  front: "Nhìn thẳng",
  left: "Nghiêng trái",
  right: "Nghiêng phải",
  closeup: "Cận da",
  product: "Sản phẩm",
  not_skin: "Không liên quan",
  many_faces: "Nhiều người",
  unreadable: "Lỗi ảnh",
};

/** Vì sao một ảnh không dùng được — nói theo giọng tư vấn viên của cửa hàng. */
const KIND_PROBLEM: Partial<Record<PhotoKind, string>> = {
  not_skin: "chưa thấy vùng da mặt nào, có vẻ không liên quan tới làn da",
  many_faces: "có nhiều khuôn mặt nên mình chưa biết nên xem da của ai",
  unreadable: "mình không mở được",
};

function coverage(canvas: HTMLCanvasElement) {
  const scale = Math.min(1, THUMB / Math.max(canvas.width, canvas.height));
  const w = Math.max(1, Math.round(canvas.width * scale)), h = Math.max(1, Math.round(canvas.height * scale));
  const thumb = document.createElement("canvas");
  thumb.width = w;
  thumb.height = h;
  const ctx = thumb.getContext("2d", { willReadFrequently: true })!;
  ctx.drawImage(canvas, 0, 0, w, h);
  return skinCoverage(ctx.getImageData(0, 0, w, h).data, w, h);
}

/** Ảnh sản phẩm chỉ cần nhỏ: mô hình so ảnh nhìn ở 224 px. */
const PRODUCT_SIDE = 800;

/** Máy chủ xếp MỌI ảnh là ảnh sản phẩm hay ảnh da (bao bì hay in hình người, và MediaPipe đôi khi thấy "mặt" trên hũ kem).
 *  Ảnh da: một khuôn mặt dùng được -> thẳng / nghiêng (kèm điểm mốc); còn lại -> cận da nếu đủ vùng da, không thì "không liên
 *  quan". Máy chủ không trả lời thì coi là ảnh da (máy chủ kiểm tra lại khi phân tích). */
export async function preparePhoto(file: File): Promise<PreparedPhoto> {
  const id = crypto.randomUUID();
  let canvas: HTMLCanvasElement;
  try {
    canvas = await loadFile(file);
  } catch {
    return { id, kind: "unreadable", preview: "", landmarks: null };
  }
  const small = toJpeg(toCanvas(canvas, canvas.width, canvas.height, PRODUCT_SIDE));
  const kindAsked = photoKind(small).catch(() => "skin" as const);
  let faces: { x: number; y: number; z: number }[][] = [];
  try {
    faces = (await getLandmarker("IMAGE")).detect(canvas).faceLandmarks;
  } catch {
    faces = [];
  }
  if ((await kindAsked) === "product") return { id, kind: "product", preview: small, landmarks: null };
  const preview = toJpeg(canvas);
  if (faces.length > 1) return { id, kind: "many_faces", preview, landmarks: null };
  if (faces.length === 1) {
    const { yaw, pitch } = headPose(faces[0]);
    const kind = faceInFrame(faces[0]) ? kindOfFace(yaw, pitch) : "closeup";
    if (kind !== "closeup") return { id, kind, preview, landmarks: faces[0].map((p) => [p.x, p.y, p.z]) };
  }
  return { id, kind: looksLikeSkin(coverage(canvas)) ? "closeup" : "not_skin", preview, landmarks: null };
}

/** Ảnh nào được gửi đi và câu báo cho từng ảnh bị bỏ qua (đánh số theo thứ tự khách thấy). */
export function splitPhotos(photos: PreparedPhoto[]): { usable: { photo: PreparedPhoto; number: number }[]; skipped: string[] } {
  const usable: { photo: PreparedPhoto; number: number }[] = [];
  const skipped: string[] = [];
  photos.forEach((photo, i) => {
    if (photo.kind === "product") return;                       // ảnh sản phẩm đi sang thẻ tìm sản phẩm
    if (!USABLE.has(photo.kind)) skipped.push(`Ảnh ${i + 1} ${KIND_PROBLEM[photo.kind]} nên mình bỏ qua ảnh này.`);
    else usable.push({ photo, number: i + 1 });
  });
  return { usable, skipped };
}

export const toPayload = (photos: PreparedPhoto[]): PhotoPayload[] => photos.map((p) => ({ image: p.preview, landmarks: p.landmarks }));
