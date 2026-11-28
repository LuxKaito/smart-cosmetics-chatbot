import Link from "next/link";
import { IdentityPicker } from "@/components/identity-picker";
import { SiteHeader } from "@/components/site-header";
import { buttonVariants } from "@/components/ui/button";
import { safeNext } from "@/lib/format";
import { getDemoCustomers, getMe } from "@/lib/server";

export default async function HomePage({ searchParams }: PageProps<"/">) {
  const params = await searchParams;
  const next = safeNext(typeof params.next === "string" ? params.next : undefined);
  const [me, demo] = await Promise.all([getMe(), getDemoCustomers()]);
  const customers = demo.ok ? demo.data : [];

  return (
    <>
      <SiteHeader />
      <main className="mx-auto w-full max-w-4xl flex-1 px-4 py-10 sm:py-14">
        <div className="text-center">
          <h1 className="text-balance text-3xl font-semibold sm:text-5xl">
            Chọn một khách để bắt đầu
          </h1>
          <p className="mx-auto mt-3 max-w-xl text-pretty text-muted-foreground">
            Trợ lý chỉ thấy đơn hàng và lịch hẹn của khách bạn chọn.
          </p>
          {me && (
            <Link href="/chat" className={buttonVariants({ variant: "secondary", className: "mt-5" })}>
              Tiếp tục với {me.is_guest ? "khách vãng lai" : (me.full_name ?? me.customer_id)}
            </Link>
          )}
        </div>

        <IdentityPicker customers={customers} next={next} demoUnavailable={!demo.ok} />
      </main>
    </>
  );
}
