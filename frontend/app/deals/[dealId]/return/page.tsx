// The seller confirms the car, keys, and title are back with them, after
// the buyer reported a problem once the car changed hands. Escrow then
// returns the buyer's money (CLAUDE.md D18). The buyer is never refunded
// while still holding the car, so only the seller can do this. A money
// action: step-up and an idempotency key, both handled by <MoneyAction>.
"use client";

import { DealScreen, NotThisStep } from "@/components/deal/deal-screen";
import { MoneyAction } from "@/components/deal/money-action";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { confirmReturn } from "@/lib/api/deals";
import { waitingMessage } from "@/lib/deal-progress";
import { formatCents } from "@/lib/money";

export default function ReturnPage() {
  return (
    <DealScreen>
      {(deal, setDeal) => {
        const terms = deal.terms;
        if (!terms || !deal.available_actions.includes("confirm_return")) {
          return <NotThisStep deal={deal} message={waitingMessage(deal)} />;
        }
        return (
          <Card>
            <CardHeader>
              <CardTitle>Confirm the car is back</CardTitle>
              <CardDescription>
                Only do this once you have the car, every key, and the title back from the buyer. Escrow then returns
                the buyer&apos;s money, and the sale is undone. This can&apos;t be reversed.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              <dl className="text-sm">
                <div className="flex justify-between py-1">
                  <dt>Returned to the buyer</dt>
                  <dd className="tabular-nums">{formatCents(terms.total_due_from_buyer_cents)}</dd>
                </div>
                <div className="flex justify-between py-1">
                  <dt>RightCar fees</dt>
                  <dd>None, the deal didn&apos;t complete</dd>
                </div>
              </dl>
              <MoneyAction
                dealId={deal.id}
                triggerLabel="I have the car back"
                title="Return the buyer's money?"
                description="You're confirming the car, keys, and title are back with you. Escrow returns the buyer's money. It can't be undone."
                confirmLabel="Yes, I have everything back"
                action={(key) => confirmReturn(deal.id, key)}
                onDone={setDeal}
              >
                <p className="text-sm text-muted-foreground">
                  Still waiting on something? Don&apos;t confirm yet. The money stays in escrow until you do.
                </p>
              </MoneyAction>
            </CardContent>
          </Card>
        );
      }}
    </DealScreen>
  );
}
