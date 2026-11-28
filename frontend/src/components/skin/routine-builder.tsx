"use client";

import { useState } from "react";
import { LoaderCircle, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { buildRoutine, SkinApiError } from "@/lib/skin/api";
import type { SkinAnalysis } from "@/lib/skin/types";

const BUDGETS: { value: number | null; label: string }[] = [
  { value: null, label: "Không giới hạn" },
  { value: 200_000, label: "Dưới 200.000đ" },
  { value: 400_000, label: "Dưới 400.000đ" },
  { value: 700_000, label: "Dưới 700.000đ" },
];

/** "Bạn có muốn xây dựng routine không?" — chọn ngân sách mỗi sản phẩm rồi bấm; dùng chung cho trang kết quả và thẻ trong chat.
 *  `rebuild`: đã có routine, khách muốn dựng lại với ngân sách khác. */
export function RoutineBuilder({ analysisId, onBuilt, compact = false, rebuild = false, initialBudget = null }: {
  analysisId: string;
  onBuilt: (analysis: SkinAnalysis) => void;
  compact?: boolean;
  rebuild?: boolean;
  initialBudget?: number | null;
}) {
  const [budget, setBudget] = useState<number | null>(initialBudget);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function build() {
    setBusy(true);
    setError(null);
    try {
      onBuilt(await buildRoutine(analysisId, budget));
    } catch (e) {
      setError(e instanceof SkinApiError ? e.message : "Chưa xây dựng được routine. Bạn thử lại nhé.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={cn(compact ? "space-y-3" : "space-y-4")}>
      <fieldset>
        <legend className={cn("font-medium text-deep", compact ? "text-sm" : "")}>Ngân sách cho mỗi sản phẩm</legend>
        <div className="mt-2 flex flex-wrap gap-2">
          {BUDGETS.map((b) => (
            <button
              key={b.label}
              type="button"
              aria-pressed={budget === b.value}
              onClick={() => setBudget(b.value)}
              className={cn(
                "rounded-full border px-3.5 py-1.5 text-sm transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary",
                budget === b.value ? "border-primary bg-primary text-primary-foreground" : "border-input bg-white text-deep hover:border-primary/60",
              )}
            >
              {b.label}
            </button>
          ))}
        </div>
      </fieldset>
      {error && <p role="alert" className="text-sm font-medium text-destructive">{error}</p>}
      <Button onClick={build} disabled={busy} className={cn("rounded-full", compact ? "h-10 px-4" : "h-11 px-6 text-base")}>
        {busy ? <LoaderCircle className="animate-spin" aria-hidden /> : <Sparkles aria-hidden />}
        {rebuild ? "Dựng lại routine" : "Xây dựng routine cho tôi"}
      </Button>
    </div>
  );
}
