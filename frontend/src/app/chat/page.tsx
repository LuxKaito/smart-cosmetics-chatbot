import type { Metadata } from "next";
import { ChatConsole } from "@/components/chat/chat-console";
import { requireMe } from "@/lib/server";

export const metadata: Metadata = { title: "Trò chuyện — LuxBerry Beauty" };

const first = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v) ?? null;

export default async function ChatPage({ searchParams }: PageProps<"/chat">) {
  const params = await searchParams;
  const thread = first(params.thread);
  const prefill = first(params.prefill);

  const query = new URLSearchParams();
  if (thread) query.set("thread", thread);
  if (prefill) query.set("prefill", prefill);
  const me = await requireMe(`/chat${query.size ? `?${query}` : ""}`);

  return (
    <main>
      <ChatConsole
        customerId={me.customer_id}
        fullName={me.is_guest ? null : (me.full_name ?? me.customer_id)}
        urlThread={thread}
        prefill={prefill}
      />
    </main>
  );
}
