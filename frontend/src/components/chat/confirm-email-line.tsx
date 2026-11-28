"use client";

import { useEffect, useState } from "react";
import { Mail, MailWarning } from "lucide-react";
import { Button } from "@/components/ui/button";
import { EmailSettings } from "@/components/account/email-settings";
import { accountEmail, type EmailState } from "@/lib/account";

/** Dòng "thư sẽ gửi tới đâu" trong thẻ xác nhận lịch hẹn; khách thêm / đổi email ngay tại chỗ, không đi qua trợ lý AI. */
export function ConfirmEmailLine() {
  const [state, setState] = useState<EmailState | null>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let alive = true;
    accountEmail.get().then((r) => alive && r.ok && setState(r.state));
    return () => {
      alive = false;
    };
  }, []);

  if (!state) return null; // khách vãng lai / chưa tải xong: không hiện gì

  return (
    <div className="mt-3 rounded-xl border border-border bg-muted/40 px-3 py-2.5 text-sm">
      {open ? (
        <div className="space-y-2">
          <EmailSettings compact onChange={setState} />
          <Button size="sm" variant="ghost" onClick={() => setOpen(false)}>
            Xong
          </Button>
        </div>
      ) : state.email ? (
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <Mail className="size-4 shrink-0 text-primary" aria-hidden />
          <span>
            Thư xác nhận sẽ gửi tới <strong className="break-all">{state.email}</strong>
          </span>
          <Button size="sm" variant="link" className="px-1" onClick={() => setOpen(true)}>
            Đổi
          </Button>
        </p>
      ) : (
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <MailWarning className="size-4 shrink-0 text-amber-600" aria-hidden />
          <span>Bạn chưa có email nhận thư nên sẽ không có thư xác nhận.</span>
          <Button size="sm" variant="link" className="px-1" onClick={() => setOpen(true)}>
            Thêm email
          </Button>
        </p>
      )}
    </div>
  );
}
