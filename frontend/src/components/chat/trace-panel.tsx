"use client";

import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  Bot,
  Check,
  ChevronDown,
  Copy,
  Hand,
  MessageSquareText,
  Scale,
  Send,
  ShieldCheck,
  TriangleAlert,
  UserRound,
  Wrench,
  type LucideIcon,
} from "lucide-react";
import type { TurnState } from "@/hooks/use-chat-stream";
import { formatDuration, formatUsd, formatVnd } from "@/lib/format";
import { evaluatorLabel, toolDetail, toolLabel } from "@/lib/labels";

type NodeState = "done" | "active" | "pending" | "skipped" | "stopped" | "failed";

type FlowNode = {
  key: string;
  icon: LucideIcon;
  title: string;
  note?: string;
  /** Right-aligned figure: a duration, a verdict. */
  figure?: string;
  state: NodeState;
  /** Tools hang one level under the assistant that called them. */
  child?: boolean;
  /** Raw detail shown on demand (tool name and arguments). */
  code?: { name: string; args: Record<string, unknown> };
};

/** The path one message takes through the system, built only from what the stream reported. */
function buildFlow(turn: TurnState | null, busy: boolean): FlowNode[] {
  const idle = !turn;
  const guard = turn?.guard ?? null;
  const tools = turn?.tools ?? [];
  const done = !!turn?.final;
  const toolRunning = tools.some((t) => t.status === "running");
  const writing = !!turn?.receivingTokens;
  const pend = (active: boolean, finished: boolean): NodeState => (finished ? "done" : active ? "active" : "pending");

  const nodes: FlowNode[] = [
    { key: "ask", icon: UserRound, title: "Câu hỏi của khách", state: idle ? "pending" : "done" },
    {
      key: "tier1",
      icon: ShieldCheck,
      title: "Tầng 1: Bảo mật",
      note: idle
        ? "Chặn câu hỏi về người khác, dữ liệu nội bộ"
        : guard?.tier === 1
          ? `Đã chặn, nhóm “${guard.group}”. Không gọi AI.`
          : "Không vi phạm",
      state: idle ? "pending" : guard?.tier === 1 ? "stopped" : "done",
    },
    {
      key: "tier2",
      icon: MessageSquareText,
      title: "Tầng 2: Câu trả lời soạn sẵn",
      note: idle
        ? "Chào hỏi, cảm ơn, phí ship, đổi trả"
        : guard?.tier === 2
          ? `Trả lời sẵn, nhóm “${guard.group}”. Không gọi AI.`
          : guard?.tier === 1
            ? "Không tới bước này"
            : "Không khớp, chuyển cho AI",
      state: idle ? "pending" : guard?.tier === 1 ? "skipped" : guard?.tier === 2 ? "stopped" : "done",
    },
  ];

  if (guard) {
    nodes.push({ key: "answer", icon: Send, title: "Trả lời khách", note: "0 token, không tốn chi phí", state: pend(busy, done) });
    return nodes;
  }

  const models = turn?.final ? Object.keys(turn.final.usage) : [];
  nodes.push({
    key: "advisor",
    icon: Bot,
    title: "Trợ lý tư vấn (AI)",
    note: idle
      ? "Đọc câu hỏi, chọn công cụ, viết câu trả lời"
      : models.length
        ? models.join(", ")
        : tools.length === 0
          ? "Đang đọc câu hỏi và chọn công cụ"
          : toolRunning
            ? "Đang chờ kết quả công cụ"
            : "Đang đọc kết quả và viết câu trả lời",
    state: idle ? "pending" : pend(busy && !toolRunning && !writing, done || writing || !busy),
  });

  for (const t of tools) {
    nodes.push({
      key: t.id,
      icon: t.status === "failed" ? TriangleAlert : Wrench,
      title: toolLabel(t.name),
      note: toolDetail(t.args) || undefined,
      figure: t.ms === undefined ? undefined : t.ms < 1000 ? `${t.ms} ms` : formatDuration(t.ms),
      state: t.status === "running" ? "active" : t.status === "failed" ? "failed" : "done",
      child: true,
      code: { name: t.name, args: t.args },
    });
  }
  if (idle) {
    nodes.push({ key: "tools", icon: Wrench, title: "Công cụ", note: "Tra sản phẩm, đơn hàng, lịch hẹn, ghi nhớ", state: "pending", child: true });
  }

  const evaluators = turn?.evaluators ?? [];
  if (evaluators.length) {
    evaluators.forEach((e, i) =>
      nodes.push({ key: `eval-${i}`, icon: Scale, title: evaluatorLabel(e.kind, e.verdict), note: "Một mô hình khác chấm lại", state: "done" }),
    );
  } else {
    nodes.push({
      key: "eval",
      icon: Scale,
      title: "Kiểm tra câu trả lời",
      note: idle ? "Một mô hình khác đối chiếu với dữ liệu" : done ? "Không chấm ở lượt này" : "Chờ câu trả lời",
      state: idle ? "pending" : done ? "skipped" : "pending",
    });
  }

  if (turn?.interrupted) {
    nodes.push({ key: "confirm", icon: Hand, title: "Chờ bạn xác nhận", note: "Chưa ghi gì cho tới khi bạn đồng ý", state: "active" });
    return nodes;
  }

  nodes.push({
    key: "answer",
    icon: Send,
    title: "Trả lời khách",
    note: turn?.final ? `Cả lượt mất ${formatDuration(turn.final.ms)}` : writing ? "Đang gửi câu trả lời" : undefined,
    state: idle ? "pending" : pend(writing, done),
  });
  return nodes;
}

