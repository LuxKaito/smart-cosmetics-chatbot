// Gom kết quả theo TỪNG ảnh đã lưu (ảnh thẳng, ảnh nghiêng, ảnh cận) để vẽ khoanh vùng trên đúng ảnh đó.
import type { Detection, Mark, Regions, SkinAnalysis } from "./types";

export type PhotoView = {
  /** Tên ảnh đã lưu: front, left, right, close-1… */
  name: string;
  label: string;
  detections: Detection[];
  /** Vết thâm đỏ / thâm đen. */
  marks: Mark[];
  regions: Regions;
  /** Kích thước ảnh gốc (px) để vẽ khung đúng tỉ lệ; null khi không biết. */
  size: [number, number] | null;
};

const LABEL: Record<string, string> = { front: "Nhìn thẳng", left: "Nghiêng trái", right: "Nghiêng phải" };

export const photoLabel = (name: string) => LABEL[name] ?? (name.startsWith("close-") ? "Cận da" : name);

function measured(a: SkinAnalysis, name: string): Pick<PhotoView, "detections" | "regions" | "size"> {
  if (name === "front") {
    const w = Number(a.quality.width), h = Number(a.quality.height);
    return { detections: a.detections, regions: a.regions, size: w && h ? [w, h] : null };
  }
  if (name === "left" || name === "right") {
    const side = a.measures?.sides?.[name];
    return { detections: side?.detections ?? [], regions: side?.regions ?? {}, size: side?.image_size ?? null };
  }
  const close = a.measures?.closeups?.[Number(name.slice("close-".length)) - 1];
  return { detections: close?.detections ?? [], regions: {}, size: close?.image_size ?? null };
}

export const photoViews = (a: SkinAnalysis): PhotoView[] =>
  a.photos.map((name) => ({ name, label: photoLabel(name), ...measured(a, name), marks: a.measures?.marks?.[name] ?? [] }));

/** Lần phân tích có đo vết thâm không (các lần trước khi có phép đo này thì không: đừng hiện "0" như thể đã đo). */
export const marksMeasured = (a: SkinAnalysis) => a.measures?.marks !== undefined;

const SCARS = new Set(["atrophic_scar", "hypertrophic_scar"]);

/** Tổng số nốt mụn / vết sẹo / vùng thâm đỏ / vùng thâm đen đã khoanh trên mọi ảnh; sẹo không tính là nốt mụn. */
export function markTotals(views: PhotoView[]) {
  const count = (kind: Mark["kind"]) => views.reduce((n, v) => n + v.marks.filter((m) => m.kind === kind).length, 0);
  const scars = views.reduce((n, v) => n + v.detections.filter((d) => d.kind && SCARS.has(d.kind)).length, 0);
  return { acne: views.reduce((n, v) => n + v.detections.length, 0) - scars, scars, red: count("red"), dark: count("dark") };
}

/** Ảnh đã lưu của một lần phân tích, qua proxy có xác thực. */
export const photoUrl = (analysisId: string, name: string) =>
  `/api/skin/analyses/${encodeURIComponent(analysisId)}/photo?pose=${encodeURIComponent(name)}`;
