"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { StickToBottom, useStickToBottomContext } from "use-stick-to-bottom";
import { ArrowDown, CalendarHeart, Menu, PackageSearch, Sparkles, Sun, Workflow, X } from "lucide-react";
import { Composer } from "@/components/chat/composer";
import { ConfirmCard } from "@/components/chat/confirm-card";
import { MemoryDialog } from "@/components/chat/memory-dialog";
import { AssistantMessage, UserMessage } from "@/components/chat/message";
import { Sidebar, type ThreadSummary } from "@/components/chat/sidebar";
import { TracePanel } from "@/components/chat/trace-panel";
import { useChatStream } from "@/hooks/use-chat-stream";
import { ProductSearchCard } from "@/components/chat/product-search-card";
import { SavedSkinCard, SkinChatCard } from "@/components/chat/skin-chat-card";
import type { PreparedPhoto } from "@/lib/skin/photos";
import { isValidThreadId } from "@/lib/format";
import { GUEST_STARTERS, STARTERS } from "@/lib/labels";
import { readStoredThread, storeThread } from "@/lib/thread-storage";

type Props = {
  /** null for a guest. */
  customerId: string | null;
  /** null for a guest. */
  fullName: string | null;
  urlThread: string | null;
  prefill: string | null;
};

const EASE = [0.22, 1, 0.36, 1] as const;
const STARTER_ICONS = [Sparkles, Sun, PackageSearch, CalendarHeart];

const useIsClient = () =>
  useSyncExternalStore(
    () => () => {},
    () => true,
    () => false,
  );

export function ChatConsole(props: Props) {
  // sessionStorage only exists in the browser: render the console after hydration.
  const isClient = useIsClient();
  if (!isClient) {
    return <div className="chat-shell h-dvh" aria-busy="true" aria-label="Đang tải cuộc trò chuyện" />;
  }
  return (
    <MotionConfig reducedMotion="user">
      <Shell {...props} />
    </MotionConfig>
  );
}

const pillButton =
  "inline-flex h-9 items-center gap-1.5 rounded-full px-3 text-sm font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary aria-expanded:bg-muted aria-expanded:text-foreground";

/** Keeps the open conversation in sessionStorage and in the address bar (?thread=), so a reload reopens it. */
function rememberThread(customerId: string | null, id: string | null) {
  storeThread(customerId, id);
  const url = new URL(window.location.href);
  if (id) url.searchParams.set("thread", id);
  else url.searchParams.delete("thread");
  url.searchParams.delete("prefill");
  window.history.replaceState(null, "", url);
}

