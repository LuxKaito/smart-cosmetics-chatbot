import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { SiteHeader } from "@/components/site-header";
import { QuestionsStep } from "@/components/skin/questions-step";
import { ReportView } from "@/components/skin/report-view";
import { getSkinAnalysis, requireMe } from "@/lib/server";

export const metadata: Metadata = { title: "Kết quả phân tích da — LuxBerry Beauty" };

export default async function SkinReportPage({ params }: PageProps<"/skin/report/[id]">) {
  const { id } = await params;
  await requireMe(`/skin/report/${id}`);
  const res = await getSkinAnalysis(id);
  if (!res.ok) {
    if (res.status === 404 || res.status === 401) notFound();
    throw new Error(res.error.message);
  }

  return (
    <>
      <SiteHeader />
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:py-12">
        {res.data.status === "final" && res.data.result ? <ReportView analysis={res.data} /> : <QuestionsStep analysis={res.data} />}
      </main>
    </>
  );
}
