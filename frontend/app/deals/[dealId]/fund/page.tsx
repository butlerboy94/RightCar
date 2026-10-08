// The buyer funds escrow. The money goes to the licensed escrow partner,
// never to RightCar or the seller, and stays there until the buyer
// releases it after the handoff, or the inspection window ends (CLAUDE.md
// D3, D18). A money action: step-up and
// an idempotency key, both handled by <MoneyAction>.
"use client";

import { DealScreen, NotThisStep } from "@/components/deal/deal-screen";
import { FeeBreakdown } from "@/components/deal/fee-breakdown";
import { MoneyAction } from "@/components/deal/money-action";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { fundEscrow } from "@/lib/api/deals";
import { waitingMessage } from "@/lib/deal-progress";
import { formatCents } from "@/lib/money";

export default function FundPage() {
  return (
    <DealScreen>
      {(deal, setDeal) => {
        const terms = deal.terms;
        if (!terms || !deal.available_actions.includes("fund")) {
          return <NotThisStep deal={deal} message={waitingMessage(deal)} />;
        }
        const total = formatCents(terms.total_due_from_buyer_cents);
        return (
          <Card>
            <CardHeader>
              <CardTitle>Fund escrow</CardTitle>
              <CardDescription>
                Your money goes to a licensed escrow company, not to the seller and not to RightCar. It stays there
                until you meet, sign, confirm you have the car and keys, and release it. If you don&apos;t release it
                or report a problem within {terms.inspection_window_hours} hours of the handoff, it releases to the
                seller automatically.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              <FeeBreakdown terms={terms} role="buyer" />
              {deal.is_demo_mode && (
                <p className="rounded-md bg-amber-100 p-3 text-sm text-amber-950 dark:bg-amber-900 dark:text-amber-50">
                  Demo: escrow is simulated. No money moves, and funding is confirmed instantly.
                </p>
              )}
              <MoneyAction
                dealId={deal.id}
                triggerLabel={`Fund ${total}`}
                title={`Send ${total} to escrow?`}
                description="It's held until you release it at the handoff. If the deal falls through, it comes back to you."
                confirmLabel={`Yes, fund ${total}`}
                action={(key) => fundEscrow(deal.id, key)}
                onDone={setDeal}
              >
                <p className="text-sm text-muted-foreground">
                  For your security, you&apos;ll confirm it&apos;s you first.
                </p>
              </MoneyAction>
            </CardContent>
          </Card>
        );
      }}
    </DealScreen>
  );
}
