import { Droplet, Flame, HeartPulse, Sparkle, Waves } from "lucide-react";
import { cn } from "@/lib/utils";
import { REGION_LABEL, type RegionId, type SkinResult } from "@/lib/skin/types";

/** Mức độ dạng vạch: không giả vờ chính xác tới từng nốt (AI có thể bỏ sót nốt nhỏ). */
export const STEPS: Record<string, number> = { "không thấy rõ": 0, "chưa chắc chắn": 0, "ít": 1, "nhẹ": 1, "vừa": 2, "nhiều": 3, "nặng": 3, "rất nhiều": 3 };

type Tile = {
  id: string;
  name: string;
  icon: typeof Droplet;
  level: string;
  detail: string;
  basis: "Đo từ ảnh" | "Từ câu trả lời" | "Ảnh + câu trả lời";
  muted?: boolean;
};

/** Năm ô chỉ số của kết quả: mụn, độ đỏ, nếp nhăn (đo từ ảnh), độ dầu và độ nhạy cảm (chủ yếu từ câu trả lời). */
export function tilesFor(result: SkinResult): Tile[] {
  const find = (id: string) => result.concerns.find((c) => c.id === id);
  const lowDetail = result.capture?.detail === "low";
  const acne = find("acne");
  const acneWhere = Object.entries(acne?.regions ?? {})
    .sort(([, a], [, b]) => (STEPS[b] ?? 0) - (STEPS[a] ?? 0))
    .map(([r]) => REGION_LABEL[r as RegionId].toLowerCase());
  const red = find("redness");
  const wrinkle = find("wrinkle");
  const oil = find("oil");
  const dry = find("dry");
  const sensitive = find("sensitive") ?? find("reactive");
  const { T, U } = result.zones;
  return [
    {
      id: "acne", name: "Mụn", icon: Flame,
      level: acne ? acne.level : lowDetail ? "chưa chắc chắn" : "không thấy rõ",
      detail: acne
        ? acneWhere.length ? `Nhiều nhất ở ${acneWhere.slice(0, 2).join(" và ")}` : acne.where?.includes("ảnh chụp cận") ? "Trên ảnh chụp cận da" : "Rải rác trên mặt"
        : lowDetail ? "Ảnh hơi ít chi tiết, có thể bỏ sót nốt nhỏ" : "Không thấy nốt mụn rõ",
      basis: "Đo từ ảnh", muted: !acne,
    },
    {
      id: "redness", name: "Vùng da đỏ", icon: HeartPulse,
      level: red ? red.level : "không thấy rõ",
      detail: red ? `Ở ${(red.where ?? []).join(" và ")}` : "Màu da đều so với khuôn mặt mẫu",
      basis: "Đo từ ảnh", muted: !red,
    },
    {
      id: "wrinkle", name: "Nếp nhăn", icon: Waves,
      level: wrinkle ? wrinkle.level : "không thấy rõ",
      detail: wrinkle ? `Ở ${(wrinkle.where ?? []).join(", ")}` : "Ít hơn phần lớn khuôn mặt mẫu",
      basis: "Đo từ ảnh", muted: !wrinkle,
    },
    {
      id: "oil", name: "Dầu và độ ẩm", icon: Droplet,
      level: oil ? oil.level : dry ? dry.level : "ít",
      detail: `Vùng chữ T ${T.label} · vùng má ${U.label}`,
      basis: T.basis === "ảnh" && U.basis === "ảnh" ? "Đo từ ảnh" : T.basis === "ảnh" || U.basis === "ảnh" ? "Ảnh + câu trả lời" : "Từ câu trả lời",
      muted: !oil && !dry,
    },
    {
      id: "sensitive", name: "Độ nhạy cảm", icon: Sparkle,
      level: sensitive ? sensitive.level : "ít",
      detail: sensitive ? sensitive.label : "Ít khi kích ứng",
      basis: "Từ câu trả lời", muted: !sensitive,
    },
  ];
}

