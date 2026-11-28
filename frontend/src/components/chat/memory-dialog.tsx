"use client";

import { useCallback, useEffect, useState } from "react";
import { motion } from "motion/react";
import { Trash2, X } from "lucide-react";

type MemoryItem = { id: string; kind: string; text: string; since: string; about: string[] };

const KIND_LABELS: Record<string, string> = {
  allergy: "Dị ứng",
  skin_state: "Tình trạng da",
  preference: "Sở thích",
  goal: "Mục tiêu",
  feedback: "Nhận xét sản phẩm",
};

const formatDay = (iso: string) => {
  const [y, m, d] = iso.split("-");
  return d && m && y ? `${d}/${m}/${y}` : iso;
};

/** What the assistant remembers about this customer from earlier chats: read it, remove one item, or remove it all. */
export function MemoryDialog({ onClose }: { onClose: () => void }) {
  const [items, setItems] = useState<MemoryItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmAll, setConfirmAll] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await fetch("/api/memory", { cache: "no-store" });
      if (!res.ok) throw new Error();
      setItems((await res.json()) as MemoryItem[]);
      setError(null);
    } catch {
      setError("Chưa tải được danh sách ghi nhớ. Bạn thử lại nhé.");
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- loads the list once when the dialog opens
    void load();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [load, onClose]);

  async function remove(id: string) {
    setItems((list) => list?.filter((m) => m.id !== id) ?? null);
    const res = await fetch(`/api/memory/${encodeURIComponent(id)}`, { method: "DELETE" }).catch(() => null);
    if (!res?.ok) {
      setError("Chưa xoá được ghi nhớ này. Bạn thử lại nhé.");
      void load();
    }
  }

  async function removeAll() {
    const res = await fetch("/api/memory", { method: "DELETE" }).catch(() => null);
    if (res?.ok) {
      setItems([]);
      setConfirmAll(false);
    } else {
      setError("Chưa xoá được. Bạn thử lại nhé.");
    }
  }

  return (
    <div className="fixed inset-0 z-50 grid place-items-center p-4">
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        onClick={onClose}
        className="absolute inset-0 bg-black/30"
        aria-hidden
      />
      <motion.div
        role="dialog"
        aria-modal="true"
        aria-labelledby="memory-title"
        initial={{ opacity: 0, y: 12, scale: 0.98 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        exit={{ opacity: 0, y: 12, scale: 0.98 }}
        transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
        className="relative flex max-h-[min(36rem,88dvh)] w-full max-w-lg flex-col rounded-3xl bg-white shadow-2xl"
      >
        <div className="flex items-start justify-between gap-4 px-6 pt-5 pb-3">
          <div>
            <h2 id="memory-title" className="font-sans text-lg font-semibold text-foreground">
              Ghi nhớ của bạn
            </h2>
            <p className="mt-0.5 text-sm text-muted-foreground">
              Những điều trợ lý nhớ từ các lần trò chuyện trước để tư vấn hợp với bạn hơn.
            </p>
          </div>
          <button
            type="button"
            aria-label="Đóng"
            onClick={onClose}
            className="grid size-8 shrink-0 place-items-center rounded-full text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-primary"
          >
            <X className="size-4" aria-hidden />
          </button>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto px-6 pb-2">
          {error && (
            <p role="alert" className="mb-2 rounded-xl bg-destructive/5 px-3 py-2 text-sm text-destructive">
              {error}
            </p>
          )}
          {items === null && !error && <p className="py-6 text-sm text-muted-foreground">Đang tải…</p>}
          {items?.length === 0 && (
            <p className="py-8 text-center text-sm text-muted-foreground">
              Trợ lý chưa ghi nhớ gì về bạn. Khi bạn kể về làn da, dị ứng hay sở thích, trợ lý sẽ nhớ cho lần sau.
            </p>
          )}
          <ul className="divide-y divide-border">
            {items?.map((m) => (
              <li key={m.id} className="group/item flex items-start gap-3 py-3">
                <div className="min-w-0 flex-1">
                  <p className="text-[0.95rem] leading-relaxed text-foreground">{m.text}</p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    <span
                      className={`mr-2 inline-block rounded-full px-2 py-0.5 font-medium ${
                        m.kind === "allergy" ? "bg-destructive/10 text-destructive" : "bg-muted text-foreground"
                      }`}
                    >
                      {KIND_LABELS[m.kind] ?? m.kind}
                    </span>
                    Từ {formatDay(m.since)}
                  </p>
                </div>
                <button
                  type="button"
                  aria-label={`Xoá ghi nhớ: ${m.text}`}
                  title="Xoá ghi nhớ này"
                  onClick={() => remove(m.id)}
                  className="grid size-8 shrink-0 place-items-center rounded-full text-muted-foreground hover:bg-destructive/10 hover:text-destructive focus-visible:outline-2 focus-visible:outline-primary"
                >
                  <Trash2 className="size-4" aria-hidden />
                </button>
              </li>
            ))}
          </ul>
        </div>

        {items && items.length > 0 && (
          <div className="flex items-center justify-end gap-2 border-t border-border px-6 py-3">
            {confirmAll ? (
              <>
                <span className="mr-auto text-sm text-foreground">Xoá hết {items.length} ghi nhớ?</span>
                <button
                  type="button"
                  onClick={() => setConfirmAll(false)}
                  className="h-9 rounded-full px-4 text-sm font-medium text-foreground hover:bg-muted focus-visible:outline-2 focus-visible:outline-primary"
                >
                  Giữ lại
                </button>
                <button
                  type="button"
                  onClick={removeAll}
                  className="h-9 rounded-full bg-destructive px-4 text-sm font-medium text-white hover:bg-destructive/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-destructive"
                >
                  Xoá hết
                </button>
              </>
            ) : (
              <button
                type="button"
                onClick={() => setConfirmAll(true)}
                className="h-9 rounded-full px-4 text-sm font-medium text-destructive hover:bg-destructive/10 focus-visible:outline-2 focus-visible:outline-primary"
              >
                Xoá tất cả
              </button>
            )}
          </div>
        )}
      </motion.div>
    </div>
  );
}
