"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowLeftRight, BookHeart, CalendarHeart, MessageCircle, ScanFace, SquarePen, Trash2 } from "lucide-react";
import { clearStoredThreads } from "@/lib/thread-storage";

export type ThreadSummary = { thread_id: string; title: string; updated_at: string };

type Props = {
  /** Full name, or null for a guest. */
  fullName: string | null;
  customerId: string | null;
  threads: ThreadSummary[];
  activeThreadId: string | null;
  busy: boolean;
  onNewChat: () => void;
  onOpenThread: (id: string) => void;
  onDeleteThread: (id: string) => void;
  onOpenMemory: () => void;
};

const row =
  "flex h-9 w-full items-center gap-2.5 rounded-[10px] px-2.5 text-left text-sm text-foreground transition-colors hover:bg-black/[0.045] focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-primary";

/** The frame every chat app shares: new chat, the shop's other pages, recent conversations, who you are. */
export function Sidebar({
  fullName,
  customerId,
  threads,
  activeThreadId,
  busy,
  onNewChat,
  onOpenThread,
  onDeleteThread,
  onOpenMemory,
}: Props) {
  const router = useRouter();
  const [leaving, setLeaving] = useState(false);

  async function switchCustomer() {
    setLeaving(true);
    try {
      await fetch("/api/auth/logout", { method: "POST" });
    } finally {
      clearStoredThreads();
      router.push("/");
      router.refresh();
    }
  }

  const initial = (fullName?.trim().split(/\s+/).at(-1) ?? "K").charAt(0).toUpperCase();

  return (
    <div className="flex h-full w-[17rem] flex-col gap-0.5 bg-sidebar px-3 pt-3.5 pb-3">
      <Link href="/" aria-label="LuxBerry Beauty — trang chủ" className="mx-1.5 mb-3 self-start rounded-md">
        <Image src="/brand/logo-luxberry-480.png" alt="LuxBerry Beauty" width={480} height={131} preload className="h-8 w-auto" />
      </Link>

      <button
        type="button"
        onClick={onNewChat}
        className={`${row} mb-2 border border-border bg-white font-medium shadow-[0_1px_1px_rgba(0,0,0,0.03)] hover:bg-white hover:border-primary/40`}
      >
        <SquarePen className="size-4" aria-hidden /> Trò chuyện mới
      </button>

      <nav aria-label="Điều hướng chính" className="flex flex-col gap-0.5">
        <span aria-current="page" className={`${row} bg-black/[0.045] font-medium`}>
          <MessageCircle className="size-4" aria-hidden /> Trò chuyện
        </span>
        <Link href="/skin" className={row}>
          <ScanFace className="size-4" aria-hidden /> Phân tích da
        </Link>
        <Link href="/appointments" className={row}>
          <CalendarHeart className="size-4" aria-hidden /> Lịch hẹn
        </Link>
        {customerId && (
          <button type="button" onClick={onOpenMemory} className={row}>
            <BookHeart className="size-4" aria-hidden /> Ghi nhớ của bạn
          </button>
        )}
      </nav>

      <h2 className="px-2.5 pt-4 pb-1 font-sans text-xs font-normal text-muted-foreground">Gần đây</h2>
      <ul className="-mx-1 min-h-0 flex-1 overflow-y-auto px-1">
        {threads.length === 0 && (
          <li className="px-2.5 py-1 text-sm text-muted-foreground">Chưa có cuộc trò chuyện nào.</li>
        )}
        {threads.map((t) => {
          const active = t.thread_id === activeThreadId;
          return (
            <li key={t.thread_id} className="group/thread relative">
              <button
                type="button"
                title={t.title}
                aria-current={active ? "true" : undefined}
                disabled={busy && !active}
                onClick={() => onOpenThread(t.thread_id)}
                className={`${row} pr-8 disabled:opacity-50 ${active ? "bg-black/[0.045] font-medium" : ""}`}
              >
                <span className="truncate">{t.title}</span>
              </button>
              <button
                type="button"
                aria-label={`Xoá cuộc trò chuyện "${t.title}"`}
                title="Xoá"
                disabled={busy}
                onClick={() => onDeleteThread(t.thread_id)}
                className="absolute top-1 right-1 grid size-7 place-items-center rounded-md text-muted-foreground opacity-0 transition-opacity group-hover/thread:opacity-100 hover:bg-white hover:text-destructive focus-visible:opacity-100 focus-visible:outline-2 focus-visible:outline-primary disabled:pointer-events-none"
              >
                <Trash2 className="size-3.5" aria-hidden />
              </button>
            </li>
          );
        })}
      </ul>

      <div className="mt-2 flex items-center gap-2.5 border-t border-border px-1.5 pt-3">
        <span className="grid size-8 shrink-0 place-items-center rounded-full bg-primary text-[0.8rem] font-semibold text-primary-foreground">
          {initial}
        </span>
        <span className="min-w-0 flex-1 leading-tight">
          <span className="block truncate text-sm font-semibold">{fullName ?? "Khách vãng lai"}</span>
          <span className="block text-xs text-muted-foreground">{customerId ?? "Chưa đăng nhập"}</span>
        </span>
        <button
          type="button"
          onClick={switchCustomer}
          disabled={leaving}
          aria-label="Đổi khách"
          title="Đổi khách"
          className="grid size-8 shrink-0 place-items-center rounded-full text-muted-foreground transition-colors hover:bg-black/[0.045] hover:text-foreground focus-visible:outline-2 focus-visible:outline-primary disabled:opacity-50"
        >
          <ArrowLeftRight className="size-4" aria-hidden />
        </button>
      </div>
    </div>
  );
}
