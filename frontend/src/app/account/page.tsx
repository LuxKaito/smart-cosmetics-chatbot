import type { Metadata } from "next";
import Link from "next/link";
import { SiteHeader } from "@/components/site-header";
import { EmailSettings } from "@/components/account/email-settings";
import { buttonVariants } from "@/components/ui/button";
import { requireMe } from "@/lib/server";

export const metadata: Metadata = { title: "Tài khoản — LuxBerry Beauty" };

export default async function AccountPage() {
  const me = await requireMe("/account");

  return (
    <>
      <SiteHeader />
      <main className="mx-auto w-full max-w-2xl flex-1 px-4 py-8 sm:py-12">
        <h1 className="text-3xl font-semibold sm:text-4xl">Tài khoản</h1>

        {me.is_guest ? (
          <div className="mt-8 rounded-3xl border border-border bg-white p-8 text-center shadow-sm">
            <h2 className="font-serif text-2xl font-semibold">Bạn đang là khách vãng lai</h2>
            <p className="mx-auto mt-2 max-w-md text-muted-foreground">
              Đăng nhập bằng tài khoản khách hàng để thêm email nhận thư xác nhận lịch hẹn.
            </p>
            <div className="mt-5 flex justify-center">
              <Link href="/?next=/account" className={buttonVariants({ className: "h-10 px-5" })}>
                Chọn khách hàng
              </Link>
            </div>
          </div>
        ) : (
          <>
            <p className="mt-1 text-muted-foreground">
              {me.full_name} · <span className="font-mono text-sm">{me.customer_id}</span>
            </p>
            <section aria-labelledby="email-heading" className="mt-8 rounded-3xl border border-border bg-white p-5 shadow-sm sm:p-6">
              <h2 id="email-heading" className="font-serif text-xl font-semibold sm:text-2xl">
                Email nhận thư
              </h2>
              <p className="mt-1 mb-4 text-sm text-muted-foreground">
                Thư xác nhận, đổi và huỷ lịch hẹn chỉ được gửi tới email bạn đã xác minh ở đây.
              </p>
              <EmailSettings />
            </section>
          </>
        )}
      </main>
    </>
  );
}
