"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import type { ThreadView } from "@/lib/api";
import {
  ApiRequestError,
  streamEvents,
  type ChatEvent,
  type PendingAction,
  type ProductCard,
} from "@/lib/sse";
import { isValidThreadId } from "@/lib/format";

export type ToolRun = {
  id: string;
  name: string;
  args: Record<string, unknown>;
  status: "running" | "ok" | "failed";
  ms?: number;
};

/**
 * An assistant message exists from the moment the turn starts, so the steps it took, its text and its product
 * cards stay together and stay on screen after the next turn begins.
 */
export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  text: string;
  steps?: ToolRun[];
  products?: ProductCard[];
  /** working: no text yet · streaming: text arriving · done */
  phase?: "working" | "streaming" | "done";
  /** Whole-turn duration, once known. */
  ms?: number;
  /** A message sent by the skin-analysis card (from the saved thread): the card is rebuilt from this analysis. */
  skinAnalysisId?: string;
};

type FinalData = Extract<ChatEvent, { event: "final" }>["data"];

/** Everything the activity line and the inspector show about one turn. */
export type TurnState = {
  guard: { tier: 1 | 2; group: string } | null;
  tools: ToolRun[];
  evaluators: { kind: "grade" | "critique"; verdict: string }[];
  final: FinalData | null;
  interrupted: boolean;
  startedAt: number;
  receivingTokens: boolean;
};

const newTurn = (): TurnState => ({
  guard: null,
  tools: [],
  evaluators: [],
  final: null,
  interrupted: false,
  startedAt: Date.now(),
  receivingTokens: false,
});

/** ThreadView message plus the product cards the API attaches (see docs/api.md). */
type HydratedMessage = ThreadView["messages"][number] & { products?: ProductCard[] };

let counter = 0;
const nextId = () => `m${Date.now().toString(36)}${counter++}`;

type Options = {
  initialThreadId: string | null;
  onThreadId: (id: string | null) => void;
};

