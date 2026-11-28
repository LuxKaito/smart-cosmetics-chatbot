"use client";

import Link from "next/link";
import { useState } from "react";
import { motion } from "motion/react";
import { CalendarHeart, Check, Copy } from "lucide-react";
import { AddToCalendar } from "@/components/appointments/add-to-calendar";
import { Markdown } from "@/components/chat/markdown";
import { ProductShelf } from "@/components/chat/product-shelf";
import { ToolTimeline } from "@/components/chat/tool-timeline";
import type { ChatMessage } from "@/hooks/use-chat-stream";

const EASE = [0.22, 1, 0.36, 1] as const;

export function UserMessage({ text }: { text: string }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.22, ease: EASE }}
      className="flex justify-end"
    >
      <p className="max-w-[85%] rounded-[1.375rem] bg-muted px-4 py-2.5 text-base leading-[1.625rem] whitespace-pre-wrap text-foreground sm:max-w-[75%]">
        {text}
      </p>
    </motion.div>
  );
}

function CopyAnswer({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      aria-label={copied ? "Đã chép" : "Chép câu trả lời"}
      title={copied ? "Đã chép" : "Chép câu trả lời"}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        } catch {
          /* clipboard unavailable: nothing to do */
        }
      }}
      className="grid size-7 place-items-center rounded-full text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-primary"
    >
      {copied ? <Check className="size-3.5" aria-hidden /> : <Copy className="size-3.5" aria-hidden />}
    </button>
  );
}

type Props = {
  message: ChatMessage;
  busy: boolean;
  onAsk: (text: string) => void;
};

const BOOKING_TOOLS = new Set(["book_consultation", "reschedule_my_consultation"]);
const APPOINTMENT_ID = /LB-\d{8}-\d{3}/;

/** The appointment a turn has just booked or moved: the tool ran and the answer names its code. */
function bookedAppointment(message: ChatMessage): string | null {
  const booked = message.steps?.some((s) => BOOKING_TOOLS.has(s.name) && s.status === "ok");
  return booked ? (message.text.match(APPOINTMENT_ID)?.[0] ?? null) : null;
}

/** Steps, then the answer as plain text on the page (no bubble), then the products it names. */
export function AssistantMessage({ message, busy, onAsk }: Props) {
  const working = message.phase !== "done";
  const writing = message.phase === "streaming";
  const appointmentId = working ? null : bookedAppointment(message);

  return (
    <div>
      <div className="min-w-0 space-y-3">
        <ToolTimeline steps={message.steps ?? []} working={working} writing={writing} totalMs={message.ms} />

        {message.text && (
          <div className={`text-base leading-[1.625rem] text-foreground ${writing ? "answer-streaming" : ""}`}>
            <Markdown>{message.text}</Markdown>
          </div>
        )}

        {!working && message.products && message.products.length > 0 && (
          <ProductShelf products={message.products} busy={busy} onAsk={onAsk} />
        )}

        {appointmentId && (
          <div className="flex flex-wrap items-start gap-2.5">
            <AddToCalendar
              appointmentId={appointmentId}
              className="inline-flex h-10 items-center gap-2 rounded-full bg-primary px-4 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/85 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
            />
            <Link
              href={`/appointments/${appointmentId}`}
              className="inline-flex h-10 items-center gap-2 rounded-full border border-border bg-white px-4 text-sm font-medium text-deep transition-colors hover:border-primary/60 hover:text-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
            >
              <CalendarHeart className="size-4" aria-hidden /> Xem lịch hẹn
            </Link>
          </div>
        )}

        {!working && message.text && (
          <div className="-ml-1.5 flex items-center">
            <CopyAnswer text={message.text} />
          </div>
        )}
      </div>
    </div>
  );
}
