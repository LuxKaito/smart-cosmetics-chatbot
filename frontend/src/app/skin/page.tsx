import type { Metadata } from "next";
import Link from "next/link";
import { History } from "lucide-react";
import { SiteHeader } from "@/components/site-header";
import { SkinStudio } from "@/components/skin/skin-studio";
import { buttonVariants } from "@/components/ui/button";
import { getSkinJourney, requireMe } from "@/lib/server";

export const metadata: Metadata = { title: "Phân tích da bằng AI — LuxBerry Beauty" };

export default async function SkinPage() {
  await requireMe("/skin");
  const journey = await getSkinJourney();
  const last = journey?.ok ? journey.data.analyses[0] : undefined;

  return (
    <>
      <SiteHeader />
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:py-12">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-4xl font-semibold sm:text-5xl">Phân tích da bằng AI</h1>
            <p className="mt-2 max-w-prose text-muted-foreground">
              Lấy hình khuôn mặt, trả lời vài câu hỏi, nhận ngay các bước chăm da sáng và tối hợp với bạn.
            </p>
          </div>
          {last && (
            <Link href="/skin/journey" className={buttonVariants({ variant: "outline", className: "h-10 rounded-full px-4" })}>
              <History aria-hidden /> Hành trình da (gần nhất: {last.display_type})
            </Link>
          )}
        </div>
        <div className="mt-10">
          <SkinStudio />
        </div>
      </main>
    </>
  );
}