export function useChatStream({ initialThreadId, onThreadId }: Options) {
  const [threadId, setThreadId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [pending, setPending] = useState<PendingAction[] | null>(null);
  const [turn, setTurn] = useState<TurnState | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [hydrating, setHydrating] = useState(isValidThreadId(initialThreadId));

  const router = useRouter();
  const abortRef = useRef<AbortController | null>(null);
  const threadRef = useRef<string | null>(null);
  const onThreadIdRef = useRef(onThreadId);
  useEffect(() => {
    onThreadIdRef.current = onThreadId;
  });

  const adoptThread = useCallback((id: string | null) => {
    threadRef.current = id;
    setThreadId(id);
    onThreadIdRef.current(id);
  }, []);

  // Restore the conversation (and a pending confirmation card) after a reload.
  useEffect(() => {
    if (!isValidThreadId(initialThreadId)) return;
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch(`/api/chat/threads/${initialThreadId}`, { cache: "no-store" });
        if (cancelled) return;
        if (res.status === 401) {
          router.replace("/?next=/chat");
          return;
        }
        if (!res.ok) {
          // THREAD_NOT_FOUND: the id is unknown (or belongs to someone else): start clean.
          adoptThread(null);
          return;
        }
        const view = (await res.json()) as ThreadView;
        if (cancelled) return;
        threadRef.current = view.thread_id;
        setThreadId(view.thread_id);
        setMessages(
          (view.messages as HydratedMessage[]).map((m) => ({
            id: nextId(),
            role: m.role,
            text: m.text,
            phase: "done" as const,
            steps: m.tool_calls?.map((t, i) => ({
              id: `h${i}`,
              name: t.name,
              args: t.args as Record<string, unknown>,
              status: "ok" as const,
            })),
            products: m.products,
            skinAnalysisId: m.skin_analysis_id ?? undefined,
          })),
        );
        setPending(view.pending?.actions ?? null);
      } catch {
        if (!cancelled) setError("Không tải lại được cuộc trò chuyện. Bạn thử tải lại trang nhé.");
      } finally {
        if (!cancelled) setHydrating(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [initialThreadId, adoptThread, router]);

  useEffect(() => () => abortRef.current?.abort(), []);

  const run = useCallback(
    async (url: string, body: unknown, userText?: string) => {
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      setBusy(true);
      setError(null);
      setPending(null);
      setTurn(newTurn());

      const assistantId = nextId();
      setMessages((prev) => [
        ...prev,
        ...(userText ? [{ id: nextId(), role: "user" as const, text: userText }] : []),
        { id: assistantId, role: "assistant" as const, text: "", steps: [], phase: "working" as const },
      ]);

      const patchTurn = (fn: (t: TurnState) => TurnState) => setTurn((t) => (t ? fn(t) : t));
      const patchMessage = (fn: (m: ChatMessage) => ChatMessage) =>
        setMessages((prev) => prev.map((m) => (m.id === assistantId ? fn(m) : m)));
      /** A turn that produced nothing to show (a confirmation card, an error) leaves no empty message behind. */
      const settle = () =>
        setMessages((prev) =>
          prev.flatMap((m) => {
            if (m.id !== assistantId) return [m];
            if (!m.text && !m.steps?.length) return [];
            return [{ ...m, phase: "done" as const }];
          }),
        );

      try {
        for await (const ev of streamEvents(url, body, controller.signal)) {
          switch (ev.event) {
            case "meta":
              adoptThread(ev.data.thread_id);
              break;
            case "guard":
              patchTurn((t) => ({ ...t, guard: ev.data }));
              break;
            case "tool_start": {
              const step: ToolRun = { ...ev.data, status: "running" };
              patchTurn((t) => ({ ...t, tools: [...t.tools, step] }));
              patchMessage((m) => ({ ...m, steps: [...(m.steps ?? []), step] }));
              break;
            }
            case "tool_end": {
              const finish = (x: ToolRun): ToolRun =>
                x.id === ev.data.id ? { ...x, status: ev.data.ok ? "ok" : "failed", ms: ev.data.ms } : x;
              patchTurn((t) => ({ ...t, tools: t.tools.map(finish) }));
              patchMessage((m) => ({ ...m, steps: m.steps?.map(finish) }));
              break;
            }
            case "evaluator":
              patchTurn((t) => ({ ...t, evaluators: [...t.evaluators, ev.data] }));
              break;
            case "interrupt":
              setPending(ev.data.actions);
              patchTurn((t) => ({ ...t, interrupted: true }));
              break;
            case "token":
              patchTurn((t) => ({ ...t, receivingTokens: true }));
              patchMessage((m) => ({ ...m, text: m.text + ev.data.text, phase: "streaming" }));
              break;
            case "products":
              patchMessage((m) => ({ ...m, products: ev.data.items }));
              break;
            case "final":
              patchMessage((m) => ({
                ...m,
                text: ev.data.interrupted ? m.text : ev.data.answer,
                ms: ev.data.ms,
              }));
              patchTurn((t) => ({ ...t, final: ev.data, receivingTokens: false }));
              break;
            case "error":
              setError(ev.data.message);
              break;
          }
        }
      } catch (e) {
        if (controller.signal.aborted) return;
        if (e instanceof ApiRequestError) {
          if (e.status === 401) {
            router.replace("/?next=/chat");
            return;
          }
          setError(e.message);
        } else {
          setError("Mất kết nối với máy chủ tư vấn. Bạn thử gửi lại nhé.");
        }
      } finally {
        settle();
        if (abortRef.current === controller) setBusy(false);
      }
    },
    [adoptThread, router],
  );

  const send = useCallback(
    (text: string, skinAnalysisId?: string) => {
      const message = text.trim();
      if (!message || busy) return;
      return run("/api/chat/stream", { message, thread_id: threadRef.current, skin_analysis_id: skinAnalysisId ?? null }, message);
    },
    [busy, run],
  );

  const decide = useCallback(
    (decision: "approve" | "reject", message?: string) => {
      const id = threadRef.current;
      if (!id || busy) return;
      const text = message?.trim();
      return run(
        `/api/chat/threads/${id}/decision`,
        { decision, message: text || null },
        decision === "reject" && text ? text : undefined,
      );
    },
    [busy, run],
  );

  const reset = useCallback(() => {
    abortRef.current?.abort();
    setMessages([]);
    setPending(null);
    setTurn(null);
    setError(null);
    setBusy(false);
    setHydrating(false);
    adoptThread(null);
  }, [adoptThread]);

  return { threadId, messages, pending, turn, busy, error, hydrating, send, decide, reset };
}
