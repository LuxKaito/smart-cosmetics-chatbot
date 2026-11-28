import type { Metadata } from "next";
import Link from "next/link";
import { CalendarDays, ChevronRight, Clock, MapPin, MessageCircleHeart } from "lucide-react";
import { SiteHeader } from "@/components/site-header";
import { STATUS_LABEL } from "@/components/appointments/stage";
import { buttonVariants } from "@/components/ui/button";
import { getAppointments, requireMe } from "@/lib/server";

export const metadata: Metadata = { title: "Lịch hẹn của tôi — LuxBerry Beauty" };

export default async function AppointmentsPage() {
  const me = await requireMe("/appointments");
  const result = me.is_guest ? null : await getAppointments();

  return (
    <>
      <SiteHeader />
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-8 sm:py-12">
        <h1 className="text-3xl font-semibold sm:text-4xl">Lịch hẹn của tôi</h1>
        <p className="mt-1 text-muted-foreground">Các lịch tư vấn sắp tới đã được xác nhận.</p>

        {me.is_guest || (result && !result.ok && result.status === 401) ? (
          <EmptyCard
            title="Bạn cần đăng nhập để xem lịch hẹn"
            text="Khách vãng lai chưa có lịch hẹn. Hãy đổi sang một khách hàng để xem và đặt lịch."
            action={
              <Link href="/?next=/appointments" className={buttonVariants({ className: "h-10 px-5" })}>
                Chọn khách hàng
              </Link>
            }
          />
        ) : result && !result.ok ? (
          <EmptyCard title="Chưa tải được lịch hẹn" text={result.error.message} />
        ) : result && result.data.length === 0 ? (
          <EmptyCard
            title="Bạn chưa có lịch hẹn nào"
            text="Nhờ trợ lý tìm giờ trống và đặt lịch soi da cho bạn nhé."
            action={
              <Link
                href={`/chat?prefill=${encodeURIComponent("Mình muốn đặt lịch soi da")}`}
                className={buttonVariants({ className: "h-10 px-5" })}
              >
                <MessageCircleHeart aria-hidden /> Đặt lịch với trợ lý
              </Link>
            }
          />
        ) : (
          <ul className="mt-6 space-y-3">
            {result?.ok &&
              result.data.map((a) => (
                <li key={a.appointment_id}>
                  <Link
                    href={`/appointments/${encodeURIComponent(a.appointment_id)}`}
                    className="group block rounded-3xl border border-border bg-white p-4 shadow-sm transition hover:shadow-md hover:-translate-y-0.5 hover:border-primary/50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary sm:p-5"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <h2 className="font-serif text-lg font-semibold sm:text-xl">{a.service}</h2>
                        <p className="mt-0.5 font-mono text-xs tracking-wide text-muted-foreground">
                          {a.appointment_id}
                        </p>
                      </div>
                      <span className="shrink-0 rounded-full bg-blush px-3 py-1 text-xs font-medium text-secondary-foreground">
                        {STATUS_LABEL[a.status] ?? a.status}
                      </span>
                    </div>
                    <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-sm">
                      <span className="inline-flex items-center gap-1.5">
                        <CalendarDays className="size-4 text-primary" aria-hidden /> {a.date_label}
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <Clock className="size-4 text-primary" aria-hidden /> {a.time_label}
                      </span>
                      <span className="inline-flex items-center gap-1.5 text-muted-foreground">
                        <MapPin className="size-4 shrink-0 text-primary" aria-hidden /> {a.location}
                      </span>
                    </div>
                    <span className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-primary">
                      Xem chi tiết
                      <ChevronRight className="size-4 transition group-hover:translate-x-0.5" aria-hidden />
                    </span>
                  </Link>
                </li>
              ))}
          </ul>
        )}
      </main>
    </>
  );
}

function EmptyCard({
  title,
  text,
  action,
}: {
  title: string;
  text: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="mt-8 rounded-3xl border border-border bg-white p-8 text-center shadow-sm">
      <h2 className="font-serif text-2xl font-semibold">{title}</h2>
      <p className="mx-auto mt-2 max-w-md text-muted-foreground">{text}</p>
      {action && <div className="mt-5 flex justify-center">{action}</div>}
    </div>
  );
}
