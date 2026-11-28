"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { answer, SkinApiError } from "@/lib/skin/api";
import type { SkinAnalysis } from "@/lib/skin/types";
import { usePhotoUrls } from "@/lib/skin/use-client-value";
import { markTotals, photoViews } from "@/lib/skin/views";
import { KeepPhotosChoice } from "./keep-photos-choice";
import { PhotoGallery } from "./photo-gallery";
import { QuestionStepper } from "./question-stepper";

/** Ảnh đã khoanh vùng + 2-3 câu ảnh không trả lời được (hỏi từng câu). Routine dựng sau, khi khách bấm. */
export function QuestionsStep({ analysis }: { analysis: SkinAnalysis }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [keepPhotos, setKeepPhotos] = useState(false);
  const urls = usePhotoUrls(analysis.analysis_id, analysis.photos, analysis.has_photo);
  const totals = markTotals(photoViews(analysis));

  async function submit(answers: Record<string, string>) {
    setBusy(true);
    setError(null);
    try {
      await answer(analysis.analysis_id, answers, keepPhotos);
      router.replace(`/skin/report/${analysis.analysis_id}`);
      router.refresh();
    } catch (e) {
      setError(e instanceof SkinApiError ? e.message : "Chưa lưu được câu trả lời. Thử lại.");
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-8 lg:grid-cols-[minmax(0,28rem)_1fr]">
      <PhotoGallery analysis={analysis} urls={urls} className="[&>div]:rounded-[2rem]" />
      <div>
        <h2 className="text-2xl font-semibold sm:text-3xl">
          {totals.acne || totals.scars || totals.red
            ? `Đã khoanh ${totals.acne} nốt mụn, ${totals.scars} vết sẹo, ${totals.red} vùng thâm đỏ`
            : "Chưa thấy dấu hiệu rõ trên ảnh"}
        </h2>
        <p className="mt-1 max-w-prose text-muted-foreground">
          Độ dầu, độ khô và độ nhạy cảm không nhìn ra được từ ảnh. Trả lời nhanh để kết quả sát với da bạn hơn.
        </p>
        <div className="mt-6 max-w-lg space-y-4">
          <QuestionStepper questions={analysis.question_items} busy={busy} onDone={submit} />
          <KeepPhotosChoice checked={keepPhotos} onChange={setKeepPhotos} disabled={busy} />
        </div>
        {error && <p className="mt-4 text-sm font-medium text-destructive">{error}</p>}
      </div>
    </div>
  );
}