/** Sidebar, the conversation, and the optional trace tab. Opening another conversation remounts the conversation. */
function Shell({ customerId, fullName, urlThread, prefill }: Props) {
  const [session, setSession] = useState(() => ({
    nonce: 0,
    threadId: isValidThreadId(urlThread) ? urlThread : readStoredThread(customerId),
  }));
  const [activeId, setActiveId] = useState<string | null>(session.threadId);
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [busy, setBusy] = useState(false);
  const [navOpen, setNavOpen] = useState(false);
  const [traceOpen, setTraceOpen] = useState(false);
  const [memoryOpen, setMemoryOpen] = useState(false);

  const refreshThreads = useCallback(async () => {
    try {
      const res = await fetch("/api/chat/threads", { cache: "no-store" });
      if (res.ok) setThreads((await res.json()) as ThreadSummary[]);
    } catch {
      /* the list is a convenience: keep what we have */
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- loads the recent list once on mount
    void refreshThreads();
  }, [refreshThreads]);

  // A finished turn may have created or bumped a conversation.
  const wasBusy = useRef(false);
  useEffect(() => {
    if (wasBusy.current && !busy) void refreshThreads();
    wasBusy.current = busy;
  }, [busy, refreshThreads]);

  const onThreadId = useCallback(
    (id: string | null) => {
      rememberThread(customerId, id);
      setActiveId(id);
    },
    [customerId],
  );

  // A thread restored from sessionStorage gets its id back into the URL.
  useEffect(() => {
    if (session.nonce === 0 && session.threadId && !isValidThreadId(urlThread)) rememberThread(customerId, session.threadId);
  }, [session, urlThread, customerId]);

  const open = useCallback(
    (threadId: string | null) => {
      onThreadId(threadId);
      setSession((s) => ({ nonce: s.nonce + 1, threadId }));
      setNavOpen(false);
    },
    [onThreadId],
  );

  const removeThread = useCallback(
    async (id: string) => {
      setThreads((list) => list.filter((t) => t.thread_id !== id));
      await fetch(`/api/chat/threads/${encodeURIComponent(id)}`, { method: "DELETE" }).catch(() => null);
      if (id === activeId) open(null);
      void refreshThreads();
    },
    [activeId, open, refreshThreads],
  );

  const sidebar = (
    <Sidebar
      fullName={fullName}
      customerId={customerId}
      threads={threads}
      activeThreadId={activeId}
      busy={busy}
      onNewChat={() => open(null)}
      onOpenThread={open}
      onDeleteThread={removeThread}
      onOpenMemory={() => {
        setMemoryOpen(true);
        setNavOpen(false);
      }}
    />
  );
  const title = threads.find((t) => t.thread_id === activeId)?.title ?? null;

  return (
    <div className="chat-shell flex h-dvh overflow-hidden">
      <aside aria-label="Thanh bên" className="hidden shrink-0 lg:block">
        {sidebar}
      </aside>

      <AnimatePresence>
        {navOpen && (
          <>
            <motion.div
              key="nav-scrim"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setNavOpen(false)}
              className="fixed inset-0 z-40 bg-black/30 lg:hidden"
              aria-hidden
            />
            <motion.aside
              key="nav"
              aria-label="Thanh bên"
              initial={{ x: "-100%" }}
              animate={{ x: 0 }}
              exit={{ x: "-100%" }}
              transition={{ duration: 0.26, ease: EASE }}
              className="fixed inset-y-0 left-0 z-50 shadow-2xl lg:hidden"
            >
              {sidebar}
            </motion.aside>
          </>
        )}
      </AnimatePresence>

      <Conversation
        key={session.nonce}
        initialThreadId={session.threadId}
        firstName={fullName?.trim().split(/\s+/).at(-1) ?? null}
        guest={!customerId}
        title={title}
        prefill={session.nonce === 0 ? prefill : null}
        traceOpen={traceOpen}
        onToggleTrace={() => setTraceOpen((v) => !v)}
        onOpenNav={() => setNavOpen(true)}
        onThreadId={onThreadId}
        onBusy={setBusy}
      />

      <AnimatePresence>{memoryOpen && <MemoryDialog key="memory" onClose={() => setMemoryOpen(false)} />}</AnimatePresence>
    </div>
  );
}

function ScrollToLatest() {
  const { isAtBottom, scrollToBottom } = useStickToBottomContext();
  return (
    <AnimatePresence>
      {!isAtBottom && (
        <motion.button
          type="button"
          aria-label="Xuống tin mới nhất"
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: 8 }}
          transition={{ duration: 0.18 }}
          onClick={() => scrollToBottom()}
          className="absolute bottom-3 left-1/2 grid size-9 -translate-x-1/2 place-items-center rounded-full border border-border bg-white text-foreground shadow-md hover:text-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
        >
          <ArrowDown className="size-4" aria-hidden />
        </motion.button>
      )}
    </AnimatePresence>
  );
}

type ConversationProps = {
  initialThreadId: string | null;
  firstName: string | null;
  guest: boolean;
  title: string | null;
  prefill: string | null;
  traceOpen: boolean;
  onToggleTrace: () => void;
  onOpenNav: () => void;
  onThreadId: (id: string | null) => void;
  onBusy: (busy: boolean) => void;
};

