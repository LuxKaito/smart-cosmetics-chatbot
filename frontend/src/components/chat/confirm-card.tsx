"use client";

import { useState } from "react";
import { CalendarCheck2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import type { PendingAction } from "@/lib/sse";
import { Markdown } from "@/components/chat/markdown";
import { ConfirmEmailLine } from "@/components/chat/confirm-email-line";

// Thao tác lịch hẹn: thẻ cho biết thư xác nhận sẽ gửi tới đâu (hoặc chưa có email nhận thư).
const MAIL_ACTIONS = new Set(["book_consultation", "reschedule_my_consultation", "cancel_my_consultation"]);

type Props = {
  actions: PendingAction[];
  busy: boolean;
  onDecide: (decision: "approve" | "reject", message?: string) => void;
};

export function ConfirmCard({ actions, busy, onDecide }: Props) {
  const [rejecting, setRejecting] = useState(false);
  const [message, setMessage] = useState("");

  return (
    <section
      aria-label="Cần bạn xác nhận"
      className="rounded-2xl border border-primary/40 bg-white p-4 shadow-[0_8px_24px_-12px_rgba(214,51,108,0.35)] sm:p-5"
    >
      <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-primary">
        <CalendarCheck2 className="size-4" aria-hidden /> Cần bạn xác nhận
      </div>
      <div className="text-[0.95rem] leading-relaxed">
        {actions.map((a, i) => (
          <Markdown key={`${a.name}-${i}`}>{a.description}</Markdown>
        ))}
      </div>
      {actions.some((a) => MAIL_ACTIONS.has(a.name)) && <ConfirmEmailLine />}

      {rejecting ? (
        <form
          className="mt-4 space-y-2"
          onSubmit={(e) => {
            e.preventDefault();
            onDecide("reject", message);
          }}
        >
          <label htmlFor="reject-message" className="text-sm font-medium text-deep">
            Bạn muốn đổi điều gì?
          </label>
          <Textarea
            id="reject-message"
            autoFocus
            rows={2}
            maxLength={500}
            placeholder="Ví dụ: đổi sang 15h, hoặc chọn ngày khác"
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            className="bg-white"
          />
          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={busy}>
              Gửi yêu cầu đổi
            </Button>
            <Button type="button" variant="ghost" disabled={busy} onClick={() => setRejecting(false)}>
              Quay lại
            </Button>
          </div>
        </form>
      ) : (
        <div className="mt-4 flex flex-wrap gap-2">
          <Button size="lg" className="h-10 px-5" disabled={busy} onClick={() => onDecide("approve")}>
            Xác nhận
          </Button>
          <Button
            size="lg"
            variant="outline"
            className="h-10 px-5"
            disabled={busy}
            onClick={() => setRejecting(true)}
          >
            Chưa, để mình đổi
          </Button>
        </div>
      )}
    </section>
  );
}
