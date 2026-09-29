// Everything every deal screen needs before it can show anything: a
// signed-in person, the deal loaded (and polling, hooks/use-deal.ts),
// and a clear message if the deal doesn't exist or isn't theirs. Step
// screens also get a way back to the overview.
"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { ChevronLeft } from "lucide-react";

import { Loading } from "@/components/app-shell";
import { DealHeader } from "@/components/deal/deal-header";
import { Button } from "@/components/ui/button";
import { useDeal, useSetDeal } from "@/hooks/use-deal";
import { useRequireSession } from "@/hooks/use-session";
import { ApiError } from "@/lib/api/client";
import type { Deal } from "@/lib/api/deals";

/** The "Back to deal" link at the top of every screen that belongs to a
 * deal, including ones outside DealScreen (the titling checklist). */
export function BackToDeal({ dealId }: { dealId: string }) {
  return (
    <Link
      href={`/deals/${dealId}`}
      className="-mb-2 flex w-fit items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
    >
      <ChevronLeft className="size-4" aria-hidden />
      Back to deal
    </Link>
  );
}

export function useDealId(): string {
  const params = useParams<{ dealId: string }>();
  return params.dealId;
}

interface DealScreenProps {
  /** Step screens show a "Back to deal" link, the overview doesn't. */
  isOverview?: boolean;
  children: (deal: Deal, setDeal: (deal: Deal) => void) => React.ReactNode;
}

export function DealScreen({ isOverview = false, children }: DealScreenProps) {
  const dealId = useDealId();
  const { user } = useRequireSession();
  const query = useDeal(dealId);
  const setDeal = useSetDeal();

  if (!user) return <Loading />;
  if (query.error) {
    const notFound = query.error instanceof ApiError && query.error.status === 404;
    return (
      <div className="flex flex-col gap-4 py-8 text-center">
        <h1 className="text-xl font-semibold">{notFound ? "Deal not found" : "Couldn't load this deal"}</h1>
        <p className="text-sm text-muted-foreground">
          {notFound
            ? "This deal doesn't exist, or you're not the buyer or seller on it."
            : "Check your connection and try again."}
        </p>
        <Button asChild variant="secondary">
          <Link href="/deals">Back to my deals</Link>
        </Button>
      </div>
    );
  }
  if (!query.data) return <Loading />;

  return (
    <>
      {!isOverview && <BackToDeal dealId={dealId} />}
      <DealHeader deal={query.data} />
      {children(query.data, setDeal)}
    </>
  );
}

/** Shown on a step screen when the deal has already moved past it (or
 * isn't there yet), so a stale tab never shows buttons that won't work. */
export function NotThisStep({ deal, message }: { deal: Deal; message: string }) {
  return (
    <div className="flex flex-col gap-4 rounded-lg border p-4">
      <p className="text-sm">{message}</p>
      <Button asChild>
        <Link href={`/deals/${deal.id}`}>Go to the deal</Link>
      </Button>
    </div>
  );
}
