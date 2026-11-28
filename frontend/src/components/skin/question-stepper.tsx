"use client";

import { useState } from "react";
import { LoaderCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { QuestionItem } from "@/lib/skin/types";

/** Hỏi từng câu một (Câu 1 / 3): câu hỏi lớn, đáp án là các ô chọn xếp dọc, nút Quay lại / Tiếp; câu cuối là "Xem kết quả". */
export function QuestionStepper({ questions, busy, onDone }: {
  questions: QuestionItem[];
  busy: boolean;
  onDone: (answers: Record<string, string>) => void;
}) {
  const [step, setStep] = useState(0);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const q = questions[step];
  if (!q) return null;
  const last = step === questions.length - 1;
  const chosen = answers[q.id];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm text-muted-foreground">
          Câu {step + 1} / {questions.length} · ảnh chưa cho biết điều này
        </p>
        <div className="flex gap-1.5" aria-hidden>
          {questions.map((item, i) => (
            <span key={item.id} className={cn("h-1.5 w-7 rounded-full", i <= step ? "bg-primary" : "bg-muted")} />
          ))}
        </div>
      </div>
      <fieldset>
        <legend className="text-lg leading-snug font-semibold text-deep">{q.text}</legend>
        <div className="mt-3 grid gap-2" role="radiogroup" aria-label={q.text}>
          {q.options.map((o) => {
            const on = chosen === o.value;
            return (
              <button
                key={o.value}
                type="button"
                role="radio"
                aria-checked={on}
                onClick={() => setAnswers((a) => ({ ...a, [q.id]: o.value }))}
                className={cn(
                  "flex items-center gap-3 rounded-2xl border-[1.5px] px-4 py-3 text-left text-[0.95rem] transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary",
                  on ? "border-primary bg-blush font-semibold text-deep" : "border-border bg-white text-deep hover:border-primary/50",
                )}
              >
                <span className={cn("size-[18px] shrink-0 rounded-full border-2", on ? "border-[5px] border-primary" : "border-input")} aria-hidden />
                {o.label}
              </button>
            );
          })}
        </div>
      </fieldset>
      <div className="flex items-center justify-between">
        {step > 0 ? (
          <Button variant="ghost" className="h-10 rounded-full px-4" onClick={() => setStep((s) => s - 1)}>
            Quay lại
          </Button>
        ) : (
          <span />
        )}
        <Button
          className="h-11 rounded-full px-6"
          disabled={!chosen || busy}
          onClick={() => (last ? onDone(answers) : setStep((s) => s + 1))}
        >
          {busy && <LoaderCircle className="animate-spin" aria-hidden />} {last ? "Xem kết quả" : "Tiếp"}
        </Button>
      </div>
    </div>
  );
}
