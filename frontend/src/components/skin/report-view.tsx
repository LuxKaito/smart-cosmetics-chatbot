"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { CalendarHeart, Camera, ChevronDown, History, MessageCircleHeart, ScanFace, Stethoscope, Trash2 } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/button";
import { removeAnalysis, SkinApiError } from "@/lib/skin/api";
import type { SkinAnalysis } from "@/lib/skin/types";
import { usePhotoUrls } from "@/lib/skin/use-client-value";
import { photoLabel } from "@/lib/skin/views";
import { BOOKING_MESSAGE, CareNotice, PhotoNotes } from "./care-notice";
import { PhotoGallery } from "./photo-gallery";
import { ResultMetrics } from "./result-metrics";
import { RoutineBoard } from "./routine-board";
import { RoutineBuilder } from "./routine-builder";
import { SaveToAccount } from "./save-to-account";

/** Mức mụn mà Bộ Y tế khuyên gặp bác sĩ; dưới mức này, khuyên gặp bác sĩ là vì có nang / cục. */
const DOCTOR_LEVELS = ["vừa", "nặng", "nhiều", "rất nhiều"];

/** Trang kết quả: tóm tắt (ảnh + loại da + nguồn ảnh) -> năm ô chỉ số -> lời giải thích -> routine (khách bấm mới dựng) ->
 *  bước tiếp theo -> cách tính và giới hạn (thu gọn). */
