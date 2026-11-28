"use client";

import { useState } from "react";
import Link from "next/link";
import { CalendarClock, ChevronRight, ScanFace } from "lucide-react";
import { buttonVariants } from "@/components/ui/button";
import type { JourneyItem } from "@/lib/skin/types";
import { photoLabel, photoUrl } from "@/lib/skin/views";
import { ProgressNote } from "./progress-note";

const LEVELS = ["không thấy rõ", "nhẹ", "vừa", "nặng"];
const fmt = (iso: string, opts: Intl.DateTimeFormatOptions = { day: "numeric", month: "numeric" }) =>
  new Date(iso).toLocaleDateString("vi-VN", opts);

/** Hành trình da: mức mụn qua các lần phân tích (một chuỗi -> không cần chú thích), ảnh trước / sau, danh sách các lần soi. */
export function JourneyView({ items }: { items: JourneyItem[] }) {
  const ordered = [...items].reverse(); // cũ -> mới
  const latest = items[0];
  const next = new Date(new Date(latest.created_at).getTime() + 7 * 864e5);
  const withPhoto = ordered.filter((a) => a.has_photo);
  const before = withPhoto[0], after = withPhoto.at(-1);

  return (
    <div className="space-y-12">
      {items.length >= 2 && <ProgressNote />}
      <section className="grid gap-6 lg:grid-cols-[1fr_minmax(0,20rem)]">
        <div className="rounded-[2rem] bg-white p-5 ring-1 ring-border sm:p-6">
          <h2 className="text-xl font-semibold">Dấu hiệu mụn qua các lần phân tích</h2>
          <p className="mt-1 text-sm text-muted-foreground">Mức do AI ước lượng từ ảnh; chụp cùng chỗ sáng, cùng tư thế để so sánh chính xác hơn.</p>
          {ordered.length >= 2 ? (
            <AcneChart items={ordered} />
          ) : (
            <p className="mt-6 rounded-2xl bg-muted px-4 py-6 text-center text-sm text-muted-foreground">
              Cần ít nhất hai lần phân tích để thấy xu hướng. Phân tích lại sau khoảng một tuần dùng routine nhé.
            </p>
          )}
        </div>
        <aside className="h-fit rounded-[2rem] bg-blush p-6">
          <CalendarClock className="size-6 text-primary" aria-hidden />
          <h2 className="mt-3 text-xl font-semibold">Lần phân tích tiếp theo</h2>
          <p className="mt-1 font-serif text-3xl font-semibold text-deep">{fmt(next.toISOString(), { day: "numeric", month: "long" })}</p>
          <p className="mt-2 text-sm text-secondary-foreground">
            Da cần vài tuần để thay đổi rõ. Soi mỗi tuần một lần, cùng giờ trong ngày, để theo dõi đều đặn.
          </p>
          <Link href="/skin" className={buttonVariants({ className: "mt-5 h-10 w-full rounded-full" })}>
            <ScanFace aria-hidden /> Phân tích lại ngay
          </Link>
        </aside>
      </section>

      {before && after && before.analysis_id !== after.analysis_id && (
        <section aria-labelledby="ba">
          <h2 id="ba" className="text-2xl font-semibold">Trước và sau</h2>
          <div className="mt-4 grid max-w-3xl grid-cols-2 gap-4">
            {[before, after].map((a, i) => (
              <figure key={a.analysis_id}>
                {/* eslint-disable-next-line @next/next/no-img-element -- ảnh riêng tư của khách qua proxy có xác thực */}
                <img src={photoUrl(a.analysis_id, a.photos[0] ?? "front")} alt={`Ảnh ${i === 0 ? "lần đầu" : "gần nhất"}`} className="aspect-[4/5] w-full rounded-3xl object-cover" />
                <figcaption className="mt-2 text-sm">
                  <span className="font-medium text-deep">{i === 0 ? "Lần đầu" : "Gần nhất"}</span>{" "}
                  <span className="text-muted-foreground">({fmt(a.created_at)}, mụn {a.acne_level})</span>
                </figcaption>
              </figure>
            ))}
          </div>
        </section>
      )}

      <section aria-labelledby="list">
        <h2 id="list" className="text-2xl font-semibold">Các lần phân tích và ảnh đã lưu</h2>
        <ol className="mt-4 space-y-3">
          {items.map((a) => (
            <li key={a.analysis_id}>
              <Link
                href={`/skin/report/${a.analysis_id}`}
                className="group flex items-center justify-between gap-4 rounded-3xl bg-white p-4 ring-1 ring-border transition hover:ring-primary/50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
              >
                {a.has_photo && (
                  <div className="flex shrink-0 gap-1.5">
                    {a.photos.map((pose) => (
                      // eslint-disable-next-line @next/next/no-img-element -- ảnh riêng tư của khách qua proxy có xác thực
                      <img
                        key={pose}
                        src={photoUrl(a.analysis_id, pose)}
                        alt={`Ảnh ${photoLabel(pose).toLowerCase()}`}
                        loading="lazy"
                        className="h-16 w-12 rounded-xl object-cover sm:h-20 sm:w-16"
                      />
                    ))}
                  </div>
                )}
                <div className="min-w-0 flex-1">
                  <p className="text-sm text-muted-foreground">{fmt(a.created_at, { weekday: "long", day: "numeric", month: "long", year: "numeric" })}</p>
                  <p className="font-serif text-xl font-semibold text-deep">{a.display_type}</p>
                  <p className="mt-0.5 text-sm text-muted-foreground">
                    Mụn {a.acne_level}
                    {a.concerns.filter((c) => c.id !== "acne").map((c) => `; ${c.label.charAt(0).toLowerCase()}${c.label.slice(1)}`).join("")}
                  </p>
                </div>
                <ChevronRight className="size-5 shrink-0 text-muted-foreground transition group-hover:text-primary" aria-hidden />
              </Link>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}

function AcneChart({ items }: { items: JourneyItem[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const W = 640, H = 220, L = 96, R = 24, T = 16, B = 32;
  const x = (i: number) => L + (items.length === 1 ? 0 : (i * (W - L - R)) / (items.length - 1));
  const rank = (level: string) => (level === "rất nhiều" ? 3 : Math.max(0, LEVELS.indexOf(level)));
  const y = (level: string) => T + ((3 - rank(level)) * (H - T - B)) / 3;
  const path = items.map((a, i) => `${i ? "L" : "M"}${x(i)},${y(a.acne_level)}`).join(" ");
  const last = items.length - 1;

  return (
    <div className="relative mt-4">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`Mức mụn từ ${items[0].acne_level} (lần đầu) tới ${items[last].acne_level} (gần nhất)`}>
        {LEVELS.map((lv) => (
          <g key={lv}>
            <line x1={L} x2={W - R} y1={y(lv)} y2={y(lv)} stroke="#f0e6ea" strokeWidth={1} />
            <text x={L - 10} y={y(lv)} textAnchor="end" dominantBaseline="middle" fontSize={12} fill="#6b6066">{lv}</text>
          </g>
        ))}
        {items.map((a, i) => (
          <text key={a.analysis_id} x={x(i)} y={H - 8} textAnchor="middle" fontSize={12} fill="#6b6066">{fmt(a.created_at)}</text>
        ))}
        <path d={path} fill="none" stroke="#d6336c" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
        {items.map((a, i) => (
          <g key={a.analysis_id} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)} onFocus={() => setHover(i)} onBlur={() => setHover(null)} tabIndex={0} aria-label={`${fmt(a.created_at)}: mụn ${a.acne_level}`}>
            <circle cx={x(i)} cy={y(a.acne_level)} r={16} fill="transparent" />
            <circle cx={x(i)} cy={y(a.acne_level)} r={hover === i ? 7 : 5} fill="#d6336c" stroke="#ffffff" strokeWidth={2} />
          </g>
        ))}
        <text x={x(last)} y={y(items[last].acne_level) - 14} textAnchor="end" fontSize={12} fontWeight={600} fill="#2b2126">
          {items[last].acne_level}
        </text>
      </svg>
      {hover !== null && (
        <div
          className="pointer-events-none absolute z-10 -translate-x-1/2 -translate-y-full rounded-2xl bg-deep px-3 py-2 text-xs text-white shadow-lg"
          style={{ left: `${(x(hover) / W) * 100}%`, top: `${(y(items[hover].acne_level) / H) * 100 - 6}%` }}
        >
          <p className="font-medium">{fmt(items[hover].created_at, { day: "numeric", month: "long" })}</p>
          <p>Mụn {items[hover].acne_level}</p>
          <p className="text-white/70">{items[hover].display_type}</p>
        </div>
      )}
    </div>
  );
}
