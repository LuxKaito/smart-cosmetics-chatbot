"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { ArrowUp, Camera, ImagePlus } from "lucide-react";
import { CameraCapture } from "@/components/chat/camera-capture";
import { MAX_PHOTOS, PhotoTray, usePhotoTray } from "@/components/skin/photo-tray";
import type { PreparedPhoto } from "@/lib/skin/photos";

type Props = {
  /** hero: centred on the empty screen · dock: at the bottom of a conversation */
  variant: "hero" | "dock";
  busy: boolean;
  hasPending: boolean;
  guest: boolean;
  prefill?: string;
  onSend: (text: string) => void;
  /** Khách gửi 1–3 ảnh da (thẳng, nghiêng, cận da) để phân tích da ngay trong chat. Ảnh hiện ở khay xem trước, gửi khi bấm Enter. */
  onAttach?: (photos: PreparedPhoto[], text: string) => void;
};

const MAX_HEIGHT = 168;

export function Composer({ variant, busy, hasPending, guest, prefill, onSend, onAttach }: Props) {
  const [text, setText] = useState(prefill ?? "");
  const ref = useRef<HTMLTextAreaElement>(null);
  const tray = usePhotoTray();
  const attaching = tray.items.length > 0;
  const [camera, setCamera] = useState(false);
  const full = busy || hasPending || tray.items.length >= MAX_PHOTOS;
  /** Điện thoại / máy tính bảng mở thẳng app camera (input `capture`); máy tính mở cửa sổ xem webcam. */
  const nativeCamera = () => typeof window !== "undefined" && window.matchMedia("(pointer: coarse)").matches;

  useEffect(() => {
    if (!busy) ref.current?.focus();
  }, [busy]);

  // Grow with the text, up to a few lines.
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, MAX_HEIGHT)}px`;
  }, [text]);

  function submit() {
    const value = text.trim();
    if (busy) return;
    if (attaching) {
      if (!tray.ready || !onAttach) return;
      onAttach(tray.photos, value);          // câu gõ kèm ảnh đi cùng ảnh (thẻ tìm sản phẩm dùng nó làm câu hỏi)
      tray.clear();
    } else if (value) {
      onSend(value);
    }
    setText("");
  }

  const canSend = !busy && (attaching ? tray.ready : text.trim().length > 0);
  const placeholder = attaching
    ? "Nhấn Enter để phân tích ảnh…"
    : hasPending
    ? "Trả lời để xác nhận hoặc đổi…"
    : variant === "dock"
      ? "Hỏi tiếp…"
      : guest
        ? "Hỏi về sản phẩm bạn đang tìm…"
        : "Hỏi về sản phẩm, đơn hàng hoặc đặt lịch soi da…";

  return (
    <form
      className="mx-auto w-full max-w-[48rem]"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      {hasPending && (
        <p className="mb-1.5 px-5 text-xs font-medium text-primary">
          Bạn đang có một yêu cầu chờ xác nhận. Tin nhắn lúc này sẽ là câu trả lời cho yêu cầu đó.
        </p>
      )}
      <div className="rounded-[1.75rem] border border-border bg-white shadow-[0_1px_2px_rgba(31,26,28,0.04),0_8px_24px_-12px_rgba(31,26,28,0.18)] transition-colors focus-within:border-primary/50">
      {attaching && (
        <div className="px-4 pt-3">
          <PhotoTray items={tray.items} onRemove={tray.remove} />
          {tray.overflow && <p className="mt-2 text-xs text-muted-foreground">Mỗi lần gửi tối đa {MAX_PHOTOS} ảnh.</p>}
        </div>
      )}
      <div className={`flex min-h-14 items-end gap-2 py-2 pr-2 ${onAttach ? "pl-2" : "pl-[1.375rem]"}`}>
        {onAttach && (
          <label
            title={`Gửi ảnh (tối đa ${MAX_PHOTOS} ảnh): ảnh da để phân tích da, ảnh sản phẩm để tìm trong cửa hàng`}
            aria-disabled={full}
            className="grid size-10 shrink-0 cursor-pointer place-items-center rounded-full text-muted-foreground transition-colors hover:bg-muted hover:text-primary has-focus-visible:outline-2 has-focus-visible:outline-primary aria-disabled:pointer-events-none aria-disabled:opacity-50"
          >
            <input
              type="file"
              accept="image/*"
              multiple
              className="sr-only"
              disabled={full}
              onChange={(e) => {
                const files = Array.from(e.target.files ?? []);
                e.target.value = "";
                tray.add(files);
                ref.current?.focus();
              }}
            />
            <ImagePlus className="size-5" aria-hidden />
            <span className="sr-only">Chọn ảnh có sẵn</span>
          </label>
        )}
        {onAttach && (
          <label
            title="Chụp ảnh bằng camera"
            aria-disabled={full}
            onClick={(e) => {
              if (nativeCamera()) return;            // điện thoại: để input mở app camera
              e.preventDefault();
              if (!full) setCamera(true);
            }}
            className="grid size-10 shrink-0 cursor-pointer place-items-center rounded-full text-muted-foreground transition-colors hover:bg-muted hover:text-primary has-focus-visible:outline-2 has-focus-visible:outline-primary aria-disabled:pointer-events-none aria-disabled:opacity-50"
          >
            <input
              type="file"
              accept="image/*"
              capture="environment"
              className="sr-only"
              disabled={full}
              onChange={(e) => {
                const files = Array.from(e.target.files ?? []);
                e.target.value = "";
                tray.add(files);
                ref.current?.focus();
              }}
            />
            <Camera className="size-5" aria-hidden />
            <span className="sr-only">Chụp ảnh</span>
          </label>
        )}
        {camera && (
          <CameraCapture
            onCapture={(file) => {
              tray.add([file]);
              ref.current?.focus();
            }}
            onClose={() => setCamera(false)}
          />
        )}
        <label htmlFor="composer" className="sr-only">
          Tin nhắn của bạn
        </label>
        <textarea
          id="composer"
          ref={ref}
          rows={1}
          maxLength={2000}
          value={text}
          disabled={busy}
          placeholder={placeholder}
          onChange={(e) => setText(e.target.value)}
          onPaste={(e) => {
            const files = Array.from(e.clipboardData.files).filter((f) => f.type.startsWith("image/"));
            if (!onAttach || hasPending || !files.length) return;
            e.preventDefault();
            tray.add(files);
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submit();
            }
          }}
          className="min-h-10 flex-1 resize-none bg-transparent py-2 text-base leading-6 text-foreground outline-none placeholder:text-muted-foreground disabled:opacity-60"
        />
        <button
          type="submit"
          disabled={!canSend}
          aria-label={attaching ? "Gửi ảnh để phân tích da" : "Gửi"}
          className="grid size-10 shrink-0 place-items-center rounded-full bg-primary text-primary-foreground transition-all hover:bg-primary/85 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary active:scale-95 disabled:bg-muted disabled:text-muted-foreground"
        >
          <ArrowUp className="size-5" strokeWidth={2.4} aria-hidden />
        </button>
      </div>
      </div>
      {variant === "dock" && (
        <p className="py-2 text-center text-xs text-muted-foreground">Trợ lý trả lời theo dữ liệu của cửa hàng.</p>
      )}
    </form>
  );
}
