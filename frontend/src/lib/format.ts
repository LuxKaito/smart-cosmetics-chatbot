import { USD_TO_VND } from "@/lib/constants";

export const formatVnd = (usd: number) =>
  `${Math.round(usd * USD_TO_VND).toLocaleString("vi-VN")} ₫`;

export const formatUsd = (usd: number) =>
  usd === 0 ? "$0" : `$${usd.toFixed(usd < 0.01 ? 5 : 4)}`;

const THREAD_ID = /^[A-Za-z0-9_-]{1,64}$/;
export const isValidThreadId = (id: string | null | undefined): id is string =>
  !!id && THREAD_ID.test(id);

export { safeNext } from "@/lib/safe-next";

const VND = new Intl.NumberFormat("vi-VN");
/** 285000 -> "285.000đ" */
export const formatPrice = (vnd: number) => `${VND.format(vnd)}đ`;

/** 1335 -> "1,3k"; 840 -> "840" */
export const formatCount = (n: number) =>
  n >= 1000 ? `${(n / 1000).toFixed(n >= 10_000 ? 0 : 1).replace(".", ",").replace(",0", "")}k` : String(n);

/** 2900 -> "2,9 giây" */
export const formatDuration = (ms: number) =>
  `${(ms / 1000).toFixed(ms < 10_000 ? 1 : 0).replace(".", ",")} giây`;
