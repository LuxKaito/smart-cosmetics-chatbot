import Image from "next/image";
import Link from "next/link";
import { CalendarHeart, MessageCircleHeart, ScanFace, UserRound } from "lucide-react";
import { getMe } from "@/lib/server";
import { SwitchCustomerButton } from "@/components/switch-customer-button";

const navLink =
  "inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm font-medium text-muted-foreground transition-colors hover:bg-secondary hover:text-secondary-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary";

export async function SiteHeader({ showLogo = true }: { showLogo?: boolean }) {
  const me = await getMe();
  const name = me ? (me.is_guest ? "Khách vãng lai" : (me.full_name ?? me.customer_id)) : null;

  return (
    <header className="sticky top-0 z-30 border-b border-border bg-white">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-3 gap-y-1 px-3 py-2 sm:gap-x-4 sm:px-4 sm:py-2.5">
        {showLogo ? (
          <Link href="/" aria-label="LuxBerry Beauty — trang chủ" className="shrink-0 rounded-md">
            <Image
              src="/brand/logo-luxberry-480.png"
              alt="LuxBerry Beauty"
              width={480}
              height={131}
              preload
              className="h-8 w-auto sm:h-9"
            />
          </Link>
        ) : (
          <Link href="/" className={navLink}>
            Trang chủ
          </Link>
        )}

        {me && (
          <nav aria-label="Điều hướng chính" className="order-3 flex w-full gap-1 sm:order-none sm:w-auto">
            <Link href="/chat" className={navLink}>
              <MessageCircleHeart className="size-4" aria-hidden /> Trò chuyện
            </Link>
            <Link href="/skin" className={navLink}>
              <ScanFace className="size-4" aria-hidden /> Phân tích da
            </Link>
            <Link href="/appointments" className={navLink}>
              <CalendarHeart className="size-4" aria-hidden /> Lịch hẹn
            </Link>
          </nav>
        )}

        {me && (
          <div className="flex items-center gap-2">
            <Link
              href="/account"
              className="inline-flex max-w-[6.5rem] items-center gap-1.5 truncate rounded-full bg-blush px-3 py-1.5 text-sm font-medium text-deep transition-colors hover:bg-secondary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary sm:max-w-none"
              title="Tài khoản và email nhận thư"
              aria-label={`Tài khoản: ${name}`}
            >
              <UserRound className="size-4 shrink-0" aria-hidden />
              <span className="truncate">{name}</span>
              {me.customer_id && (
                <span className="hidden text-xs font-normal text-muted-foreground sm:inline">
                  {me.customer_id}
                </span>
              )}
            </Link>
            <SwitchCustomerButton />
          </div>
        )}
      </div>
    </header>
  );
}
