"use client";

import { cn } from "@/lib/utils";
import type { PhotoView } from "@/lib/skin/views";

/** Lớp khoanh: các loại tổn thương mụn (theo nhóm của QĐ 75/QĐ-BYT), sẹo, và vết thâm. `acne` = mô hình cũ một lớp. */
export type Layer = "comedo" | "inflamed" | "nodule" | "scar" | "acne" | "red" | "dark";
export const SPOT_LAYERS: Layer[] = ["comedo", "inflamed", "nodule", "scar"];

/** Màu và kiểu nét của từng lớp — khác cả màu lẫn hình (vòng tròn / nét dày / nét đứt / viền mảng) để không chỉ dựa vào màu. */
export const LAYER: Record<Layer, { label: string; color: string }> = {
  comedo: { label: "Nhân mụn", color: "#6741d9" },
  inflamed: { label: "Mụn viêm", color: "#d6336c" },
  nodule: { label: "Nang / cục", color: "#a61e4d" },
  scar: { label: "Sẹo", color: "#495057" },
  acne: { label: "Mụn", color: "#d6336c" },
  red: { label: "Thâm đỏ", color: "#e8590c" },
  dark: { label: "Thâm đen", color: "#8a5a3b" },
};

const KIND_LAYER: Record<string, Layer> = {
  closed_comedo: "comedo", open_comedo: "comedo", papule: "inflamed", pustule: "inflamed", nodule: "nodule",
  atrophic_scar: "scar", hypertrophic_scar: "scar",
};

/** Lớp của một tổn thương theo tên loại mô hình trả về (không có loại = mô hình cũ một lớp). */
export const layerOf = (kind?: string): Layer => (kind && KIND_LAYER[kind]) || "acne";

/** Ảnh kèm khoanh vùng: vòng tròn quanh từng tổn thương (màu theo loại), viền quanh vùng thâm đỏ / thâm đen. Toạ độ chuẩn
 *  hoá theo ảnh. Khung luôn đúng tỉ lệ ảnh (để khoanh trùng chỗ): rộng tối đa 100 %, cao tối đa `maxHeight`. */
export function MarkedPhoto({ src, view, show, alt, maxHeight = "min(70vh, 34rem)", className }: {
  src: string | null;
  view: PhotoView;
  show: Partial<Record<Layer, boolean>>;
  alt: string;
  maxHeight?: string;
  className?: string;
}) {
  const [w, h] = view.size ?? [1000, 1000];
  const unit = Math.max(w, h) / 900;
  return (
    <div
      className={cn("relative mx-auto overflow-hidden bg-blush", className)}
      style={{ aspectRatio: `${w} / ${h}`, width: `min(100%, calc(${maxHeight} * ${w / h}))` }}
    >
      {src && (
        // eslint-disable-next-line @next/next/no-img-element -- ảnh riêng tư của khách (data URL hoặc proxy có xác thực)
        <img src={src} alt={alt} className="absolute inset-0 size-full object-cover" />
      )}
      <svg viewBox={`0 0 ${w} ${h}`} className="absolute inset-0 size-full" aria-hidden>
        {view.marks.map((m, i) =>
          show[m.kind] ? (
            <polygon
              key={`m${i}`}
              points={m.outline.map(([x, y]) => `${x * w},${y * h}`).join(" ")}
              fill={LAYER[m.kind].color}
              fillOpacity={0.14}
              stroke={LAYER[m.kind].color}
              strokeWidth={2.6 * unit}
              strokeLinejoin="round"
              strokeDasharray={m.kind === "dark" ? `${6 * unit} ${4 * unit}` : undefined}
            />
          ) : null,
        )}
        {view.detections.map((d, i) => {
          const layer = layerOf(d.kind);
          if (!show[layer]) return null;
          const [x1, y1, x2, y2] = d.box;
          const cx = ((x1 + x2) / 2) * w, cy = ((y1 + y2) / 2) * h;
          const r = Math.max((x2 - x1) * w, (y2 - y1) * h) / 2 + 6 * unit;
          const stroke = (layer === "nodule" ? 4 : 2.4) * unit;
          return (
            <g key={`a${i}`}>
              <circle cx={cx} cy={cy} r={r} fill="none" stroke="#fff" strokeOpacity={0.9} strokeWidth={stroke + 2.6 * unit} />
              <circle
                cx={cx}
                cy={cy}
                r={r}
                fill="none"
                stroke={LAYER[layer].color}
                strokeWidth={stroke}
                strokeDasharray={layer === "scar" ? `${5 * unit} ${3.5 * unit}` : undefined}
              />
            </g>
          );
        })}
      </svg>
    </div>
  );
}
