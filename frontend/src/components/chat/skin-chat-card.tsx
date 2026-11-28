"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Check, LoaderCircle, X } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/button";
import { analyze, answer, getAnalysis, keepPreview, SkinApiError } from "@/lib/skin/api";
import { KIND_LABEL, splitPhotos, toPayload, type PreparedPhoto } from "@/lib/skin/photos";
import type { SkinAnalysis, SkinResult } from "@/lib/skin/types";
import { markTotals, marksMeasured, photoLabel, photoUrl, photoViews } from "@/lib/skin/views";
import { BOOKING_MESSAGE, CareNotice, PhotoNotes } from "@/components/skin/care-notice";
import { MarkedPhoto } from "@/components/skin/marked-photo";
import { KeepPhotosChoice } from "@/components/skin/keep-photos-choice";
import { PhotoGallery } from "@/components/skin/photo-gallery";
import { QuestionStepper } from "@/components/skin/question-stepper";
import { MetricRows, STEPS, tilesFor } from "@/components/skin/result-metrics";
import { RoutineBuilder } from "@/components/skin/routine-builder";

const NOTHING_USABLE =
  "Ảnh bạn gửi chưa thấy vùng da mặt nên mình chưa phân tích được. Bạn gửi giúp mình ảnh chụp gần da mặt (nhìn thẳng, nghiêng " +
  "hoặc cận vùng có mụn), mặt mộc và đủ sáng nhé.";
const ALL_LAYERS = { comedo: true, inflamed: true, nodule: true, scar: true, acne: true, red: true, dark: true };

type Phase =
  | { name: "failed"; message: string }
  | { name: "analyzing" }
  | { name: "questions"; analysis: SkinAnalysis }
  | { name: "done"; analysis: SkinAnalysis };

/** Câu "nên chú ý nhất": vấn đề có mức cao nhất, số chỗ AI đã khoanh, và lời khuyên gặp bác sĩ khi cần. */
function focusOf(result: SkinResult, totals: { acne: number; scars: number; red: number }) {
  const top = tilesFor(result)
    .filter((t) => !t.muted)
    .sort((a, b) => (STEPS[b.level] ?? 0) - (STEPS[a.level] ?? 0))[0];
  const head = top ? `Nên chú ý nhất: ${top.name.toLowerCase()} ở mức ${top.level}.` : "Chưa thấy vấn đề nào nổi bật trên ảnh.";
  const parts = [
    totals.acne ? `${totals.acne} nốt mụn` : "",
    totals.scars ? `${totals.scars} vết sẹo` : "",
    totals.red ? `${totals.red} vùng thâm đỏ` : "",
  ].filter(Boolean);
  const circled = parts.length ? ` Đã khoanh ${parts.join(", ")}.` : "";
  const doctor = result.see_doctor ? " Nên gặp bác sĩ da liễu; mỹ phẩm chỉ hỗ trợ chăm sóc." : "";
  const scars = result.scar_care ? " Sẹo lõm hay sẹo lồi cần bác sĩ da liễu điều trị; mỹ phẩm chỉ hỗ trợ làm mờ thâm và sẹo nông." : "";
  return { head, rest: circled + doctor + scars };
}

/** Phân tích da ngay trong chat: ảnh lớn đã khoanh vùng -> hỏi từng câu -> kết quả dạng hàng + "Lên routine cho tôi".
 *  Ảnh đi qua đúng bộ đo của trang Phân tích da (AI viết lời không xem ảnh); xong thì nhờ trợ lý nhận xét theo dữ liệu.
 *  Ảnh không dùng được bị bỏ qua kèm lời báo. */