export function ReportView({ analysis: initial }: { analysis: SkinAnalysis }) {
  const router = useRouter();
  const [analysis, setAnalysis] = useState(initial);
  const [rebuilding, setRebuilding] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const result = analysis.result!;
  const capture = result.capture;
  const urls = usePhotoUrls(analysis.analysis_id, analysis.photos, analysis.has_photo);
  const text = result.explanation ?? result.summary;

  const date = new Date(analysis.created_at).toLocaleDateString("vi-VN", { day: "numeric", month: "long", year: "numeric" });
  const ask = `Mình vừa phân tích da xong (${result.display_type.toLowerCase()}). Giải thích kết quả giúp mình nhé.`;

  async function onDelete() {
    if (!window.confirm("Xoá lần phân tích da này? Ảnh đã lưu cũng bị xoá.")) return;
    setDeleting(true);
    try {
      await removeAnalysis(analysis.analysis_id);
      router.replace("/skin/journey");
      router.refresh();
    } catch (e) {
      window.alert(e instanceof SkinApiError ? e.message : "Chưa xoá được, thử lại.");
      setDeleting(false);
    }
  }

  return (
    <div className="space-y-10 sm:space-y-12">
      {!analysis.in_account && <SaveToAccount next={`/skin/report/${analysis.analysis_id}`} />}

      {/* Tóm tắt */}
      <header className="grid gap-6 lg:grid-cols-[minmax(0,22rem)_1fr] lg:gap-10">
        <PhotoGallery analysis={analysis} urls={urls} className="[&>div]:rounded-[2rem]" />

        <div className="flex flex-col">
          <p className="text-sm text-muted-foreground">Kết quả phân tích da · {date}</p>
          <h1 className="mt-1 text-4xl leading-[1.15] font-semibold text-balance sm:text-5xl">{result.display_type}</h1>
          <div className="mt-3 flex flex-wrap gap-2 text-xs font-medium">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-blush px-3 py-1 text-secondary-foreground">
              <Camera className="size-3.5" aria-hidden /> {analysis.photos.length} ảnh:{" "}
              {analysis.photos.map((p) => photoLabel(p).toLowerCase()).join(", ")}
            </span>
            {capture && analysis.photos.includes("front") && (
              <span
                className={
                  capture.detail === "ok"
                    ? "inline-flex items-center rounded-full bg-emerald-50 px-3 py-1 text-emerald-700"
                    : "inline-flex items-center rounded-full bg-amber-50 px-3 py-1 text-amber-800"
                }
              >
                {capture.detail === "ok" ? "Ảnh đủ chi tiết" : "Ảnh hơi ít chi tiết"}
              </span>
            )}
          </div>

          <p className="mt-5 max-w-prose text-[1.05rem] leading-relaxed text-pretty text-deep">{text}</p>

          <PhotoNotes notes={capture?.notes ?? []} className="mt-5" />

          {result.see_doctor && (
            <div className="mt-4 flex gap-3 rounded-2xl bg-secondary p-4 text-sm text-secondary-foreground">
              <Stethoscope className="mt-0.5 size-5 shrink-0" aria-hidden />
              <p>
                {result.acne_level && DOCTOR_LEVELS.includes(result.acne_level) ? `Mụn đang ở mức ${result.acne_level}.` : "Ảnh có tổn thương giống nang / cục."}{" "}
                Bạn nên gặp bác sĩ da liễu; mỹ phẩm chỉ hỗ trợ chăm sóc, không thay điều trị.
              </p>
            </div>
          )}
          {result.scar_care && (
            <div className="mt-4 flex gap-3 rounded-2xl bg-secondary p-4 text-sm text-secondary-foreground">
              <Stethoscope className="mt-0.5 size-5 shrink-0" aria-hidden />
              <p>
                Ảnh có nhiều vết giống sẹo mụn. Mỹ phẩm chỉ hỗ trợ làm mờ thâm và sẹo nông; sẹo lõm hay sẹo lồi cần bác sĩ da liễu khám
                và điều trị.
              </p>
            </div>
          )}
          <CareNotice className="mt-4" />
        </div>
      </header>

      {/* Chỉ số */}
      <section aria-labelledby="metrics-title">
        <h2 id="metrics-title" className="text-2xl font-semibold sm:text-3xl">Da bạn hôm nay</h2>
        <ResultMetrics result={result} className="mt-4" />
      </section>

      {/* Routine: khách bấm mới dựng */}
      {analysis.routine && !rebuilding ? (
        <div className="space-y-4">
          <RoutineBoard routine={analysis.routine} />
          <Button variant="ghost" className="rounded-full" onClick={() => setRebuilding(true)}>
            Đổi ngân sách và dựng lại routine
          </Button>
        </div>
      ) : (
        <section aria-labelledby="routine-ask" className="rounded-[2rem] bg-white p-6 ring-1 ring-border sm:p-8">
          <h2 id="routine-ask" className="text-2xl font-semibold sm:text-3xl">
            {rebuilding ? "Dựng lại routine" : "Bạn có muốn xây dựng routine theo kết quả này không?"}
          </h2>
          <p className="mt-2 max-w-prose text-sm leading-relaxed text-muted-foreground">
            Các bước sáng, tối và hằng tuần với sản phẩm đang còn hàng, chọn theo loại da và vấn đề da của bạn, tránh thành phần bạn
            từng báo dị ứng với trợ lý.
          </p>
          <div className="mt-5">
            <RoutineBuilder
              analysisId={analysis.analysis_id}
              rebuild={rebuilding}
              initialBudget={analysis.max_price}
              onBuilt={(next) => {
                setAnalysis(next);
                setRebuilding(false);
                router.refresh();
              }}
            />
          </div>
        </section>
      )}

      {/* Bước tiếp theo */}
      <section aria-label="Bước tiếp theo" className="flex flex-wrap gap-3 border-t border-border pt-8">
        <Link href={`/chat?prefill=${encodeURIComponent(ask)}`} className={buttonVariants({ className: "h-11 rounded-full px-5" })}>
          <MessageCircleHeart aria-hidden /> Hỏi trợ lý về kết quả
        </Link>
        <Link
          href={`/chat?prefill=${encodeURIComponent(BOOKING_MESSAGE)}`}
          className={buttonVariants({ variant: "outline", className: "h-11 rounded-full px-5" })}
        >
          <CalendarHeart aria-hidden /> Đặt lịch soi da tại cửa hàng
        </Link>
        <Link href="/skin/journey" className={buttonVariants({ variant: "outline", className: "h-11 rounded-full px-5" })}>
          <History aria-hidden /> Hành trình da
        </Link>
        <Link href="/skin" className={buttonVariants({ variant: "ghost", className: "h-11 rounded-full px-5" })}>
          <ScanFace aria-hidden /> Phân tích lại
        </Link>
        <Button variant="ghost" onClick={onDelete} disabled={deleting} className="ml-auto h-11 rounded-full px-4 text-muted-foreground hover:text-destructive">
          <Trash2 aria-hidden /> Xoá lần phân tích này
        </Button>
      </section>

      {/* Cách tính, giới hạn */}
      <details className="group rounded-3xl bg-white p-5 ring-1 ring-border">
        <summary className="flex cursor-pointer list-none items-center justify-between gap-3 font-medium text-deep">
          Kết quả này được tính thế nào
          <ChevronDown className="size-4 transition-transform group-open:rotate-180" aria-hidden />
        </summary>
        <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-muted-foreground">
          <li>Mụn: mô hình AI tự huấn luyện tìm từng nốt trên ảnh; trên ảnh rõ nét, AI tìm được khoảng hai phần ba số nốt.</li>
          <li>Vùng da đỏ, nếp nhăn: so với vài trăm khuôn mặt mẫu; màu da phụ thuộc ánh sáng nên chỉ để tham khảo.</li>
          <li>Độ dầu, độ khô, độ nhạy cảm: chủ yếu từ câu trả lời của bạn, vì ảnh không cho biết chắc những điều này.</li>
          <li>Lời giải thích do AI viết lại từ các con số trên; AI không xem ảnh của bạn.</li>
          <li>Kết quả chỉ để tham khảo khi chọn mỹ phẩm, không thay cho bác sĩ da liễu.</li>
        </ul>
      </details>
    </div>
  );
}
