import Link from "next/link";
import { UserRoundPlus } from "lucide-react";
import { buttonVariants } from "@/components/ui/button";

/** Khách vãng lai: kết quả chỉ giữ tạm 24 giờ. Đăng nhập thì máy chủ chuyển kết quả (kèm ảnh) vào tài khoản. */
export function SaveToAccount({ next }: { next: string }) {
  return (
    <div className="mb-8 flex flex-wrap items-center justify-between gap-3 rounded-3xl bg-blush px-5 py-4">
      <p className="text-sm font-medium text-deep">Đăng nhập để lưu kết quả này vào tài khoản của bạn.</p>
      <Link href={`/?next=${encodeURIComponent(next)}`} className={buttonVariants({ className: "h-9 rounded-full px-4" })}>
        <UserRoundPlus aria-hidden /> Đăng nhập
      </Link>
    </div>
  );
}
