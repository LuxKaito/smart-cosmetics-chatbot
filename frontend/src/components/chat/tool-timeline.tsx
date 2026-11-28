"use client";

import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Check, ChevronDown, TriangleAlert } from "lucide-react";
import type { ToolRun } from "@/hooks/use-chat-stream";
import { formatDuration } from "@/lib/format";
import { toolDetail, toolLabel } from "@/lib/labels";

type Props = {
  steps: ToolRun[];
  /** The turn is still running (looking things up or writing). */
  working: boolean;
  /** Text has started to arrive. */
  writing: boolean;
  totalMs?: number;
};

const EASE = [0.22, 1, 0.36, 1] as const;

function StepMark({ status }: { status: ToolRun["status"] | "writing" }) {
  if (status === "ok") {
    return (
      <motion.span
        initial={{ scale: 0.4, opacity: 0 }}
        animate={{ scale: 1, opacity: 1 }}
        transition={{ type: "spring", stiffness: 520, damping: 22 }}
        className="grid size-5 place-items-center rounded-full bg-primary text-primary-foreground"
      >
        <Check className="size-3" strokeWidth={3} aria-hidden />
      </motion.span>
    );
  }
  if (status === "failed") {
    return (
      <span className="grid size-5 place-items-center rounded-full bg-destructive/10 text-destructive">
        <TriangleAlert className="size-3" aria-hidden />
      </span>
    );
  }
  return (
    <span className="relative grid size-5 place-items-center" aria-hidden>
      <span className="absolute inset-0 animate-spin rounded-full border-2 border-primary/20 border-t-primary" />
      <span className="size-1.5 rounded-full bg-primary" />
    </span>
  );
}

/**
 * What the assistant did before answering, one line per lookup, in the order it happened.
 * Open while the turn runs; folds to a one-line summary once the answer is in, and reopens on click.
 */
export function ToolTimeline({ steps, working, writing, totalMs }: Props) {
  // Open while looking things up, folded once the answer starts; a click overrides either.
  const [choice, setChoice] = useState<boolean | null>(null);
  const open = choice ?? (working && !writing);

  if (steps.length === 0) {
    return working && !writing ? (
      <p role="status" className="text-shimmer text-[0.95rem] font-medium">
        Đang nghĩ…
      </p>
    ) : null;
  }

  const running = steps.some((s) => s.status === "running");
  const lookupMs = steps.reduce((sum, s) => sum + (s.ms ?? 0), 0);
  const summary = working && !writing
    ? running
      ? "Đang tra cứu…"
      : "Đang viết câu trả lời…"
    : `Đã tra cứu ${steps.length} bước${lookupMs >= 100 ? ` trong ${formatDuration(lookupMs)}` : ""}`;

  return (
    <div className="text-sm">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setChoice(!open)}
        className="group -ml-1.5 inline-flex items-center gap-1.5 rounded-full px-1.5 py-1 text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
      >
        <span className={working && !writing ? "text-shimmer font-medium" : "font-medium"}>{summary}</span>
        <ChevronDown
          className={`size-4 transition-transform duration-200 ${open ? "rotate-180" : ""}`}
          aria-hidden
        />
      </button>

      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            key="steps"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.28, ease: EASE }}
            className="overflow-hidden"
          >
            <ol className="relative mt-1.5 space-y-2.5 pb-1 pl-0.5">
              {/* the thread the steps hang on */}
              <span className="absolute top-2.5 bottom-3 left-[0.6875rem] w-px bg-border" aria-hidden />
              {steps.map((step) => {
                const detail = toolDetail(step.args);
                return (
                  <motion.li
                    key={step.id}
                    initial={{ opacity: 0, y: 6 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.25, ease: EASE }}
                    className="relative flex items-start gap-2.5"
                  >
                    <span className="relative z-10 mt-px rounded-full bg-background">
                      <StepMark status={step.status} />
                    </span>
                    <span className="min-w-0 flex-1 leading-5">
                      <span className={step.status === "running" ? "text-shimmer font-medium" : "font-medium text-foreground"}>
                        {toolLabel(step.name)}
                      </span>
                      {detail && <span className="text-muted-foreground">: {detail}</span>}
                      {step.status === "failed" && <span className="text-destructive"> (không lấy được)</span>}
                    </span>
                    {step.ms !== undefined && step.ms >= 100 && (
                      <span className="shrink-0 pt-px text-xs text-muted-foreground tabular-nums">
                        {formatDuration(step.ms)}
                      </span>
                    )}
                  </motion.li>
                );
              })}
              {working && !writing && !running && (
                <motion.li
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.25, ease: EASE }}
                  className="relative flex items-center gap-2.5"
                >
                  <span className="relative z-10 rounded-full bg-background">
                    <StepMark status="writing" />
                  </span>
                  <span className="text-shimmer font-medium">Viết câu trả lời</span>
                </motion.li>
              )}
            </ol>
            {!working && totalMs !== undefined && (
              <p className="mt-1 pl-8 text-xs text-muted-foreground">Cả lượt mất {formatDuration(totalMs)}.</p>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
