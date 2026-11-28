import Image from "next/image";
import Link from "next/link";
import {
  Check,
  ChevronRight,
  CalendarDays,
  Clock,
  FileText,
  Flag,
  Flower2,
  Megaphone,
  MapPin,
  RefreshCw,
  Ticket,
  UserCheck,
  UserRound,
  XCircle,
  Clock3,
} from "lucide-react";
import type { AppointmentDetail } from "@/lib/api";
import { AddToCalendar } from "@/components/appointments/add-to-calendar";
import { STAGE_PILL, STEPS, asStage, noteItems, type Stage } from "@/components/appointments/stage";

const card = "rounded-3xl border border-white/80 bg-white/90 shadow-[0_8px_30px_-12px_rgba(238,75,123,0.25)] backdrop-blur-sm";

const actionBase =
  "inline-flex h-12 items-center justify-center gap-2 rounded-2xl border px-2 text-sm font-medium whitespace-nowrap transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary sm:px-3 sm:text-[0.95rem]";
const actionOutline = `${actionBase} border-border bg-white/90 text-primary shadow-sm hover:bg-blush`;

function InfoRow({
  icon: Icon,
  label,
  children,
}: {
  icon: typeof UserRound;
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex items-center gap-3 border-b border-border/70 py-3.5 last:border-b-0 sm:gap-4">
      <span className="grid size-10 shrink-0 place-items-center rounded-full bg-blush text-primary sm:size-11">
        <Icon className="size-5" aria-hidden />
      </span>
      <div className="min-w-0 flex-1 sm:flex sm:items-center">
        <dt className="text-sm text-muted-foreground sm:w-40 sm:shrink-0">{label}</dt>
        <dd className="text-[0.95rem] font-medium break-words text-foreground sm:text-base">{children}</dd>
      </div>
    </div>
  );
}

