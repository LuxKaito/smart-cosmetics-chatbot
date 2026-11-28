"use client";

import { useEffect, useState } from "react";
import { TrendingUp } from "lucide-react";
import { getProgress } from "@/lib/skin/api";

/** Nhận xét tiến triển (trợ lý viết từ số liệu của các lần phân tích). Tải sau khi trang đã hiện để không làm chậm trang;
 *  chưa đủ hai lần hoặc lỗi mạng thì không hiện gì. */
export function ProgressNote() {
  const [state, setState] = useState<{ text: string | null; loading: boolean }>({ text: null, loading: true });

  useEffect(() => {
    let alive = true;
    getProgress()
      .then((r) => alive && setState({ text: r.text, loading: false }))
      .catch(() => alive && setState({ text: null, loading: false }));
    return () => {
      alive = false;
    };
  }, []);

  if (!state.loading && !state.text) return null;
  return (
    <section aria-labelledby="progress" className="rounded-[2rem] bg-blush p-5 sm:p-6">
      <h2 id="progress" className="flex items-center gap-2 text-xl font-semibold">
        <TrendingUp className="size-5 text-primary" aria-hidden /> Da bạn đang thay đổi thế nào
      </h2>
      {state.loading ? (
        <div className="mt-3 space-y-2" role="status" aria-label="Đang viết nhận xét">
          <div className="h-3 w-11/12 animate-pulse rounded-full bg-white/70" />
          <div className="h-3 w-8/12 animate-pulse rounded-full bg-white/70" />
        </div>
      ) : (
        <p className="mt-2 max-w-prose leading-relaxed">{state.text}</p>
      )}
    </section>
  );
}
