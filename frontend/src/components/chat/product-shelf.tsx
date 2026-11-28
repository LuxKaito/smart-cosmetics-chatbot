"use client";

import { useCallback, useEffect, useState } from "react";
import useEmblaCarousel from "embla-carousel-react";
import { motion } from "motion/react";
import { ChevronLeft, ChevronRight, ExternalLink, ImageOff, MessageCircleQuestion, Star } from "lucide-react";
import type { ProductCard, ProductVariant } from "@/lib/sse";
import { formatCount, formatPrice } from "@/lib/format";

type Props = {
  products: ProductCard[];
  busy: boolean;
  onAsk: (text: string) => void;
};

const MAX_CHIPS = 3;

function ProductImage({ src, alt }: { src: string | null; alt: string }) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  if (!src || failedSrc === src) {
    return (
      <div className="grid size-full place-items-center text-muted-foreground" role="img" aria-label="Chưa có ảnh">
        <ImageOff className="size-7" aria-hidden />
      </div>
    );
  }
  return (
    // Ảnh nằm trên CDN của cửa hàng, nhiều kích cỡ khác nhau: dùng <img> thường, không qua bộ tối ưu ảnh của Next.
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={src}
      alt={alt}
      loading="lazy"
      decoding="async"
      onError={() => setFailedSrc(src)}
      className="size-full object-contain mix-blend-multiply transition-transform duration-300 group-hover/card:scale-[1.04]"
    />
  );
}

function Card({ product, busy, onAsk }: { product: ProductCard; busy: boolean; onAsk: Props["onAsk"] }) {
  // Start on the first option that can be bought.
  const [picked, setPicked] = useState<ProductVariant | null>(
    () => product.variants.find((v) => v.available) ?? product.variants[0] ?? null,
  );
  const [showAll, setShowAll] = useState(false);

  const price = picked?.price ?? product.price;
  const original = picked ? picked.original_price : product.original_price;
  const available = picked ? picked.available : product.in_stock;
  const image = picked?.image_url ?? product.image_url;
  const discount = price && original && original > price ? Math.round((1 - price / original) * 100) : 0;
  const chips = showAll ? product.variants : product.variants.slice(0, MAX_CHIPS);
  const hidden = product.variants.length - chips.length;

  return (
    <article className="group/card flex h-full flex-col overflow-hidden rounded-2xl border border-border bg-white">
      <div className="relative aspect-square bg-[#faf8f9] p-4">
        <ProductImage src={image} alt={product.name} />
        {discount > 0 && (
          <span className="absolute top-2 left-2 rounded-full bg-primary px-1.5 py-0.5 text-[11px] leading-4 font-semibold text-primary-foreground">
            -{discount}%
          </span>
        )}
        {!available && (
          <span className="absolute inset-x-0 bottom-0 bg-foreground/75 py-1 text-center text-xs font-medium text-white">
            Tạm hết hàng
          </span>
        )}
      </div>

      <div className="flex flex-1 flex-col gap-1.5 p-3">
        <div>
          {product.brand && <p className="text-xs text-muted-foreground">{product.brand}</p>}
          <h3 title={product.name} className="line-clamp-2 min-h-10 font-sans text-sm leading-5 font-medium text-foreground">
            {product.name}
          </h3>
        </div>

        <div className="flex flex-wrap items-baseline gap-x-2">
          {price != null && <span className="text-[0.9375rem] font-bold text-primary">{formatPrice(price)}</span>}
          {discount > 0 && original != null && (
            <span className="text-xs text-muted-foreground line-through">{formatPrice(original)}</span>
          )}
        </div>

        {(product.rating != null || product.sold_count > 0) && (
          <p className="flex items-center gap-1 text-xs text-muted-foreground">
            {product.rating != null && (
              <>
                <Star className="size-3.5 fill-amber-400 text-amber-400" aria-hidden />
                <span className="font-medium text-foreground">{product.rating.toFixed(1).replace(".", ",")}</span>
              </>
            )}
            {product.sold_count > 0 && <span>Đã bán {formatCount(product.sold_count)}</span>}
          </p>
        )}

        {product.variants.length > 0 && (
          <div role="group" aria-label="Phân loại" className="flex flex-wrap gap-1">
            {chips.map((v) => {
              const on = picked?.title === v.title;
              return (
                <button
                  key={v.title}
                  type="button"
                  aria-pressed={on}
                  title={v.available ? v.title : `${v.title} (tạm hết)`}
                  onClick={() => setPicked(v)}
                  className={`max-w-full truncate rounded-full border px-2 py-0.5 text-xs transition-colors focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-primary ${
                    on
                      ? "border-primary bg-primary/5 font-medium text-primary"
                      : "border-border bg-white text-foreground hover:border-primary/50"
                  } ${v.available ? "" : "text-muted-foreground line-through"}`}
                >
                  {v.title}
                </button>
              );
            })}
            {hidden > 0 && (
              <button
                type="button"
                onClick={() => setShowAll(true)}
                className="rounded-full px-1.5 py-0.5 text-xs font-medium text-primary hover:underline focus-visible:outline-2 focus-visible:outline-primary"
              >
                +{hidden}
              </button>
            )}
          </div>
        )}

        <div className="mt-auto flex items-center gap-1.5 pt-1">
          <button
            type="button"
            disabled={busy}
            onClick={() => onAsk(`Cho mình biết thêm về ${product.name}`)}
            className="inline-flex h-8 flex-1 items-center justify-center gap-1.5 rounded-full bg-muted px-3 text-xs font-medium text-foreground transition-colors hover:bg-primary hover:text-primary-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary disabled:pointer-events-none disabled:opacity-50"
          >
            <MessageCircleQuestion className="size-3.5" aria-hidden /> Hỏi thêm
          </button>
          {product.product_url && (
            <a
              href={product.product_url}
              target="_blank"
              rel="noreferrer noopener"
              aria-label={`Xem ${product.name} ở cửa hàng (mở tab mới)`}
              title="Xem ở cửa hàng"
              className="grid size-8 shrink-0 place-items-center rounded-full border border-border text-foreground transition-colors hover:border-primary/60 hover:text-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
            >
              <ExternalLink className="size-3.5" aria-hidden />
            </a>
          )}
        </div>
      </div>
    </article>
  );
}

