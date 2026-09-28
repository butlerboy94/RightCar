// Identity verification. In demo mode this is a simulated check that
// always passes a few seconds later (the mock identity adapter), and the
// screen says so plainly (CLAUDE.md section 17 rule 14). With a real
// provider (Persona) this is where their ID capture would open, with a
// manual fallback for anyone whose camera won't cooperate (section 11).
"use client";

import { useState } from "react";
import { toast } from "sonner";

import { DealScreen, NotThisStep } from "@/components/deal/deal-screen";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { errorMessage } from "@/lib/api/client";
import { verifyIdentity } from "@/lib/api/deals";
import { waitingMessage } from "@/lib/deal-progress";

export default function VerifyPage() {
  const [busy, setBusy] = useState(false);

  return (
    <DealScreen>
      {(deal, setDeal) => {
        const me = deal.parties.find((p) => p.is_me);
        const canVerify = deal.available_actions.includes("verify_identity");

        if (me?.identity_status === "verified") {
          return <NotThisStep deal={deal} message={`You're verified. ${waitingMessage(deal)}`} />;
        }
        if (me?.identity_status === "pending") {
          return (
            <Card>
              <CardHeader>
                <CardTitle>Checking your identity…</CardTitle>
                <CardDescription aria-live="polite">This usually takes a few seconds.</CardDescription>
              </CardHeader>
            </Card>
          );
        }
        if (!canVerify) {
          return <NotThisStep deal={deal} message={waitingMessage(deal)} />;
        }

        async function start() {
          setBusy(true);
          try {
            setDeal(await verifyIdentity(deal.id));
          } catch (error) {
            toast.error(errorMessage(error));
          } finally {
            setBusy(false);
          }
        }

        return (
          <Card>
            <CardHeader>
              <CardTitle>Verify your identity</CardTitle>
              <CardDescription>
                Both the buyer and the seller verify who they are, so neither of you is dealing with a stranger
                you can&apos;t trust. RightCar never stores your ID images, only the result.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-3">
              {deal.is_demo_mode && (
                <p className="rounded-md bg-amber-100 p-3 text-sm text-amber-950 dark:bg-amber-900 dark:text-amber-50">
                  Demo: this is a simulated check. No ID is collected, and it always passes.
                </p>
              )}
              <Button size="lg" className="h-12" onClick={start} disabled={busy}>
                {busy ? "Starting…" : deal.is_demo_mode ? "Run the simulated ID check" : "Start ID check"}
              </Button>
            </CardContent>
          </Card>
        );
      }}
    </DealScreen>
  );
}
