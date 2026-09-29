// "My deals": every deal the signed-in person is the buyer or seller on,
// newest activity first, with the ones waiting on them marked.
"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { Loading } from "@/components/app-shell";
import { vehicleName } from "@/components/deal/deal-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useRequireSession } from "@/hooks/use-session";
import { listDeals } from "@/lib/api/deals";
import { DEAL_STATE_LABELS, finishedBadge } from "@/lib/deal-states";
import { formatCents } from "@/lib/money";

export default function DealsPage() {
  const { user } = useRequireSession();
  // Refreshes when you come back to the tab, a cheap way to notice the
  // other side acting without polling a whole list.
  const deals = useQuery({ queryKey: ["deals"], queryFn: listDeals, enabled: Boolean(user) });

  if (!user || deals.isPending) return <Loading />;

  return (
    <>
      <div className="flex items-center justify-between gap-2">
        <h1 className="text-2xl font-semibold tracking-tight">My deals</h1>
        <Button asChild>
          <Link href="/deals/new">Start a deal</Link>
        </Button>
      </div>
      {deals.data?.length === 0 ? (
        <div className="flex flex-col gap-2 rounded-lg border p-6 text-center">
          <p className="font-medium">No deals yet</p>
          <p className="text-sm text-muted-foreground">
            Found a car (or a buyer) on Marketplace, Craigslist, or anywhere else? Start a deal and invite the
            other person.
          </p>
        </div>
      ) : (
        <ul className="flex flex-col gap-2">
          {deals.data?.map((deal) => (
            <li key={deal.id}>
              <Link href={`/deals/${deal.id}`} className="flex flex-col gap-1 rounded-lg border p-4 hover:bg-muted">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium">{vehicleName(deal.vehicle)}</span>
                  {finishedBadge(deal.state) ? (
                    <Badge variant="secondary">{finishedBadge(deal.state)}</Badge>
                  ) : (
                    deal.needs_my_action && <Badge>Your turn</Badge>
                  )}
                </div>
                <span className="text-sm text-muted-foreground">
                  {DEAL_STATE_LABELS[deal.state]} · {formatCents(deal.price_cents)} · you&apos;re the {deal.my_role}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      <p className="text-center text-sm text-muted-foreground">
        Questions about how RightCar works?{" "}
        <Link href="/assistant" className="underline underline-offset-4">
          Ask the assistant
        </Link>
      </p>
    </>
  );
}