function Progress({ stage }: { stage: Stage }) {
  if (stage === "cancelled") {
    return (
      <div className="flex items-center gap-3 text-destructive">
        <span className="grid size-10 place-items-center rounded-full bg-destructive/10">
          <XCircle className="size-5" aria-hidden />
        </span>
        <p className="font-medium">Lịch hẹn này đã được huỷ.</p>
      </div>
    );
  }
  const current = STEPS.findIndex((s) => s.stage === stage);
  const icons = [Check, Clock3, UserCheck, Flag];
  return (
    <ol className="flex items-start" aria-label="Tiến trình lịch hẹn">
      {STEPS.map((s, i) => {
        const Icon = icons[i];
        const done = i < current;
        const active = i === current;
        return (
          <li
            key={s.stage}
            aria-current={active ? "step" : undefined}
            className="relative flex flex-1 flex-col items-center gap-2 text-center"
          >
            {i > 0 && (
              <span
                aria-hidden
                className={`absolute top-[1.1rem] right-1/2 left-[-50%] h-px sm:top-5 ${
                  i <= current ? "bg-primary/60" : "bg-border"
                }`}
              />
            )}
            <span
              className={`relative z-10 grid size-9 place-items-center rounded-full sm:size-10 ${
                active || done ? "bg-primary text-white shadow-md shadow-primary/30" : "bg-muted text-muted-foreground"
              } ${done ? "opacity-70" : ""}`}
            >
              <Icon className="size-4 sm:size-5" aria-hidden />
            </span>
            <span
              className={`text-xs sm:text-sm ${active ? "font-medium text-primary" : "text-muted-foreground"}`}
            >
              {s.label}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

export function AppointmentDetailView({ appt }: { appt: AppointmentDetail }) {
  const stage = asStage(appt.stage);
  const notes = noteItems(appt.note);
  const canChange = stage !== "cancelled" && stage !== "completed";
  const prefill = (verb: string) =>
    `/chat?prefill=${encodeURIComponent(`Mình muốn ${verb} lịch hẹn ${appt.appointment_id}`)}`;

  return (
    <div className="mx-auto w-full max-w-[48rem] px-4 pt-6 pb-12 sm:pt-8">
      <div className="flex justify-center">
        <Image
          src="/brand/logo-luxberry-480.png"
          alt="LuxBerry Beauty"
          width={480}
          height={131}
          preload
          className="h-14 w-auto sm:h-[4.5rem]"
        />
      </div>

      <nav aria-label="Đường dẫn" className="mt-4 flex flex-wrap items-center justify-center gap-1 text-sm text-muted-foreground">
        <Link href="/" className="rounded px-1 hover:text-primary focus-visible:outline-2 focus-visible:outline-primary">
          Trang chủ
        </Link>
        <ChevronRight className="size-3.5" aria-hidden />
        <Link href="/appointments" className="rounded px-1 hover:text-primary focus-visible:outline-2 focus-visible:outline-primary">
          Lịch hẹn
        </Link>
        <ChevronRight className="size-3.5" aria-hidden />
        <span aria-current="page" className="px-1 font-medium text-primary">
          Chi tiết lịch hẹn
        </span>
      </nav>

      <h1 className="mt-4 text-center text-[1.7rem] leading-tight font-semibold text-balance sm:text-[2.6rem]">
        Chi tiết lịch tư vấn chăm sóc da
      </h1>

      <div className="mt-4 flex justify-center">
        <span
          className={`inline-flex items-center gap-2.5 rounded-full px-5 py-2 text-base font-medium sm:text-lg ${
            stage === "cancelled" ? "bg-destructive/10 text-destructive" : "bg-white/80 text-primary shadow-sm"
          }`}
        >
          <span
            className={`grid size-7 place-items-center rounded-full text-white ${
              stage === "cancelled" ? "bg-destructive" : "bg-primary"
            }`}
          >
            {stage === "cancelled" ? <XCircle className="size-4" aria-hidden /> : <Check className="size-4" aria-hidden />}
          </span>
          {STAGE_PILL[stage]}
        </span>
      </div>

      <section aria-label="Thông tin lịch hẹn" className={`${card} mt-6 px-4 py-1 sm:px-8`}>
        <dl>
          <InfoRow icon={UserRound} label="Khách hàng">
            {appt.customer_name}
          </InfoRow>
          <InfoRow icon={Flower2} label="Dịch vụ">
            {appt.service}
          </InfoRow>
          <InfoRow icon={CalendarDays} label="Ngày">
            {appt.weekday}, {appt.date_label}
          </InfoRow>
          <InfoRow icon={Clock} label="Thời gian">
            {appt.time_label}
          </InfoRow>
          <InfoRow icon={MapPin} label="Địa điểm">
            {appt.location}
          </InfoRow>
          <InfoRow icon={Ticket} label="Mã lịch hẹn">
            <span className="font-mono tracking-wide">{appt.appointment_id}</span>
          </InfoRow>
        </dl>
      </section>

      {notes.length > 0 && (
        <section aria-labelledby="note-title" className={`${card} mt-5 p-4 sm:p-6`}>
          <div className="flex items-center gap-3">
            <span className="grid size-10 place-items-center rounded-full bg-blush text-primary">
              <FileText className="size-5" aria-hidden />
            </span>
            <h2 id="note-title" className="font-serif text-xl font-semibold text-primary sm:text-2xl">
              Nội dung / nhu cầu tư vấn
            </h2>
          </div>
          <ul className="mt-3 space-y-2 rounded-2xl bg-linear-to-r from-muted to-blush/60 p-4 text-[0.95rem] sm:text-base">
            {notes.map((n, i) => (
              <li key={i} className="flex gap-3">
                <span aria-hidden className="mt-2 size-2 shrink-0 rounded-full bg-primary" />
                <span>{n}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <div className={`mt-5 grid items-start gap-3 ${canChange ? "grid-cols-2 sm:grid-cols-4" : "grid-cols-2"}`}>
        <AddToCalendar
          appointmentId={appt.appointment_id}
          className={`${actionBase} border-primary bg-primary text-white shadow-md shadow-primary/30 hover:bg-primary/90`}
        />
        <a href={appt.maps_url} target="_blank" rel="noreferrer noopener" className={actionOutline}>
          <MapPin className="size-5" aria-hidden /> Chỉ đường
        </a>
        {canChange && (
          <>
            <Link href={prefill("đổi")} className={actionOutline}>
              <RefreshCw className="size-5" aria-hidden /> Đổi lịch
            </Link>
            <Link href={prefill("huỷ")} className={actionOutline}>
              <XCircle className="size-5" aria-hidden /> Huỷ lịch
            </Link>
          </>
        )}
      </div>

      <section aria-label="Tiến trình" className={`${card} mt-5 px-3 py-5 sm:px-6`}>
        <Progress stage={stage} />
      </section>

      <div className="mx-auto mt-5 flex max-w-xl items-center gap-4 rounded-2xl bg-linear-to-r from-blush/90 to-white/80 px-5 py-4 text-sm text-foreground/80">
        <Megaphone className="size-6 shrink-0 text-primary" aria-hidden />
        <p>
          Nếu bạn cần thay đổi lịch hẹn, vui lòng đổi lịch trước giờ tư vấn. LuxBerry sẽ gửi email xác
          nhận sau khi có thay đổi.
        </p>
      </div>
    </div>
  );
}
