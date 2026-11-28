"use client";

import { useCallback, useState } from "react";
import { LoaderCircle, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { USABLE } from "@/lib/skin/photo-kind";
import { KIND_LABEL, preparePhoto, type PreparedPhoto } from "@/lib/skin/photos";

export const MAX_PHOTOS = 3;

type Item = { id: string; photo: PreparedPhoto | null };

/** Ảnh khách đã chọn nhưng chưa gửi: thêm (tối đa MAX_PHOTOS), bỏ từng ảnh, đọc xong hết mới gửi được. */
export function usePhotoTray() {
  const [items, setItems] = useState<Item[]>([]);
  const [overflow, setOverflow] = useState(false);

  const add = (files: File[]) => {
    const images = files.filter((f) => f.type.startsWith("image/"));
    const room = Math.max(MAX_PHOTOS - items.length, 0);
    setOverflow(images.length > room);
    const fresh = images.slice(0, room).map((file) => ({ id: crypto.randomUUID(), file }));
    if (!fresh.length) return;
    setItems((all) => [...all, ...fresh.map(({ id }) => ({ id, photo: null }))]);
    for (const { id, file } of fresh) {
      preparePhoto(file).then((photo) => setItems((all) => all.map((it) => (it.id === id ? { id, photo } : it))));
    }
  };

  const remove = useCallback((id: string) => {
    setItems((all) => all.filter((it) => it.id !== id));
    setOverflow(false);
  }, []);

  const clear = useCallback(() => {
    setItems([]);
    setOverflow(false);
  }, []);

  const ready = items.length > 0 && items.every((it) => it.photo);
  const photos = ready ? items.map((it) => it.photo!) : [];
  return { items, photos, ready, overflow, add, remove, clear };
}

/** Ảnh nhỏ kèm nhãn góc chụp (Nhìn thẳng / Nghiêng / Cận da / Không liên quan…) và nút bỏ ảnh. */
export function PhotoTray({ items, onRemove, className }: { items: Item[]; onRemove: (id: string) => void; className?: string }) {
  return (
    <ul className={cn("flex flex-wrap gap-2", className)} aria-label="Ảnh đã chọn">
      {items.map((it, i) => {
        const kind = it.photo?.kind;
        const bad = kind && !USABLE.has(kind);
        const label = kind ? KIND_LABEL[kind] : "Đang xem…";
        return (
          <li key={it.id} className="relative">
            <div className={cn("size-20 overflow-hidden rounded-xl bg-blush ring-2", bad ? "ring-destructive" : "ring-transparent")}>
              {it.photo?.preview ? (
                // eslint-disable-next-line @next/next/no-img-element -- ảnh của khách, chỉ có trong trình duyệt
                <img src={it.photo.preview} alt={`Ảnh ${i + 1}: ${label}`} className={cn("size-full object-cover", bad && "opacity-60")} />
              ) : (
                <span className="grid size-full place-items-center">
                  <LoaderCircle className="size-5 animate-spin text-primary" aria-hidden />
                </span>
              )}
            </div>
            <span
              className={cn(
                "absolute inset-x-1 bottom-1 truncate rounded-full px-1 text-center text-[0.6rem] leading-4 font-medium",
                bad ? "bg-destructive text-white" : "bg-white/90 text-deep",
              )}
            >
              {label}
            </span>
            <button
              type="button"
              onClick={() => onRemove(it.id)}
              aria-label={`Bỏ ảnh ${i + 1}`}
              className="absolute -top-1.5 -right-1.5 grid size-5 place-items-center rounded-full bg-deep text-white shadow focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-primary"
            >
              <X className="size-3" aria-hidden />
            </button>
          </li>
        );
      })}
    </ul>
  );
}
