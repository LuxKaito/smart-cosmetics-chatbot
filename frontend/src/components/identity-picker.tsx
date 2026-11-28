"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowRight, UserRound, UsersRound } from "lucide-react";
import type { DemoCustomer } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { clearStoredThreads } from "@/lib/thread-storage";

type Props = { customers: DemoCustomer[]; next: string; demoUnavailable: boolean };

const cardBase =
  "group flex w-full flex-col gap-1 rounded-2xl border border-border bg-white p-4 text-left shadow-sm transition hover:-translate-y-0.5 hover:border-primary/60 hover:shadow-md focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary disabled:opacity-60";

export function IdentityPicker({ customers, next, demoUnavailable }: Props) {
  const router = useRouter();
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [customId, setCustomId] = useState("");

  async function login(customerId: string | null) {
    setBusyKey(customerId ?? "guest");
    setError(null);
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ customer_id: customerId }),
      });
      if (!res.ok) {
        const err = (await res.json().catch(() => null)) as { message?: string } | null;
        setError(err?.message ?? "Không đăng nhập được, bạn thử lại nhé.");
        setBusyKey(null);
        return;
      }
      clearStoredThreads();
      router.push(next);
      router.refresh();
    } catch {
      setError("Không kết nối được tới máy chủ. Bạn thử lại nhé.");
      setBusyKey(null);
    }
  }

  return (
    <section aria-label="Chọn khách hàng" className="mt-10">
      <ul className="grid gap-3 sm:grid-cols-2">
        {customers.map((c) => (
          <li key={c.customer_id}>
            <button
              type="button"
              className={cardBase}
              disabled={busyKey !== null}
              onClick={() => login(c.customer_id)}
            >
              <span className="flex items-center gap-2">
                <span className="grid size-9 place-items-center rounded-full bg-blush text-primary">
                  <UserRound className="size-4" aria-hidden />
                </span>
                <span className="font-serif text-lg font-semibold text-deep">{c.full_name}</span>
                <span className="ml-auto rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">
                  {c.customer_id}
                </span>
              </span>
              <span className="text-sm text-muted-foreground">{c.note}</span>
              <span className="mt-1 inline-flex items-center gap-1 text-sm font-medium text-primary">
                {busyKey === c.customer_id ? "Đang đăng nhập…" : "Vào trò chuyện"}
                <ArrowRight className="size-4 transition group-hover:translate-x-0.5" aria-hidden />
              </span>
            </button>
          </li>
        ))}
        <li>
          <button
            type="button"
            className={cardBase}
            disabled={busyKey !== null}
            onClick={() => login(null)}
          >
            <span className="flex items-center gap-2">
              <span className="grid size-9 place-items-center rounded-full bg-blush text-primary">
                <UsersRound className="size-4" aria-hidden />
              </span>
              <span className="font-serif text-lg font-semibold text-deep">Khách vãng lai</span>
            </span>
            <span className="text-sm text-muted-foreground">
              Chỉ hỏi về sản phẩm. Không có đơn hàng hay lịch hẹn.
            </span>
            <span className="mt-1 inline-flex items-center gap-1 text-sm font-medium text-primary">
              {busyKey === "guest" ? "Đang vào…" : "Vào trò chuyện"}
              <ArrowRight className="size-4 transition group-hover:translate-x-0.5" aria-hidden />
            </span>
          </button>
        </li>
      </ul>

      {demoUnavailable && (
        <p className="mt-4 text-center text-sm text-muted-foreground">
          Chưa tải được danh sách khách mẫu. Bạn nhập mã khách hàng bên dưới nhé.
        </p>
      )}

      <form
        className="mt-6 flex flex-col gap-2 rounded-2xl border border-border bg-white p-4 shadow-sm sm:flex-row sm:items-end"
        onSubmit={(e) => {
          e.preventDefault();
          const id = customId.trim().toUpperCase();
          if (id) login(id);
        }}
      >
        <div className="flex-1">
          <label htmlFor="customer-id" className="text-sm font-medium text-deep">
            Hoặc nhập mã khách hàng
          </label>
          <Input
            id="customer-id"
            className="mt-1.5 h-10 bg-white"
            placeholder="Ví dụ: KH0401"
            autoComplete="off"
            value={customId}
            onChange={(e) => setCustomId(e.target.value)}
            maxLength={32}
          />
        </div>
        <Button type="submit" size="lg" className="h-10 px-5" disabled={busyKey !== null || !customId.trim()}>
          Đăng nhập
        </Button>
      </form>

      {error && (
        <p role="alert" className="mt-3 text-center text-sm font-medium text-destructive">
          {error}
        </p>
      )}
    </section>
  );
}
