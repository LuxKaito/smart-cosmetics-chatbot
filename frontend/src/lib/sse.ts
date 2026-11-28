import { createParser } from "eventsource-parser";

export type PendingAction = {
  name: string;
  args: Record<string, unknown>;
  description: string;
};

export type ModelUsage = {
  input_tokens: number;
  output_tokens: number;
  cached_tokens: number;
};

export type ProductVariant = {
  title: string;
  price: number | null;
  original_price: number | null;
  available: boolean;
  image_url: string | null;
};

/** One product the answer names, with what a shopper needs to see (event `products`, ThreadMessage.products). */
export type ProductCard = {
  product_id: string | null;
  name: string;
  brand: string | null;
  volume: string | null;
  price: number | null;
  original_price: number | null;
  rating: number | null;
  sold_count: number;
  in_stock: boolean;
  image_url: string | null;
  product_url: string | null;
  variants: ProductVariant[];
};

/** Events of POST /chat/stream and POST /chat/threads/{id}/decision (see docs/api.md). */
export type ChatEvent =
  | { event: "meta"; data: { thread_id: string } }
  | { event: "guard"; data: { tier: 1 | 2; group: string } }
  | { event: "tool_start"; data: { id: string; name: string; args: Record<string, unknown> } }
  | { event: "tool_end"; data: { id: string; name: string; ok: boolean; ms: number } }
  | { event: "evaluator"; data: { kind: "grade" | "critique"; verdict: string } }
  | { event: "interrupt"; data: { actions: PendingAction[] } }
  | { event: "token"; data: { text: string } }
  | { event: "products"; data: { items: ProductCard[] } }
  | {
      event: "final";
      data: {
        thread_id: string;
        answer: string;
        interrupted: boolean;
        usage: Record<string, ModelUsage>;
        cost_usd: number | null;
        ms: number;
        run_id: string | null;
      };
    }
  | { event: "error"; data: { code: string; message: string } };

const EVENT_NAMES = new Set([
  "meta",
  "guard",
  "tool_start",
  "tool_end",
  "evaluator",
  "interrupt",
  "token",
  "products",
  "final",
  "error",
]);

/** Thrown for non-200 answers that arrive before the stream starts (401, 409, 422, ...). */
export class ApiRequestError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

/**
 * POSTs JSON and yields the parsed SSE events as they arrive.
 * fetch + ReadableStream because EventSource cannot POST.
 */
export async function* streamEvents(
  url: string,
  body: unknown,
  signal?: AbortSignal,
): AsyncGenerator<ChatEvent> {
  const res = await fetch(url, {
    method: "POST",
    headers: { "content-type": "application/json", accept: "text/event-stream" },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok || !res.body) {
    const err = (await res.json().catch(() => null)) as { code?: string; message?: string } | null;
    throw new ApiRequestError(
      res.status,
      err?.code ?? "ERROR",
      err?.message ?? "Có lỗi xảy ra, bạn thử lại nhé.",
    );
  }

  const queue: ChatEvent[] = [];
  const parser = createParser({
    onEvent(message) {
      if (!message.event || !EVENT_NAMES.has(message.event)) return;
      try {
        queue.push({ event: message.event, data: JSON.parse(message.data) } as ChatEvent);
      } catch {
        // ignore a malformed frame rather than abort the whole turn
      }
    },
  });

  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      parser.feed(value);
      while (queue.length) yield queue.shift()!;
    }
  } finally {
    reader.releaseLock();
  }
}
