// The assistant for general questions about how RightCar works, not tied
// to any one deal. Questions about a specific deal are asked from that
// deal's own assistant screen (deals/[dealId]/assistant), which can see
// its details.
"use client";

import Link from "next/link";

import { Loading } from "@/components/app-shell";
import { AssistantChat } from "@/components/assistant/assistant-chat";
import { useRequireSession } from "@/hooks/use-session";

export default function AssistantPage() {
  const { user } = useRequireSession();
  if (!user) return <Loading />;

  return (
    <>
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">Ask the assistant</h1>
        <p className="text-sm text-muted-foreground">
          Questions about a specific deal? Open it from{" "}
          <Link href="/deals" className="underline underline-offset-4">
            My deals
          </Link>{" "}
          and tap Ask about this deal.
        </p>
      </div>
      <AssistantChat deal={null} />
    </>
  );
}