export function ResultMetrics({ result, className }: { result: SkinResult; className?: string }) {
  return (
    <ul className={cn("grid gap-3 sm:grid-cols-2 lg:grid-cols-5", className)} aria-label="Chỉ số da">
      {tilesFor(result).map((t) => (
        <li key={t.id} className="flex flex-col rounded-3xl bg-white p-4 ring-1 ring-border">
          <div className="flex items-center gap-2 text-sm font-medium text-deep">
            <span className={cn("grid size-8 place-items-center rounded-full", t.muted ? "bg-muted text-muted-foreground" : "bg-blush text-primary")}>
              <t.icon className="size-4" aria-hidden />
            </span>
            {t.name}
          </div>
          <Bars level={t.level} />
          <p className="mt-1 text-sm leading-snug text-muted-foreground">{t.detail}</p>
          <p className="mt-auto pt-3 text-[0.7rem] font-medium tracking-wide text-muted-foreground/80">{t.basis}</p>
        </li>
      ))}
    </ul>
  );
}

function Bars({ level }: { level: string }) {
  const n = STEPS[level] ?? 0;
  return (
    <div className="mt-3 flex flex-wrap items-center gap-x-2 gap-y-1" aria-label={`Mức ${level}`}>
      <span className="flex gap-1" aria-hidden>
        {[1, 2, 3].map((i) => (
          <span key={i} className={cn("h-1.5 w-6 rounded-full", i <= n ? "bg-primary" : "bg-border")} />
        ))}
      </span>
      <span className="text-base font-semibold whitespace-nowrap text-deep first-letter:uppercase">{level}</span>
    </div>
  );
}

/** Kết quả dạng hàng (thẻ phân tích da trong chat): tên · thanh mức độ · mức. Vết thâm đỏ / thâm đen chỉ ghi số vùng đã khoanh
 *  (chưa có thang mức độ nên không vẽ thanh). */
export function MetricRows({ result, marks, className }: {
  result: SkinResult;
  /** null: lần phân tích chưa đo vết thâm -> không hiện hai hàng này. */
  marks: { red: number; dark: number } | null;
  className?: string;
}) {
  const tiles = tilesFor(result);
  const markRows = marks
    ? [
        { id: "red-marks", name: "Thâm đỏ", level: marks.red ? `${marks.red} vùng` : "không thấy rõ", muted: true, countOnly: true },
        { id: "dark-marks", name: "Thâm đen", level: marks.dark ? `${marks.dark} vùng` : "không thấy rõ", muted: true, countOnly: true },
      ]
    : [];
  const g = result.lesions;
  const scarRows = g?.scars ? [{ id: "scars", name: "Sẹo mụn", level: `${g.scars} vết`, muted: true, countOnly: true }] : [];
  const rows = [
    ...tiles.slice(0, 1).map((t) => ({ id: t.id, name: t.name, level: t.level, muted: t.muted })),
    ...scarRows,
    ...markRows,
    ...tiles.slice(1).map((t) => ({ id: t.id, name: t.name, level: t.level, muted: t.muted })),
  ];
  const breakdown = g
    ? `${g.non_inflammatory} nhân mụn · ${g.inflammatory} mụn viêm · ${g.nodular} nang / cục — mức ước tính theo thang Bộ Y tế`
    : null;
  return (
    <dl className={cn("grid gap-2.5", className)}>
      {rows.map((r) => {
        const n = "countOnly" in r ? 0 : (STEPS[r.level] ?? 0);
        return (
          <div key={r.id} className="grid grid-cols-[7.5rem_1fr_auto] items-center gap-3 text-[0.95rem] sm:grid-cols-[9rem_1fr_8rem]">
            <dt className="text-deep">
              {r.name}
              {r.id === "acne" && breakdown && <span className="block text-xs text-muted-foreground">{breakdown}</span>}
            </dt>
            <dd className="grid grid-cols-3 gap-1" aria-hidden>
              {[1, 2, 3].map((i) => (
                <span key={i} className={cn("h-1.5 rounded-full", i <= n ? "bg-primary" : "bg-muted")} />
              ))}
            </dd>
            <dd className={cn("text-right first-letter:uppercase", r.muted && n === 0 ? "text-muted-foreground" : "font-semibold text-deep")}>
              {r.level}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}
