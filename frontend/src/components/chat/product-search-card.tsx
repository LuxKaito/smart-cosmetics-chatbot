"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, ImageOff, LoaderCircle, PackageSearch, SearchX, X } from "lucide-react";
import { formatPrice } from "@/lib/format";
import type { PreparedPhoto } from "@/lib/skin/photos";
import { searchProducts, VisionError, type ProductMatch, type ProductSearch } from "@/lib/vision";

type Choice = { kind: "product"; product: ProductMatch } | { kind: "none" };
type Result = { photo: PreparedPhoto } & (
  | { state: "searching" }
  | { state: "done"; search: ProductSearch; choice?: Choice }
  | { state: "failed"; message: string }
);

/** Câu gửi trợ lý sau khi khách chọn: trợ lý không xem ảnh, chỉ nhận tên sản phẩm khách chọn hoặc nhóm công dụng
 *  (xem prompt của Advisor). */
function askFor(search: ProductSearch, choice: Choice, question: string): string {
  const asked = question ? ` và hỏi: "${question}"` : "";
  if (choice.kind === "product") return `Mình vừa gửi ảnh một sản phẩm${asked}. Mình đã chọn đúng sản phẩm đó: ${choice.product.name}.`;
  const group = search.category ? `; ảnh có vẻ là ${search.category.toLowerCase()}` : "";
  return `Mình vừa gửi ảnh một sản phẩm${asked}. Trong các sản phẩm LuxBerry giống ảnh nhất không có sản phẩm của mình${group}. Bạn gợi ý giúp mình sản phẩm cùng công dụng nhé.`;
}

function Thumb({ src, alt }: { src: string | null; alt: string }) {
  const [failed, setFailed] = useState(false);
  if (!src || failed) {
    return (
      <span className="grid size-14 shrink-0 place-items-center rounded-lg bg-[#faf8f9] text-muted-foreground" role="img" aria-label="Chưa có ảnh">
        <ImageOff className="size-5" aria-hidden />
      </span>
    );
  }
  return (
    // Ảnh trên CDN của cửa hàng: <img> thường, không qua bộ tối ưu ảnh của Next.
    // eslint-disable-next-line @next/next/no-img-element
    <img src={src} alt={alt} loading="lazy" onError={() => setFailed(true)} className="size-14 shrink-0 rounded-lg bg-[#faf8f9] object-contain p-1 mix-blend-multiply" />
  );
}

function Candidate({ product, disabled, onPick }: { product: ProductMatch; disabled: boolean; onPick: () => void }) {
  return (
    // Màn hẹp: nút xuống dòng dưới tên (lùi bằng ảnh + khoảng cách) để tên sản phẩm không bị cắt.
    <li className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl border border-border p-2 pr-3">
      <Thumb src={product.image_url} alt={product.name} />
      <div className="min-w-0 flex-1 basis-[calc(100%-4.25rem)] sm:basis-0">
        {product.brand && <p className="text-xs text-muted-foreground">{product.brand}</p>}
        <p title={product.name} className="line-clamp-2 text-sm leading-5 font-medium text-foreground">{product.name}</p>
        {product.price != null && <p className="text-sm font-semibold text-primary">{formatPrice(product.price)}</p>}
      </div>
      <button
        type="button"
        onClick={onPick}
        disabled={disabled}
        className="ml-17 shrink-0 rounded-full border border-primary px-3 py-1.5 sm:ml-0 text-xs font-semibold text-primary hover:bg-primary hover:text-primary-foreground focus-visible:outline-2 focus-visible:outline-primary disabled:opacity-50"
      >
        Đúng sản phẩm này
      </button>
    </li>
  );
}

/** Thẻ "Tìm sản phẩm từ ảnh": so ảnh khách chụp với kho ảnh của cửa hàng (máy chủ) và hiện các sản phẩm giống nhất để khách
 *  chọn đúng sản phẩm. Độ giống hình ảnh không đủ tin để tự kết luận cửa hàng có hay không, nên chỉ gửi cho trợ lý sau khi
 *  khách chọn. `question`: câu khách gõ kèm ảnh (nếu có). */
