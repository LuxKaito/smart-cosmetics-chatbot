"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowLeftRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { clearStoredThreads } from "@/lib/thread-storage";

export function SwitchCustomerButton() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);

  async function logout() {
    setBusy(true);
    try {
      await fetch("/api/auth/logout", { method: "POST" });
    } finally {
      clearStoredThreads();
      router.push("/");
      router.refresh();
      setBusy(false);
    }
  }

  return (
    <Button variant="outline" size="sm" onClick={logout} disabled={busy}>
      <ArrowLeftRight aria-hidden /> Đổi khách
    </Button>
  );
}
