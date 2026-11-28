"use client";

import { useState } from "react";
import { Moon, Package, Sparkles, Sun } from "lucide-react";
import { cn } from "@/lib/utils";
import type { Routine, RoutineProduct, RoutineStep } from "@/lib/skin/types";

const PARTS = [
  { id: "am", label: "Buổi sáng", icon: Sun },
  { id: "pm", label: "Buổi tối", icon: Moon },
  { id: "weekly", label: "Hằng tuần", icon: Sparkles },
] as const;

const vnd = (n: number) => `${n.toLocaleString("vi-VN")}đ`;

/** Routine theo thứ tự thoa (đánh số vì đây đúng là một trình tự); mỗi bước một sản phẩm chính + một lựa chọn khác. */
export function RoutineBoard({ routine }: { routine: Routine }) {
  const [part, setPart] = useState<(typeof PARTS)[number]["id"]>("am");
  const steps = routine[part];

  return (
    <section aria-labelledby="routine-title">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="routine-title" className="text-2xl font-semibold sm:text-3xl">Routine dành cho bạn</h2>
          <p className="mt-1 max-w-prose text-sm text-muted-foreground">
            Sản phẩm đang còn hàng, chọn theo loại da và vấn đề da của bạn. Lý do gợi ý lấy từ thành phần và công dụng của từng sản phẩm.
          </p>
        </div>
        <div role="tablist" aria-label="Thời điểm dùng" className="inline-flex rounded-full bg-white p-1 ring-1 ring-border">
          {PARTS.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              role="tab"
              type="button"
              aria-selected={part === id}
              onClick={() => setPart(id)}
              className={cn(
                "inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary",
                part === id ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-deep",
              )}
            >
              <Icon className="size-4" aria-hidden /> {label}
            </button>
          ))}
        </div>
      </div>

      <ol role="tabpanel" className="mt-6 space-y-4">
        {steps.length === 0 && <li className="text-sm text-muted-foreground">Chưa có sản phẩm phù hợp cho phần này.</li>}
        {steps.map((s, i) => (
          <Step key={`${part}-${s.step}`} index={i + 1} step={s} />
        ))}
      </ol>

      {routine.notes.length > 0 && (
        <div className="mt-6 rounded-3xl bg-secondary/60 p-5">
          <h3 className="text-base font-semibold">Dùng sao cho an toàn</h3>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm marker:text-primary">
            {routine.notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

function Step({ index, step }: { index: number; step: RoutineStep }) {
  const [alt, setAlt] = useState(false);
  const product = alt && step.alternative ? step.alternative : step.primary;
  return (
    <li className="grid grid-cols-[2.25rem_1fr] gap-3 sm:grid-cols-[3rem_1fr]">
      <span className="font-serif text-3xl leading-none font-semibold text-primary/70 sm:text-4xl" aria-hidden>
        {index}
      </span>
      <div className="rounded-3xl bg-white p-4 ring-1 ring-border sm:p-5">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h3 className="text-lg font-semibold">
            <span className="sr-only">Bước {index}: </span>
            {step.title}
          </h3>
          {step.alternative && (
            <button
              type="button"
              onClick={() => setAlt((v) => !v)}
              className="text-sm font-medium text-primary underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-primary"
            >
              {alt ? "Xem gợi ý chính" : "Xem lựa chọn khác"}
            </button>
          )}
        </div>
        <ProductCard product={product} />
      </div>
    </li>
  );
}

function ProductCard({ product }: { product: RoutineProduct }) {
  const discount = product.original_price && product.original_price > product.sale_price;
  return (
    <div className="mt-3 flex gap-4">
      <div className="grid size-20 shrink-0 place-items-center overflow-hidden rounded-2xl bg-muted">
        {product.image_url ? (
          // eslint-disable-next-line @next/next/no-img-element -- ảnh sản phẩm từ CDN của cửa hàng
          <img src={product.image_url} alt="" className="size-full object-contain" loading="lazy" />
        ) : (
          <Package className="size-6 text-muted-foreground" aria-hidden />
        )}
      </div>
      <div className="min-w-0">
        <p className="font-medium text-deep">{product.product}</p>
        <p className="mt-0.5 text-sm">
          <span className="font-semibold text-primary">{vnd(product.sale_price)}</span>
          {discount && <span className="ml-2 text-muted-foreground line-through">{vnd(product.original_price!)}</span>}
          {product.volume && <span className="ml-2 text-muted-foreground">{product.volume}</span>}
        </p>
        <ul className="mt-2 flex flex-wrap gap-1.5" aria-label="Vì sao hợp với bạn">
          {product.reasons.map((r) => (
            <li key={r} className="rounded-full bg-blush px-2.5 py-0.5 text-xs text-secondary-foreground">
              {r}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
