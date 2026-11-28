"use client";

import { useState } from "react";
import { cn } from "@/lib/utils";
import type { SkinAnalysis } from "@/lib/skin/types";
import { marksMeasured, photoViews } from "@/lib/skin/views";
import { LAYER, layerOf, MarkedPhoto, SPOT_LAYERS, type Layer } from "./marked-photo";

/** Ảnh của một lần phân tích, khoanh trên TỪNG ảnh: ảnh lớn + chú giải (cũng là nút bật / tắt từng lớp, kèm số lượng trên ảnh
 *  đang xem) + hàng ảnh nhỏ để chuyển ảnh. `urls`: nguồn ảnh theo đúng thứ tự `analysis.photos`. */
export function PhotoGallery({ analysis, urls, className }: {
  analysis: SkinAnalysis;
  urls: (string | null)[];
  className?: string;
}) {
  const views = photoViews(analysis);
  const [picked, setPicked] = useState(() => Math.max(0, analysis.photos.indexOf("front")));
  const [hidden, setHidden] = useState<Set<Layer>>(new Set());
  const view = views[picked];
  if (!view) return null;
  // Mô hình tách loại tổn thương -> một mục cho mỗi nhóm; mô hình cũ một lớp -> một mục "Mụn".
  const typed = views.some((v) => v.detections.some((d) => layerOf(d.kind) !== "acne"));
  const layers: Layer[] = [...(typed ? SPOT_LAYERS : ["acne" as const]), ...(marksMeasured(analysis) ? (["red", "dark"] as const) : [])];
  const count = (layer: Layer) =>
    layer === "red" || layer === "dark"
      ? view.marks.filter((m) => m.kind === layer).length
      : view.detections.filter((d) => layerOf(d.kind) === layer).length;
  const show = Object.fromEntries(layers.map((l) => [l, !hidden.has(l)])) as Record<Layer, boolean>;
  const toggle = (layer: Layer) =>
    setHidden((h) => {
      const next = new Set(h);
      if (next.has(layer)) next.delete(layer);
      else next.add(layer);
      return next;
    });

  return (
    <figure className={className}>
      <MarkedPhoto src={urls[picked] ?? null} view={view} show={show} alt={`Ảnh ${view.label.toLowerCase()} đã khoanh vùng`} />
      <figcaption className="mt-3 space-y-3">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Bật hoặc tắt từng lớp khoanh vùng">
          {layers.map((layer) => (
            <button
              key={layer}
              type="button"
              aria-pressed={show[layer]}
              onClick={() => toggle(layer)}
              className={cn(
                "inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary",
                show[layer] ? "border-border bg-white text-deep" : "border-transparent bg-muted text-muted-foreground line-through",
              )}
            >
              <Swatch layer={layer} />
              {LAYER[layer].label}
              <span className="font-semibold tabular-nums">{count(layer)}</span>
            </button>
          ))}
        </div>
        <div className="flex items-end justify-between gap-3">
          {views.length > 1 ? (
            <ul className="flex gap-2" aria-label="Chọn ảnh để xem">
              {views.map((v, i) => (
                <li key={v.name}>
                  <button
                    type="button"
                    aria-pressed={i === picked}
                    aria-label={`Xem ảnh ${v.label.toLowerCase()}`}
                    onClick={() => setPicked(i)}
                    className={cn(
                      "relative block size-14 overflow-hidden rounded-xl bg-blush ring-2 ring-offset-2 transition focus-visible:outline-2 focus-visible:outline-primary",
                      i === picked ? "ring-primary" : "ring-transparent opacity-75 hover:opacity-100",
                    )}
                  >
                    {urls[i] && (
                      // eslint-disable-next-line @next/next/no-img-element -- ảnh riêng tư của khách
                      <img src={urls[i]!} alt="" loading="lazy" className="size-full object-cover" />
                    )}
                    <span className="absolute inset-x-1 bottom-1 truncate rounded-full bg-white/90 text-center text-[0.6rem] leading-4 font-semibold text-deep">
                      {v.label}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <span />
          )}
          <p className="text-right text-xs leading-relaxed text-muted-foreground">
            Chạm từng mục để bật / tắt. Nốt nhỏ có thể bị bỏ sót.
          </p>
        </div>
      </figcaption>
    </figure>
  );
}

function Swatch({ layer }: { layer: Layer }) {
  const color = LAYER[layer].color;
  if (layer !== "red" && layer !== "dark") {
    return (
      <span
        className={cn("size-3.5 shrink-0 rounded-full", layer === "nodule" ? "border-[3.5px]" : "border-[2.5px]", layer === "scar" && "border-dashed")}
        style={{ borderColor: color }}
        aria-hidden
      />
    );
  }
  return (
    <span
      className={cn("size-3.5 shrink-0 rounded-lg border-2", layer === "dark" && "border-dashed")}
      style={{ borderColor: color, background: `${color}33` }}
      aria-hidden
    />
  );
}
