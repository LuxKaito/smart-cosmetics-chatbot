import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { AppointmentDetailView } from "@/components/appointments/appointment-detail-view";
import { Backdrop } from "@/components/backdrop";
import { SiteHeader } from "@/components/site-header";
import { buttonVariants } from "@/components/ui/button";
import { getAppointment, requireMe } from "@/lib/server";

export const metadata: Metadata = { title: "Chi tiết lịch hẹn — LuxBerry Beauty" };

export default async function AppointmentPage({ params }: PageProps<"/appointments/[id]">) {
  const { id } = await params;
  const returnTo = `/appointments/${encodeURIComponent(id)}`;
  await requireMe(returnTo);

  const result = await getAppointment(id);
  // Expired token, or a guest identity: pick who you are, then come back here.
  if (!result.ok && result.status === 401) redirect(`/?next=${encodeURIComponent(returnTo)}`);

  return (
    <>
      <Backdrop src="/brand/bg-appointment-detail.png" />
      <SiteHeader showLogo={false} />
      <main className="flex-1">
        {result.ok ? (
          <AppointmentDetailView appt={result.data} />
        ) : (
          <div className="mx-auto max-w-md px-4 py-16 text-center">
            <h1 className="text-3xl font-semibold">
              {result.status === 404 ? "Không tìm thấy lịch hẹn" : "Chưa tải được lịch hẹn"}
            </h1>
            <p className="mt-3 text-muted-foreground">{result.error.message}</p>
            <Link href="/appointments" className={buttonVariants({ className: "mt-6 h-10 px-5" })}>
              Xem các lịch hẹn của tôi
            </Link>
          </div>
        )}
      </main>
    </>
  );
}
