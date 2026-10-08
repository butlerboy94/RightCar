// The buyer releases the funds to the seller, the last step of the sale.
// A money action: step-up and an idempotency key, both handled by
// <MoneyAction>. The deal closes on its own once escrow confirms. If the
// buyer neither releases nor reports a problem before the inspection
// window ends, the funds release on their own (CLAUDE.md D18), and this
// screen counts down to that.
"use client";

import { DealScreen, NotThisStep } from "@/components/deal/deal-screen";
import { MoneyAction } from "@/components/deal/money-action";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { approveRelease } from "@/lib/api/deals";
import { formatTimeLeft, waitingMessage } from "@/lib/deal-progress";
import { formatCents } from "@/lib/money";

export default function ReleasePage() {
  return (
    <DealScreen>
      {(deal, setDeal) => {
        const terms = deal.terms;
        if (!terms || !deal.available_actions.includes("approve_release")) {
          return <NotThisStep deal={deal} message={waitingMessage(deal)} />;
        }
        const price = formatCents(terms.price_cents);
        // Only while the window is running. After a dispute there's no
        // countdown: the money stays held until it's sorted out.
        const dueAt = deal.state === "handoff_confirmed" ? deal.release.release_due_at : null;
        return (
          <Card>
            <CardHeader>
              <CardTitle>Release the funds</CardTitle>
              <CardDescription>
                Only do this once you have the car, the keys, and the signed title. Releasing pays the seller and
                can&apos;t be undone.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              {dueAt && (
                <p className="rounded-md bg-muted p-3 text-sm" aria-live="polite">
                  If you don&apos;t release the funds or report a problem, they release to the seller automatically
                  in <span className="font-medium">{formatTimeLeft(dueAt)}</span>.
                </p>
              )}
              <dl className="text-sm">
                <div className="flex justify-between py-1">
                  <dt>Seller receives</dt>
                  <dd className="tabular-nums">{formatCents(terms.seller_proceeds_cents)}</dd>
                </div>
                <div className="flex justify-between py-1">
                  <dt>Fees (buyer and seller)</dt>
                  <dd className="tabular-nums">
                    {formatCents(terms.buyer_fee_cents)} + {formatCents(terms.seller_fee_cents)}
                  </dd>
                </div>
              </dl>
              <MoneyAction
                dealId={deal.id}
                triggerLabel="Release the funds"
                title={`Pay the seller for the ${price} sale?`}
                description="This releases the money from escrow to the seller. It can't be undone."
                confirmLabel="Yes, release the funds"
                action={(key) => approveRelease(deal.id, key)}
                onDone={setDeal}
              >
                <p className="text-sm text-muted-foreground">
                  Something wrong with the title, the VIN, or the mileage? Don&apos;t release. Go back and report a
                  problem instead, and the money stays in escrow.
                </p>
              </MoneyAction>
            </CardContent>
          </Card>
        );
      }}
    </DealScreen>
  );
}