export function SkinChatCard({ photos, guest, busy, onSend, onClose }: {
  photos: PreparedPhoto[];
  guest: boolean;
  busy: boolean;
  /** Tin nhắn gửi trợ lý; `skinAnalysisId` được lưu kèm để mở lại hội thoại thì dựng lại thẻ. */
  onSend: (text: string, skinAnalysisId?: string) => void;
  onClose: () => void;
}) {
  const [{ usable, skipped }] = useState(() => splitPhotos(photos));
  const [phase, setPhase] = useState<Phase>(() => (usable.length ? { name: "analyzing" } : { name: "failed", message: NOTHING_USABLE }));
  const [notes, setNotes] = useState<string[]>(usable.length ? skipped : []);
  const [saving, setSaving] = useState(false);
  const [keepPhotos, setKeepPhotos] = useState(false);
  const [routine, setRoutine] = useState<"idle" | "choose" | "built">("idle");
  // Tin nhắn chờ gửi cho trợ lý: chỉ gửi khi trợ lý đã trả lời xong lượt trước.
  const [outbox, setOutbox] = useState<{ text: string; analysisId?: string }[]>([]);
  const say = (text: string, analysisId?: string) => setOutbox((q) => [...q, { text, analysisId }]);
  useEffect(() => {
    if (busy || outbox.length === 0) return;
    onSend(outbox[0].text, outbox[0].analysisId);
    setOutbox((q) => q.slice(1));
  }, [busy, outbox, onSend]);

  useEffect(() => {
    if (!usable.length) return;
    let alive = true;
    analyze({ photos: toPayload(usable.map((u) => u.photo)), source: "upload" })
      .then((result) => {
        if (!alive) return;
        keepPreview(result.analysis_id, usable[0].photo.preview);
        setPhase({ name: "questions", analysis: result });
      })
      .catch((e) => {
        if (!alive) return;
        if (!(e instanceof SkinApiError)) return setPhase({ name: "failed", message: "Chưa phân tích được ảnh. Bạn thử lại nhé." });
        const which = e.photo !== undefined && photos.length > 1 ? `Ảnh ${usable[e.photo]?.number}: ` : "";
        setPhase({ name: "failed", message: which + e.message });
      });
    return () => {
      alive = false;
    };
  }, [usable, photos.length]);

  async function finish(analysis: SkinAnalysis, answers: Record<string, string>) {
    setSaving(true);
    try {
      const done = await answer(analysis.analysis_id, answers, keepPhotos);
      setPhase({ name: "done", analysis: done });
      if (!guest) {
        const used = done.photos.map((p) => photoLabel(p).toLowerCase()).join(", ");
        say(`Mình vừa phân tích da bằng ${done.photos.length} ảnh (${used}). Bạn nhận xét giúp mình nhé.`, done.analysis_id);
      }
    } catch (e) {
      setNotes((n) => [...n, e instanceof SkinApiError ? e.message : "Chưa lưu được câu trả lời. Thử lại."]);
    } finally {
      setSaving(false);
    }
  }

  const urls = usable.map((u) => u.photo.preview);
  const close = (
    <button
      type="button"
      onClick={onClose}
      aria-label="Đóng thẻ phân tích da"
      className="absolute top-3 right-3 z-10 grid size-8 place-items-center rounded-full bg-white/90 text-muted-foreground shadow-sm hover:text-deep focus-visible:outline-2 focus-visible:outline-primary"
    >
      <X className="size-4" aria-hidden />
    </button>
  );
  const noteList = notes.length > 0 && (
    <ul className="space-y-1 text-xs leading-relaxed text-muted-foreground">
      {notes.map((n) => (
        <li key={n}>{n}</li>
      ))}
    </ul>
  );

  return (
    <section
      aria-label="Phân tích da"
      className="relative overflow-hidden rounded-[1.375rem] border border-border bg-white shadow-[0_10px_30px_-18px_rgba(166,30,77,0.35)]"
    >
      {close}

      {(phase.name === "analyzing" || phase.name === "failed") && (
        <div className="space-y-3 p-5 pr-14">
          <p className="text-sm font-semibold text-deep">Phân tích da từ ảnh của bạn</p>
          <ul className="flex flex-wrap gap-2" aria-label="Ảnh đã gửi">
            {photos.map((p, i) => (
              <li key={p.id} className="relative">
                {p.preview && (
                  // eslint-disable-next-line @next/next/no-img-element -- ảnh của khách, chỉ có trong trình duyệt
                  <img src={p.preview} alt={`Ảnh ${i + 1}: ${KIND_LABEL[p.kind]}`} className="size-20 rounded-xl object-cover" />
                )}
                <span className="absolute inset-x-1 bottom-1 truncate rounded-full bg-white/90 text-center text-[0.65rem] leading-4 font-semibold text-deep">
                  {KIND_LABEL[p.kind]}
                </span>
              </li>
            ))}
          </ul>
          {phase.name === "analyzing" ? (
            <p className="inline-flex items-center gap-2 text-sm text-deep" role="status">
              <LoaderCircle className="size-4 animate-spin text-primary" aria-hidden /> Đang tìm và khoanh nốt mụn, vết thâm…
            </p>
          ) : (
            <p role="alert" className="text-sm font-medium text-destructive">{phase.message}</p>
          )}
          {noteList}
        </div>
      )}

      {phase.name === "questions" && (
        <>
          <PhotoGallery analysis={phase.analysis} urls={urls} className="[&>div]:rounded-none [&_figcaption]:px-5" />
          <div className="space-y-4 px-5 pt-1 pb-5">
            {noteList}
            <div className="h-px bg-border" />
            <QuestionStepper questions={phase.analysis.question_items} busy={saving} onDone={(a) => finish(phase.analysis, a)} />
            <KeepPhotosChoice checked={keepPhotos} onChange={setKeepPhotos} disabled={saving} />
          </div>
        </>
      )}

      {phase.name === "done" && phase.analysis.result && (
        <Result
          analysis={phase.analysis}
          urls={urls}
          guest={guest}
          routine={routine}
          onRoutine={setRoutine}
          onBook={() => say(BOOKING_MESSAGE)}
          onBuilt={(next) => {
            setPhase({ name: "done", analysis: next });
            setRoutine("built");
            if (!guest) say("Mình đã xây dựng routine theo kết quả phân tích da. Bạn trình bày routine giúp mình nhé.", next.analysis_id);
          }}
        />
      )}
    </section>
  );
}