const arrow =
  "absolute top-[5.25rem] z-10 hidden size-9 place-items-center rounded-full border border-border bg-white text-foreground shadow-md transition hover:border-primary/60 hover:text-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary disabled:pointer-events-none disabled:opacity-0 sm:grid";

/** The products the answer names, as cards the shopper can look at, compare and ask about. */
export function ProductShelf({ products, busy, onAsk }: Props) {
  const [viewportRef, embla] = useEmblaCarousel({ align: "start", containScroll: "trimSnaps", dragFree: true });
  const [canPrev, setCanPrev] = useState(false);
  const [canNext, setCanNext] = useState(false);

  const sync = useCallback(() => {
    if (!embla) return;
    setCanPrev(embla.canScrollPrev());
    setCanNext(embla.canScrollNext());
  }, [embla]);

  useEffect(() => {
    if (!embla) return;
    embla.on("select", sync).on("reInit", sync);
    // eslint-disable-next-line react-hooks/set-state-in-effect -- reads the carousel's state once it has measured itself
    sync();
    return () => {
      embla.off("select", sync).off("reInit", sync);
    };
  }, [embla, sync]);

  return (
    <motion.section
      aria-label={`${products.length} sản phẩm được nhắc tới`}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
      className="relative"
    >
      <div ref={viewportRef} className="overflow-hidden">
        <ul className="flex touch-pan-y gap-3">
          {products.map((p) => (
            <li key={p.product_id ?? p.name} className="w-[10.75rem] shrink-0 sm:w-[11.25rem]">
              <Card product={p} busy={busy} onAsk={onAsk} />
            </li>
          ))}
        </ul>
      </div>
      <button type="button" aria-label="Xem sản phẩm trước" disabled={!canPrev} onClick={() => embla?.scrollPrev()} className={`${arrow} -left-4`}>
        <ChevronLeft className="size-4" aria-hidden />
      </button>
      <button type="button" aria-label="Xem sản phẩm sau" disabled={!canNext} onClick={() => embla?.scrollNext()} className={`${arrow} -right-4`}>
        <ChevronRight className="size-4" aria-hidden />
      </button>
    </motion.section>
  );
}
