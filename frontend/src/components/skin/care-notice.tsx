"use client";

import Link from "next/link";
import { CalendarHeart, Camera, Stethoscope } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export const BOOKING_MESSAGE = "Mình muốn đặt lịch soi da & tư vấn 1:1 với bác sĩ da liễu tại LuxBerry";

/** Luôn hiện dưới kết quả phân tích da: kết quả chỉ để tham khảo, mời đặt lịch khám trực tiếp. `onBook`: trong khung chat thì
 *  gửi luôn câu đặt lịch cho trợ lý; không có thì mở trang chat với câu soạn sẵn. */
export function CareNotice({ onBook, className }: { onBook?: () => void; className?: string }) {
  return (
    <aside
      aria-label="Lưu ý quan trọng"
      className={cn("rounded-2xl border-l-4 border-primary bg-secondary p-4 text-secondary-foreground sm:p-5", className)}
    >
      <p className="flex items-center gap-2 font-semibold">
        <Stethoscope className="size-5 shrink-0" aria-hidden /> Kết quả chỉ mang tính tham khảo
      </p>
      <p className="mt-1.5 text-sm leading-relaxed text-deep">
        Phân tích từ ảnh không thay thế chẩn đoán của bác sĩ. Để được thăm khám và có phác đồ chăm sóc phù hợp, bạn đặt lịch
        <b> soi da & tư vấn 1:1 với bác sĩ da liễu tại LuxBerry</b>.
      </p>
      {onBook ? (
        <Button className="mt-3 h-10 rounded-full px-5" onClick={onBook}>
          <CalendarHeart aria-hidden /> Đặt lịch khám da
        </Button>
      ) : (
        <Link href={`/chat?prefill=${encodeURIComponent(BOOKING_MESSAGE)}`} className={buttonVariants({ className: "mt-3 h-10 rounded-full px-5" })}>
          <CalendarHeart aria-hidden /> Đặt lịch khám da
        </Link>
      )}
    </aside>
  );
}

/** Ghi chú về ảnh đã dùng (ảnh tối, thiếu góc…): có tiêu đề để khách nhận ra ngay. */
export function PhotoNotes({ notes, className }: { notes: string[]; className?: string }) {
  if (!notes.length) return null;
  return (
    <aside aria-label="Lưu ý về ảnh" className={cn("rounded-2xl border-l-4 border-amber-400 bg-amber-50 p-4 text-amber-950", className)}>
      <p className="flex items-center gap-2 text-sm font-semibold">
        <Camera className="size-4 shrink-0" aria-hidden /> Lưu ý về ảnh
      </p>
      <ul className="mt-1.5 list-disc space-y-1 pl-5 text-sm leading-relaxed">
        {notes.map((n) => (
          <li key={n}>{n}</li>
        ))}
      </ul>
    </aside>
  );
}
