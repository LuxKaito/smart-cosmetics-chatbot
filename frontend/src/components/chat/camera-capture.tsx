"use client";

import { useEffect, useRef, useState } from "react";
import { Camera, LoaderCircle, SwitchCamera, X } from "lucide-react";
import { Button } from "@/components/ui/button";

/** Cửa sổ chụp ảnh bằng camera của máy tính (webcam): xem trực tiếp, đổi camera trước / sau nếu có, bấm Chụp -> một tệp JPEG.
 *  Điện thoại không dùng cửa sổ này mà mở thẳng app camera (input `capture`). */
export function CameraCapture({ onCapture, onClose }: { onCapture: (file: File) => void; onClose: () => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const [facing, setFacing] = useState<"environment" | "user">("environment");
  const [cameras, setCameras] = useState(0);
  const [state, setState] = useState<"starting" | "live" | "failed">("starting");

  useEffect(() => {
    let stream: MediaStream | null = null;
    let cancelled = false;
    (async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: facing }, width: { ideal: 1920 }, height: { ideal: 1080 } },
          audio: false,
        });
        if (cancelled) return stream.getTracks().forEach((t) => t.stop());
        if (video.current) {
          video.current.srcObject = stream;
          await video.current.play();
        }
        const devices = await navigator.mediaDevices.enumerateDevices();
        setCameras(devices.filter((d) => d.kind === "videoinput").length);
        setState("live");
      } catch {
        if (!cancelled) setState("failed");
      }
    })();
    return () => {
      cancelled = true;
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, [facing]);

  function snap() {
    const v = video.current;
    if (!v || !v.videoWidth) return;
    const canvas = document.createElement("canvas");
    canvas.width = v.videoWidth;
    canvas.height = v.videoHeight;
    canvas.getContext("2d")!.drawImage(v, 0, 0);
    canvas.toBlob((blob) => {
      if (blob) onCapture(new File([blob], `chup-${Date.now()}.jpg`, { type: "image/jpeg" }));
      onClose();
    }, "image/jpeg", 0.92);
  }

  return (
    <div role="dialog" aria-modal="true" aria-label="Chụp ảnh" className="fixed inset-0 z-50 grid place-items-center bg-black/80 p-4">
      <div className="w-full max-w-2xl overflow-hidden rounded-[1.5rem] bg-[#171214] text-white">
        <div className="relative aspect-video bg-black">
          <video ref={video} playsInline muted className="size-full object-contain" />
          {state === "starting" && (
            <p className="absolute inset-0 grid place-items-center text-sm text-white/70">
              <span className="inline-flex items-center gap-2"><LoaderCircle className="size-4 animate-spin" aria-hidden /> Đang mở camera…</span>
            </p>
          )}
          {state === "failed" && (
            <p role="alert" className="absolute inset-0 grid place-items-center px-6 text-center text-sm text-white/80">
              Chưa mở được camera. Bạn cho phép trang dùng camera rồi thử lại, hoặc chọn ảnh có sẵn bằng nút ảnh.
            </p>
          )}
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng"
            className="absolute top-3 right-3 grid size-9 place-items-center rounded-full bg-black/50 hover:bg-black/70 focus-visible:outline-2 focus-visible:outline-white"
          >
            <X className="size-5" aria-hidden />
          </button>
        </div>
        <div className="flex items-center justify-center gap-3 p-4">
          {cameras > 1 && (
            <Button variant="outline" className="h-11 rounded-full border-white/30 bg-transparent px-4 text-white hover:bg-white/10"
              onClick={() => setFacing((f) => (f === "environment" ? "user" : "environment"))}>
              <SwitchCamera aria-hidden /> Đổi camera
            </Button>
          )}
          <Button className="h-11 rounded-full px-6" disabled={state !== "live"} onClick={snap}>
            <Camera aria-hidden /> Chụp
          </Button>
        </div>
      </div>
    </div>
  );
}