/** Thẻ kết quả dựng lại khi mở lại hội thoại: tải lần phân tích đã lưu (ảnh lấy từ máy chủ). Lần đó đã bị xoá thì không hiện gì. */
export function SavedSkinCard({ analysisId, guest }: { analysisId: string; guest: boolean }) {
  const [analysis, setAnalysis] = useState<SkinAnalysis | null>(null);
  const [routine, setRoutine] = useState<"idle" | "choose" | "built">("idle");
  useEffect(() => {
    let alive = true;
    getAnalysis(analysisId)
      .then((a) => {
        if (!alive || !a.result) return;
        setAnalysis(a);
        if (a.routine) setRoutine("built");
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [analysisId]);
  if (!analysis?.result) return null;
  return (
    <section
      aria-label="Phân tích da"
      className="relative overflow-hidden rounded-[1.375rem] border border-border bg-white shadow-[0_10px_30px_-18px_rgba(166,30,77,0.35)]"
    >
      <Result
        analysis={analysis}
        urls={analysis.photos.map((name) => (analysis.has_photo ? photoUrl(analysis.analysis_id, name) : null))}
        guest={guest}
        routine={routine}
        onRoutine={setRoutine}
        onBuilt={(next) => {
          setAnalysis(next);
          setRoutine("built");
        }}
      />
    </section>
  );
}

function Result({ analysis, urls, guest, routine, onRoutine, onBuilt, onBook }: {
  analysis: SkinAnalysis;
  /** Bấm "Đặt lịch khám da" ngay trong chat; không có thì mở trang chat với câu soạn sẵn. */
  onBook?: () => void;
  urls: (string | null)[];
  guest: boolean;
  routine: "idle" | "choose" | "built";
  onRoutine: (r: "idle" | "choose" | "built") => void;
  onBuilt: (next: SkinAnalysis) => void;
}) {
  const result = analysis.result!;
  const views = photoViews(analysis);
  const main = Math.max(0, analysis.photos.indexOf("front"));
  const totals = markTotals(views);
  const focus = focusOf(result, totals);
  const report = `/skin/report/${analysis.analysis_id}`;

  return (
    <div>
      <div className="grid sm:grid-cols-[12.5rem_1fr]">
        <MarkedPhoto src={urls[main] ?? null} view={views[main]} show={ALL_LAYERS} alt="Ảnh đã khoanh vùng" maxHeight="18rem" />
        <div className="space-y-3 p-5 pr-14">
          <p className="text-xs text-muted-foreground">
            Kết quả tham khảo từ {analysis.photos.length} ảnh: {analysis.photos.map((p) => photoLabel(p).toLowerCase()).join(", ")}
          </p>
          <h3 className="font-serif text-2xl leading-tight font-semibold text-balance text-deep sm:text-[1.7rem]">{result.display_type}</h3>
          <p className="rounded-2xl bg-blush px-4 py-3 text-sm leading-relaxed text-deep">
            <b className="text-secondary-foreground">{focus.head}</b>
            {focus.rest}
          </p>
        </div>
      </div>
      <div className="space-y-4 p-5">
        <MetricRows result={result} marks={marksMeasured(analysis) ? totals : null} />
        <PhotoNotes notes={result.capture?.notes ?? []} />
        {routine === "choose" ? (
          <RoutineBuilder compact analysisId={analysis.analysis_id} onBuilt={onBuilt} />
        ) : routine === "built" ? (
          <p className="flex items-center gap-2 text-sm text-deep">
            <Check className="size-4 text-emerald-600" aria-hidden /> Đã lên routine.{" "}
            <Link href={report} className="font-medium text-primary underline-offset-4 hover:underline">
              Xem từng bước
            </Link>
          </p>
        ) : (
          <div className="flex flex-wrap gap-2">
            <Button className="h-11 rounded-full px-5" onClick={() => onRoutine("choose")}>
              Lên routine cho tôi
            </Button>
            <Link href={report} className={buttonVariants({ variant: "outline", className: "h-11 rounded-full px-5" })}>
              Xem báo cáo đầy đủ
            </Link>
          </div>
        )}
        <CareNotice onBook={onBook} />
        {guest && <p className="text-xs text-muted-foreground">Đăng nhập để trợ lý nhận xét theo kết quả này và lịch sử da của bạn.</p>}
      </div>
    </div>
  );
}
