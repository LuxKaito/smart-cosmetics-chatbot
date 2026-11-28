"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { CircleCheck, MailCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { accountEmail, type EmailState } from "@/lib/account";

type Props = {
  /** Gọn hơn khi nằm trong thẻ xác nhận đặt lịch. */
  compact?: boolean;
  /** Báo cho nơi chứa biết trạng thái mới (ví dụ thẻ xác nhận cập nhật dòng "Thư gửi tới"). */
  onChange?: (state: EmailState) => void;
};

function mmss(seconds: number) {
  const s = Math.max(0, Math.round(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** Thêm, xác minh (mã 6 số gửi tới chính email đó), đổi và gỡ email nhận thư. */
export function EmailSettings({ compact = false, onChange }: Props) {
  const [state, setState] = useState<EmailState | null>(null);
  const [loadError, setLoadError] = useState("");
  const [editing, setEditing] = useState(false);
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loadedAt, setLoadedAt] = useState(0);
  const [now, setNow] = useState(0);
  const codeRef = useRef<HTMLInputElement>(null);

  const apply = useCallback(
    (next: EmailState) => {
      setState(next);
      setLoadedAt(Date.now());
      setNow(Date.now());
      onChange?.(next);
    },
    [onChange],
  );

  useEffect(() => {
    let alive = true;
    accountEmail.get().then((r) => {
      if (!alive) return;
      if (r.ok) apply(r.state);
      else setLoadError(r.message);
    });
    return () => {
      alive = false;
    };
  }, [apply]);

  // đồng hồ đếm ngược cho "Gửi lại mã" và hạn của mã
  const pending = state?.pending_email ?? null;
  useEffect(() => {
    if (!pending) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [pending]);

  const elapsed = (now - loadedAt) / 1000;
  const resendIn = Math.max(0, Math.ceil((state?.resend_in ?? 0) - elapsed));
  const expiresIn = Math.max(0, Math.ceil((state?.expires_in ?? 0) - elapsed));

  async function run(action: () => ReturnType<typeof accountEmail.get>, success = "") {
    setBusy(true);
    setError("");
    setNotice("");
    const r = await action();
    setBusy(false);
    if (!r.ok) {
      setError(r.message);
      return false;
    }
    apply(r.state);
    setNotice(success);
    return true;
  }

  async function sendCode(address: string) {
    if (await run(() => accountEmail.sendCode(address))) {
      setEditing(false);
      setCode("");
      setTimeout(() => codeRef.current?.focus(), 0);
    }
  }

  if (loadError) return <p className="text-sm text-destructive">{loadError}</p>;
  if (!state) return <p className="text-sm text-muted-foreground">Đang tải…</p>;

  const showForm = editing || (!state.email && !pending);
  const gap = compact ? "space-y-2" : "space-y-3";

  return (
    <div className={gap}>
      {state.email && !editing && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
          <span className="inline-flex min-w-0 items-center gap-1.5 font-medium text-deep">
            <CircleCheck className="size-4 shrink-0 text-emerald-600" aria-hidden />
            <span className="truncate">{state.email}</span>
          </span>
          <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700">Đã xác minh</span>
          {!pending && (
            <span className="flex gap-1">
              <Button size="sm" variant="ghost" disabled={busy} onClick={() => { setEditing(true); setEmail(""); setError(""); setNotice(""); }}>
                Đổi email
              </Button>
              {!compact && (
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={busy}
                  onClick={() => run(accountEmail.remove, "Đã gỡ email. Thư lịch hẹn sẽ không được gửi nữa.")}
                >
                  Gỡ
                </Button>
              )}
            </span>
          )}
        </div>
      )}

      {showForm && (
        <form
          className={gap}
          onSubmit={(e) => {
            e.preventDefault();
            sendCode(email);
          }}
        >
          <label htmlFor="notify-email" className="block text-sm font-medium text-deep">
            {state.email ? "Email mới" : "Email nhận thư"}
          </label>
          <div className="flex flex-wrap gap-2">
            <Input
              id="notify-email"
              type="email"
              inputMode="email"
              autoComplete="email"
              required
              maxLength={254}
              placeholder="ten@gmail.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              aria-invalid={error ? true : undefined}
              aria-describedby="notify-email-help"
              className="h-10 min-w-0 flex-1 basis-56 bg-white"
            />
            <Button type="submit" className="h-10 px-4" disabled={busy || !email.trim()}>
              Gửi mã
            </Button>
            {state.email && (
              <Button type="button" variant="ghost" className="h-10" disabled={busy} onClick={() => { setEditing(false); setError(""); }}>
                Huỷ
              </Button>
            )}
          </div>
          <p id="notify-email-help" className="text-xs text-muted-foreground">
            Chúng tôi gửi một mã 6 số tới email này để chắc đó là email của bạn.
            {state.email && " Email hiện tại vẫn nhận thư cho tới khi email mới được xác minh."}
          </p>
        </form>
      )}

      {pending && !editing && (
        <form
          className={`${gap} rounded-2xl border border-primary/30 bg-blush/40 p-3 sm:p-4`}
          onSubmit={(e) => {
            e.preventDefault();
            run(() => accountEmail.verify(code), "Đã xác minh email. Thư xác nhận lịch hẹn sẽ gửi tới địa chỉ này.").then((ok) => {
              if (!ok) codeRef.current?.select();
            });
          }}
        >
          <p className="flex items-start gap-2 text-sm">
            <MailCheck className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden />
            <span>
              Đã gửi mã tới <strong className="break-all">{pending}</strong>. Mở thư và nhập mã 6 số
              {expiresIn > 0 ? <> (còn {mmss(expiresIn)})</> : " (mã đã hết hạn, hãy gửi lại)"}.
            </span>
          </p>
          <label htmlFor="verify-code" className="sr-only">
            Mã xác minh 6 số
          </label>
          <div className="flex flex-wrap gap-2">
            <Input
              ref={codeRef}
              id="verify-code"
              inputMode="numeric"
              autoComplete="one-time-code"
              pattern="[0-9]{6}"
              maxLength={6}
              placeholder="123456"
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
              aria-invalid={error ? true : undefined}
              className="h-10 w-36 bg-white text-center font-mono text-lg tracking-[0.3em]"
            />
            <Button type="submit" className="h-10 px-4" disabled={busy || code.length !== 6}>
              Xác minh
            </Button>
          </div>
          <div className="flex flex-wrap gap-x-1 text-sm">
            <Button type="button" size="sm" variant="link" className="px-1" disabled={busy || resendIn > 0} onClick={() => sendCode(pending)}>
              {resendIn > 0 ? `Gửi lại mã sau ${resendIn} giây` : "Gửi lại mã"}
            </Button>
            <Button
              type="button"
              size="sm"
              variant="link"
              className="px-1"
              disabled={busy}
              onClick={async () => {
                if (await run(accountEmail.cancelPending)) {
                  setEditing(true);
                  setEmail(pending);
                }
              }}
            >
              Dùng email khác
            </Button>
          </div>
          <p className="text-xs text-muted-foreground">Không thấy thư? Xem thêm trong mục Thư rác hoặc Quảng cáo.</p>
        </form>
      )}

      <div aria-live="polite" className="text-sm">
        {error && (
          <p role="alert" className="text-destructive">
            {error}
          </p>
        )}
        {notice && <p className="text-emerald-700">{notice}</p>}
      </div>

      {state.delivery === "dry_run" && (
        <p className="text-xs text-muted-foreground">
          Chế độ thử: hệ thống chưa nối Gmail, thư được ghi vào thư mục backend/var/outbox thay vì gửi đi.
        </p>
      )}
    </div>
  );
}
