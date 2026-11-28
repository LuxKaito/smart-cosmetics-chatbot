"use client";

import { useState } from "react";
import { Camera, Droplets, Glasses, LoaderCircle, ScanFace, SunMedium } from "lucide-react";
import { Button } from "@/components/ui/button";
import { analyze, keepPreview, SkinApiError } from "@/lib/skin/api";
import { toJpeg } from "@/lib/skin/capture";
import type { SkinAnalysis } from "@/lib/skin/types";
import { FaceScan, type ScanResult } from "./face-scan";
import { QuestionsStep } from "./questions-step";

type Step = { name: "start" } | { name: "scan" } | { name: "analyzing"; preview: string } | { name: "questions"; analysis: SkinAnalysis };

// Ảnh càng rõ (gần, đủ sáng, không kính che má) thì mô hình càng thấy được nốt mụn nhỏ.
const TIPS = [
  { icon: Droplets, text: "Để mặt mộc, không rửa mặt 2–3 giờ trước đó." },
  { icon: SunMedium, text: "Đứng gần cửa sổ, tránh đèn vàng và đèn chiếu thẳng." },
  { icon: Glasses, text: "Bỏ kính, vén tóc, đưa máy lại gần cho mặt lấp đầy khung." },
];

/** Trang Phân tích da: một nút mở camera của chính thiết bị đang dùng (điện thoại, máy tính bảng, laptop) -> máy tự chụp ba
 *  góc -> câu hỏi -> kết quả. Gửi ảnh có sẵn thì làm trong khung chat. */
export function SkinStudio() {
  const [step, setStep] = useState<Step>({ name: "start" });
  const [error, setError] = useState<string | null>(null);

  async function submitScan(scan: ScanResult) {
    const photos = [scan.front, ...scan.sides].map((c) => ({ image: toJpeg(c.canvas), landmarks: c.landmarks }));
    setStep({ name: "analyzing", preview: photos[0].image });
    setError(null);
    try {
      const analysis = await analyze({ photos, source: "scan" });
      keepPreview(analysis.analysis_id, photos[0].image);
      setStep({ name: "questions", analysis });
    } catch (e) {
      setError(e instanceof SkinApiError ? e.message : "Chưa phân tích được ảnh. Bạn thử lại nhé.");
      setStep({ name: "start" });
    }
  }

  if (step.name === "questions") return <QuestionsStep analysis={step.analysis} />;

  if (step.name === "scan") return <FaceScan onComplete={submitScan} onCancel={() => setStep({ name: "start" })} />;

  if (step.name === "analyzing") {
    return (
      <div className="mx-auto max-w-md text-center" role="status" aria-live="polite">
        <div className="relative overflow-hidden rounded-[2rem] bg-blush ring-1 ring-primary/10">
          {/* eslint-disable-next-line @next/next/no-img-element -- ảnh của khách, chỉ có trong trình duyệt */}
          <img src={step.preview} alt="" className="w-full" />
          <div className="skin-scan absolute inset-x-0 h-24" aria-hidden />
        </div>
        <p className="mt-4 inline-flex items-center gap-2 font-medium text-deep">
          <LoaderCircle className="size-4 animate-spin text-primary" aria-hidden /> Đang phân tích làn da…
        </p>
      </div>
    );
  }

  return (
    <div className="mx-auto grid max-w-4xl gap-10 lg:grid-cols-[1fr_minmax(0,22rem)] lg:items-center">
      <section aria-labelledby="how">
        <h2 id="how" className="text-2xl font-semibold">Trước khi bắt đầu</h2>
        <ul className="mt-4 space-y-3">
          {TIPS.map(({ icon: Icon, text }) => (
            <li key={text} className="flex gap-3">
              <span className="grid size-9 shrink-0 place-items-center rounded-full bg-blush text-primary">
                <Icon className="size-4" aria-hidden />
              </span>
              <span className="pt-1.5 text-sm leading-relaxed">{text}</span>
            </li>
          ))}
        </ul>
      </section>

      <aside className="order-first rounded-[2rem] bg-white p-6 text-center ring-1 ring-border sm:p-8 lg:order-none">
        <span className="mx-auto grid size-16 place-items-center rounded-full bg-blush text-primary">
          <ScanFace className="size-8" aria-hidden />
        </span>
        <p className="mt-4 text-sm leading-relaxed text-muted-foreground">
          Nhìn thẳng, quay trái, quay phải — máy tự chụp ba ảnh rõ nét. Bạn trả lời ba câu hỏi rồi xem kết quả.
        </p>
        {error && <p role="alert" className="mt-4 rounded-2xl bg-secondary px-4 py-3 text-sm font-medium text-secondary-foreground">{error}</p>}
        <Button onClick={() => setStep({ name: "scan" })} className="mt-6 h-12 w-full rounded-full text-base">
          <Camera aria-hidden /> Mở camera
        </Button>
      </aside>
    </div>
  );
}
