import type { Metadata } from "next";
import Link from "next/link";
import { ScanFace } from "lucide-react";
import { SiteHeader } from "@/components/site-header";
import { JourneyView } from "@/components/skin/journey-view";
import { SaveToAccount } from "@/components/skin/save-to-account";
import { buttonVariants } from "@/components/ui/button";
import { getSkinJourney, requireMe } from "@/lib/server";

export const metadata: Metadata = { title: "Hành trình da — LuxBerry Beauty" };

export default async function JourneyPage() {
  const me = await requireMe("/skin/journey");
  const res = await getSkinJourney();
  const items = res?.ok ? res.data.analyses : [];

  return (
    <>
      <SiteHeader />
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:py-12">
        <h1 className="text-4xl font-semibold sm:text-5xl">Hành trình da</h1>
        <p className="mt-2 max-w-prose text-muted-foreground">Mỗi lần phân tích là một mốc. Dùng routine đều đặn rồi phân tích lại để xem da thay đổi thế nào.</p>
        <div className="mt-10">
          {items.length === 0 ? (
            <div className="max-w-xl rounded-[2rem] bg-white p-6 ring-1 ring-border">
              <h2 className="text-2xl font-semibold">Chưa có lần phân tích nào</h2>
              <p className="mt-2 text-muted-foreground">
                Phân tích da lần đầu để có mốc so sánh và routine riêng cho bạn.
              </p>
              <Link href="/skin" className={buttonVariants({ className: "mt-5 h-10 rounded-full px-5" })}>
                <ScanFace aria-hidden /> Phân tích da ngay
              </Link>
            </div>
          ) : (
            <>
              {me.is_guest && <SaveToAccount next="/skin/journey" />}
              <JourneyView items={items} />
            </>
          )}
        </div>
      </main>
    </>
  );
}