function Conversation({
  initialThreadId,
  firstName,
  guest,
  title,
  prefill,
  traceOpen,
  onToggleTrace,
  onOpenNav,
  onThreadId,
  onBusy,
}: ConversationProps) {
  const { messages, pending, turn, busy, error, hydrating, send, decide } = useChatStream({ initialThreadId, onThreadId });
  // Ảnh khuôn mặt khách vừa gửi để phân tích da trong chat (mỗi lần gửi là một thẻ mới). `at`: thẻ đứng sau tin nhắn thứ
  // `at` của cuộc trò chuyện, các tin đến sau hiện bên dưới thẻ.
  const [skin, setSkin] = useState<{ key: number; photos: PreparedPhoto[]; at: number } | null>(null);
  // Ảnh sản phẩm khách vừa gửi để tìm trong kho; `question`: câu khách gõ kèm ảnh.
  const [productSearch, setProductSearch] = useState<{ key: number; photos: PreparedPhoto[]; question: string; at: number } | null>(null);
  /** Ảnh sản phẩm -> thẻ tìm sản phẩm (câu gõ kèm đi theo thẻ); các ảnh còn lại -> thẻ phân tích da (câu gõ kèm gửi như tin thường). */
  const attach = (photos: PreparedPhoto[], text: string) => {
    const products = photos.filter((p) => p.kind === "product");
    const others = photos.filter((p) => p.kind !== "product");
    const key = Date.now();
    if (others.length) setSkin({ key, photos: others, at: messages.length });
    if (products.length) setProductSearch({ key, photos: products, question: text, at: messages.length });
    else if (text) send(text);
  };

  useEffect(() => onBusy(busy), [busy, onBusy]);

  // Esc closes the trace tab.
  useEffect(() => {
    if (!traceOpen) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onToggleTrace();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [traceOpen, onToggleTrace]);

  const empty = messages.length === 0 && !busy && !pending && !hydrating && !error && !skin && !productSearch;
  // Một danh sách phẳng có khoá: thẻ phân tích da giữ nguyên trạng thái khi tin nhắn mới đến (React chỉ dời chỗ, không dựng lại).
  // Mở lại hội thoại: tin nhắn do thẻ Phân tích da gửi mang mã lần phân tích -> dựng lại thẻ kết quả ngay trước tin đó
  // (mỗi lần phân tích một thẻ, dù thẻ đã gửi nhiều tin).
  const rebuilt = new Set<string>();
  const log = messages.flatMap((m) => {
    const card = m.skinAnalysisId && !rebuilt.has(m.skinAnalysisId) ? m.skinAnalysisId : null;
    if (card) rebuilt.add(card);
    return [
      ...(card ? [<SavedSkinCard key={`saved-${card}`} analysisId={card} guest={guest} />] : []),
      m.role === "user" ? <UserMessage key={m.id} text={m.text} /> : <AssistantMessage key={m.id} message={m} busy={busy} onAsk={send} />,
    ];
  });
  if (productSearch) {
    log.splice(Math.min(productSearch.at, log.length), 0,
      <ProductSearchCard
        key={`product-${productSearch.key}`}
        photos={productSearch.photos}
        question={productSearch.question}
        busy={busy}
        onSend={send}
        onClose={() => setProductSearch(null)}
      />);
  }
  if (skin) {
    log.splice(Math.min(skin.at, log.length), 0,
      <SkinChatCard key={`skin-${skin.key}`} photos={skin.photos} guest={guest} busy={busy} onSend={send} onClose={() => setSkin(null)} />);
  }
  const starters = guest ? GUEST_STARTERS : STARTERS;

  return (
    <>
      <section aria-label="Cuộc trò chuyện" className="flex min-h-0 min-w-0 flex-1 flex-col">
        <div className="flex h-14 shrink-0 items-center gap-2 px-3 sm:px-4">
          <button type="button" aria-label="Mở thanh bên" onClick={onOpenNav} className={`${pillButton} px-2.5 lg:hidden`}>
            <Menu className="size-4" aria-hidden />
          </button>
          <h1 className="min-w-0 flex-1 truncate font-sans text-[0.95rem] font-semibold text-foreground">{empty ? "" : title}</h1>
          <button
            type="button"
            aria-expanded={traceOpen}
            aria-controls="trace-panel"
            onClick={onToggleTrace}
            className={pillButton}
          >
            <Workflow className="size-4" aria-hidden /> Luồng xử lý
          </button>
        </div>

        {empty ? (
          <div className="flex min-h-0 flex-1 flex-col items-center justify-center overflow-y-auto px-4 pb-[12dvh]">
            <motion.div
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.45, ease: EASE }}
              className="flex w-full max-w-[48rem] flex-col items-center gap-6"
            >
              <h2 className="text-center font-sans text-[1.75rem] leading-tight font-normal tracking-tight text-balance text-foreground sm:text-[2rem]">
                {firstName ? `Chào ${firstName}, hôm nay bạn cần tìm gì?` : "Chào bạn, hôm nay bạn cần tìm gì?"}
              </h2>
              <Composer variant="hero" busy={busy} hasPending={false} guest={guest} prefill={prefill ?? undefined} onSend={send} onAttach={attach} />
              <ul className="flex flex-wrap justify-center gap-2">
                {starters.map((s, i) => {
                  const Icon = STARTER_ICONS[i % STARTER_ICONS.length];
                  return (
                    <li key={s}>
                      <button
                        type="button"
                        onClick={() => send(s)}
                        className="inline-flex h-10 items-center gap-2 rounded-full border border-border bg-white px-3.5 text-sm text-foreground transition-colors hover:border-primary/45 hover:bg-muted focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                      >
                        <Icon className="size-4 shrink-0 text-primary" aria-hidden />
                        {s}
                      </button>
                    </li>
                  );
                })}
              </ul>
            </motion.div>
          </div>
        ) : (
          <>
            <StickToBottom className="relative min-h-0 flex-1" resize="smooth" initial="instant">
              <StickToBottom.Content
                role="log"
                aria-live="polite"
                aria-label="Nội dung cuộc trò chuyện"
                className="mx-auto w-full max-w-[48rem] space-y-6 px-4 pt-2 pb-8"
              >
                {hydrating && <p className="text-sm text-muted-foreground">Đang mở lại cuộc trò chuyện…</p>}

                {log}

                {pending && (
                  <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3, ease: EASE }}>
                    <ConfirmCard actions={pending} busy={busy} onDecide={decide} />
                  </motion.div>
                )}

                {error && (
                  <p role="alert" className="rounded-2xl border border-destructive/30 bg-destructive/5 px-4 py-2.5 text-sm text-destructive">
                    {error}
                  </p>
                )}
              </StickToBottom.Content>
              <ScrollToLatest />
            </StickToBottom>
            <div className="px-4">
              <Composer variant="dock" busy={busy} hasPending={!!pending} guest={guest} onSend={send} onAttach={attach} />
            </div>
          </>
        )}
      </section>

      <AnimatePresence>
        {traceOpen && (
          <>
            <motion.div
              key="trace-scrim"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.2 }}
              onClick={onToggleTrace}
              className="fixed inset-0 z-40 bg-black/30 xl:hidden"
              aria-hidden
            />
            <motion.aside
              key="trace"
              id="trace-panel"
              aria-label="Luồng xử lý"
              initial={{ x: 48, opacity: 0 }}
              animate={{ x: 0, opacity: 1 }}
              exit={{ x: 48, opacity: 0 }}
              transition={{ duration: 0.28, ease: EASE }}
              className="fixed inset-y-0 right-0 z-50 flex w-[min(23rem,94vw)] flex-col border-l border-border bg-white shadow-2xl xl:static xl:z-auto xl:shrink-0 xl:shadow-none"
            >
              <div className="flex h-14 shrink-0 items-center justify-between px-4">
                <h2 className="font-sans text-[0.95rem] font-semibold text-foreground">Luồng xử lý</h2>
                <button
                  type="button"
                  aria-label="Đóng"
                  onClick={onToggleTrace}
                  className="grid size-8 place-items-center rounded-full text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-primary"
                >
                  <X className="size-4" aria-hidden />
                </button>
              </div>
              <div className="min-h-0 flex-1 overflow-y-auto px-4 pb-6">
                <TracePanel turn={turn} busy={busy} />
              </div>
            </motion.aside>
          </>
        )}
      </AnimatePresence>
    </>
  );
}