export function ProductSearchCard({ photos, question, busy, onSend, onClose }: {
  photos: PreparedPhoto[];
  question: string;
  busy: boolean;
  onSend: (text: string) => void;
  onClose: () => void;
}) {
  const [results, setResults] = useState<Result[]>(() => photos.map((photo) => ({ photo, state: "searching" })));

  useEffect(() => {
    let alive = true;
    photos.forEach((photo, i) => {
      searchProducts(photo.preview)
        .then((search) => {
          if (alive) setResults((r) => r.map((x, j) => (j === i ? { photo, state: "done", search } : x)));
        })
        .catch((e) => {
          if (!alive) return;
          const message = e instanceof VisionError ? e.message : "Chưa tìm được, bạn thử lại nhé.";
          setResults((r) => r.map((x, j) => (j === i ? { photo, state: "failed", message } : x)));
        });
    });
    return () => {
      alive = false;
    };
  }, [photos]);

  function choose(i: number, search: ProductSearch, choice: Choice) {
    setResults((r) => r.map((x, j) => (j === i && x.state === "done" ? { ...x, choice } : x)));
    onSend(askFor(search, choice, i === 0 ? question : ""));
  }

  return (
    <section
      aria-label="Tìm sản phẩm từ ảnh"
      className="relative space-y-5 rounded-[1.375rem] border border-border bg-white p-4 shadow-[0_10px_30px_-18px_rgba(166,30,77,0.35)] sm:p-5"
    >
      <header className="flex items-center justify-between gap-3 pr-8">
        <p className="flex items-center gap-2 text-sm font-semibold text-deep">
          <PackageSearch className="size-4 text-primary" aria-hidden /> Tìm sản phẩm từ ảnh
        </p>
        <button
          type="button"
          onClick={onClose}
          aria-label="Đóng thẻ tìm sản phẩm"
          className="absolute top-3 right-3 grid size-8 place-items-center rounded-full text-muted-foreground hover:bg-muted hover:text-deep focus-visible:outline-2 focus-visible:outline-primary"
        >
          <X className="size-4" aria-hidden />
        </button>
      </header>
      {results.map((r, i) => (
        <div key={r.photo.id} className="space-y-3">
          <div className="flex items-center gap-3">
            {/* eslint-disable-next-line @next/next/no-img-element -- ảnh của khách, chỉ có trong trình duyệt */}
            <img src={r.photo.preview} alt="Ảnh sản phẩm bạn gửi" className="size-16 shrink-0 rounded-xl object-cover ring-1 ring-border" />
            {r.state === "searching" ? (
              <p className="inline-flex items-center gap-2 text-sm text-deep" role="status">
                <LoaderCircle className="size-4 animate-spin text-primary" aria-hidden /> Đang tìm trong kho LuxBerry…
              </p>
            ) : r.state === "failed" ? (
              <p role="alert" className="text-sm font-medium text-destructive">{r.message}</p>
            ) : r.choice?.kind === "product" ? (
              <div>
                <p className="flex items-center gap-1.5 font-semibold text-emerald-700">
                  <CheckCircle2 className="size-5" aria-hidden /> Có tại LuxBerry
                </p>
                <p className="text-sm text-deep">{r.choice.product.name}</p>
              </div>
            ) : r.choice?.kind === "none" || r.search.matches.length === 0 ? (
              <div>
                <p className="flex items-center gap-1.5 font-semibold text-deep">
                  <SearchX className="size-5 text-muted-foreground" aria-hidden /> Chưa nhận ra sản phẩm này qua ảnh
                </p>
                {r.search.category && <p className="text-sm text-muted-foreground">Nhóm sản phẩm: {r.search.category}</p>}
              </div>
            ) : (
              <p className="font-semibold text-deep">Có phải một trong các sản phẩm này?</p>
            )}
          </div>
          {r.state === "done" && !r.choice && r.search.matches.length > 0 && (
            <div className="space-y-2">
              <ul className="space-y-2" aria-label="Sản phẩm giống ảnh nhất tại LuxBerry">
                {r.search.matches.map((m) => (
                  <Candidate key={m.product_id ?? m.name} product={m} disabled={busy} onPick={() => choose(i, r.search, { kind: "product", product: m })} />
                ))}
              </ul>
              <button
                type="button"
                onClick={() => choose(i, r.search, { kind: "none" })}
                disabled={busy}
                className="w-full rounded-full border border-border px-3 py-2 text-sm font-medium text-deep hover:bg-muted focus-visible:outline-2 focus-visible:outline-primary disabled:opacity-50"
              >
                Không có sản phẩm của mình
              </button>
            </div>
          )}
        </div>
      ))}
    </section>
  );
}