const RING: Record<NodeState, string> = {
  done: "border-primary bg-white text-primary",
  active: "border-primary bg-primary text-primary-foreground",
  pending: "border-border bg-white text-muted-foreground",
  skipped: "border-dashed border-border bg-transparent text-muted-foreground",
  stopped: "border-foreground bg-foreground text-white",
  failed: "border-destructive bg-destructive/10 text-destructive",
};

function Node({ node, last }: { node: FlowNode; last: boolean }) {
  const [open, setOpen] = useState(false);
  const Icon = node.icon;
  const faded = node.state === "pending" || node.state === "skipped";
  return (
    <motion.li
      layout="position"
      initial={{ opacity: 0, x: 12 }}
      animate={{ opacity: 1, x: 0 }}
      transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
      className={`relative flex gap-3 pb-4 ${node.child ? "pl-6" : ""}`}
    >
      {/* the wire to the next step: flowing while this step runs, solid once it is done */}
      {!last && (
        <span
          aria-hidden
          className={`absolute top-8 bottom-0 w-0.5 ${node.child ? "left-[2.4375rem]" : "left-[0.9375rem]"} ${
            node.state === "active" ? "trace-wire-active" : node.state === "done" || node.state === "stopped" ? "bg-primary/35" : "bg-border"
          }`}
        />
      )}
      <span className="relative mt-0.5 grid size-8 shrink-0 place-items-center">
        {node.state === "active" && <span className="absolute inset-0 animate-ping rounded-full bg-primary/40" aria-hidden />}
        <span className={`relative grid size-8 place-items-center rounded-full border-[1.5px] transition-colors duration-300 ${RING[node.state]}`}>
          {node.state === "done" && node.child ? <Check className="size-4" strokeWidth={2.5} aria-hidden /> : <Icon className="size-4" aria-hidden />}
        </span>
      </span>

      <div className={`min-w-0 flex-1 pt-1 ${faded ? "opacity-60" : ""}`}>
        <div className="flex items-baseline justify-between gap-2">
          <p className={`text-sm leading-5 font-medium ${node.state === "active" ? "text-shimmer" : "text-foreground"}`}>{node.title}</p>
          {node.figure && <span className="shrink-0 text-xs text-muted-foreground tabular-nums">{node.figure}</span>}
        </div>
        {node.note && <p className="text-[0.8125rem] leading-5 text-muted-foreground">{node.note}</p>}
        {node.code && (
          <>
            <button
              type="button"
              aria-expanded={open}
              onClick={() => setOpen((v) => !v)}
              className="mt-0.5 inline-flex items-center gap-1 rounded text-xs text-muted-foreground hover:text-foreground focus-visible:outline-2 focus-visible:outline-primary"
            >
              <code className="font-mono">{node.code.name}</code>
              <ChevronDown className={`size-3 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden />
            </button>
            <AnimatePresence initial={false}>
              {open && (
                <motion.pre
                  initial={{ height: 0, opacity: 0 }}
                  animate={{ height: "auto", opacity: 1 }}
                  exit={{ height: 0, opacity: 0 }}
                  transition={{ duration: 0.2 }}
                  className="mt-1 overflow-hidden rounded-lg bg-muted font-mono text-[11px] leading-snug break-words whitespace-pre-wrap text-foreground"
                >
                  <span className="block max-h-40 overflow-auto p-2">{JSON.stringify(node.code.args, null, 1)}</span>
                </motion.pre>
              )}
            </AnimatePresence>
          </>
        )}
      </div>
    </motion.li>
  );
}

function CopyRunId({ value }: { value: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      aria-label="Chép mã theo dõi"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(value);
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        } catch {
          /* clipboard unavailable */
        }
      }}
      className="grid size-7 shrink-0 place-items-center rounded-md border border-border bg-white text-foreground hover:border-primary/50 focus-visible:outline-2 focus-visible:outline-primary"
    >
      {copied ? <Check className="size-3.5" aria-hidden /> : <Copy className="size-3.5" aria-hidden />}
    </button>
  );
}

/**
 * The route the last message took: security tier, canned-answer tier, the assistant, each tool it called,
 * the second model that checks the answer, and the reply. Steps light up as the stream reports them.
 */
export function TracePanel({ turn, busy }: { turn: TurnState | null; busy: boolean }) {
  const nodes = buildFlow(turn, busy);
  const final = turn?.final ?? null;
  const usage = final ? Object.entries(final.usage) : [];

  return (
    <div>
      {!turn && (
        <p className="mb-4 text-sm text-muted-foreground">
          Đây là đường đi của một câu hỏi. Gửi tin nhắn để xem từng bước sáng lên khi trợ lý xử lý.
        </p>
      )}
      <ol aria-label="Các bước xử lý">
        <AnimatePresence initial={false}>
          {nodes.map((n, i) => (
            <Node key={n.key} node={n} last={i === nodes.length - 1} />
          ))}
        </AnimatePresence>
      </ol>

      {final && (
        <motion.dl
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3 }}
          className="mt-2 grid grid-cols-2 gap-2 border-t border-border pt-4 text-sm"
        >
          <div className="rounded-xl bg-muted p-2.5">
            <dt className="text-xs text-muted-foreground">Thời gian</dt>
            <dd className="font-medium text-foreground">{formatDuration(final.ms)}</dd>
          </div>
          <div className="rounded-xl bg-muted p-2.5">
            <dt className="text-xs text-muted-foreground">Chi phí</dt>
            <dd className="font-medium text-foreground">
              {final.cost_usd === null ? "Chưa có giá" : `${formatUsd(final.cost_usd)} (${formatVnd(final.cost_usd)})`}
            </dd>
          </div>
          <div className="col-span-2 rounded-xl bg-muted p-2.5">
            <dt className="text-xs text-muted-foreground">Token</dt>
            <dd className="text-foreground">
              {usage.length === 0
                ? "Không gọi mô hình"
                : usage.map(([model, u]) => (
                    <span key={model} className="block text-[0.8125rem]">
                      <span className="font-mono">{model}</span>: vào {u.input_tokens.toLocaleString("vi-VN")} (đã lưu sẵn{" "}
                      {u.cached_tokens.toLocaleString("vi-VN")}), ra {u.output_tokens.toLocaleString("vi-VN")}
                    </span>
                  ))}
            </dd>
          </div>
          {final.run_id && (
            <div className="col-span-2 rounded-xl bg-muted p-2.5">
              <dt className="text-xs text-muted-foreground">Mã theo dõi trên LangSmith</dt>
              <dd className="mt-1 flex items-center gap-2">
                <code className="min-w-0 flex-1 font-mono text-[11px] break-all text-foreground">{final.run_id}</code>
                <CopyRunId value={final.run_id} />
              </dd>
            </div>
          )}
        </motion.dl>
      )}
    </div>
  );
}
