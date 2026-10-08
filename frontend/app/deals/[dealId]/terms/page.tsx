// Terms: either person proposes the price and handoff details, and both
// accept the exact same version (CLAUDE.md section 6.3). Proposing again
// replaces the old version, and both have to accept the new one. The fee
// breakdown is shown before anyone accepts (guiding principle: no
// surprises).
"use client";

import { useState } from "react";
import { toast } from "sonner";

import { DealScreen, NotThisStep } from "@/components/deal/deal-screen";
import { FeeBreakdown } from "@/components/deal/fee-breakdown";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { errorMessage } from "@/lib/api/client";
import { acceptTerms, proposeTerms, type Deal } from "@/lib/api/deals";
import { otherRole, waitingMessage } from "@/lib/deal-progress";
import { formatCentsPlain, parseDollarsToCents } from "@/lib/money";

function ProposeForm({ deal, onDone }: { deal: Deal; onDone: (deal: Deal) => void }) {
  const start = deal.terms?.price_cents ?? deal.asking_price_cents;
  const [price, setPrice] = useState(formatCentsPlain(start));
  const [details, setDetails] = useState(deal.terms?.handoff_details ?? "");
  const [busy, setBusy] = useState(false);
  const cents = parseDollarsToCents(price);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (cents === null || cents <= 0) return;
    setBusy(true);
    try {
      onDone(await proposeTerms(deal.id, { price_cents: cents, handoff_details: details }));
      toast.success(`Sent to the ${otherRole(deal.my_role)}.`);
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <div className="flex flex-col gap-2">
        <Label htmlFor="price">Price</Label>
        <div className="relative">
          <span className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted-foreground">$</span>
          <Input
            id="price"
            inputMode="decimal"
            value={price}
            onChange={(event) => setPrice(event.target.value)}
            className="h-12 pl-7 text-lg"
            aria-invalid={cents === null}
            required
          />
        </div>
        {cents === null && <p className="text-xs text-destructive">Enter a dollar amount, like 24,500.</p>}
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="details">Where and when you&apos;ll meet (optional)</Label>
        <textarea
          id="details"
          value={details}
          onChange={(event) => setDetails(event.target.value)}
          rows={3}
          placeholder="Saturday 10am, the bank parking lot on Main St."
          className="rounded-md border bg-transparent p-2 text-sm"
        />
      </div>
      <Button type="submit" size="lg" className="h-12" disabled={busy || cents === null || cents <= 0}>
        {deal.terms ? "Propose new terms" : "Propose terms"}
      </Button>
    </form>
  );
}

export default function TermsPage() {
  const [busy, setBusy] = useState(false);
  const [proposing, setProposing] = useState(false);

  return (
    <DealScreen>
      {(deal, setDeal) => {
        if (deal.state !== "vehicle_verified") {
          return <NotThisStep deal={deal} message={waitingMessage(deal)} />;
        }
        const terms = deal.terms;
        const iAccepted = terms && (deal.my_role === "buyer" ? terms.accepted_by_buyer : terms.accepted_by_seller);

        async function accept() {
          if (!terms) return;
          setBusy(true);
          try {
            setDeal(await acceptTerms(deal.id, terms.id));
          } catch (error) {
            toast.error(errorMessage(error));
          } finally {
            setBusy(false);
          }
        }

        return (
          <>
            {terms && !proposing && (
              <Card>
                <CardHeader>
                  <CardTitle>Terms, version {terms.version}</CardTitle>
                  <CardDescription>
                    {iAccepted ? waitingMessage(deal) : "Review the numbers. Nothing is charged until the deal completes."}
                  </CardDescription>
                </CardHeader>
                <CardContent className="flex flex-col gap-4">
                  <FeeBreakdown terms={terms} role={deal.my_role} />
                  <p className="text-sm text-muted-foreground">
                    After you both confirm the handoff, the buyer has {terms.inspection_window_hours} hours to release
                    the funds or report a problem with the title, the VIN, or the mileage. If they do neither, the funds
                    release to the seller automatically.
                  </p>
                  {terms.handoff_details && (
                    <div className="text-sm">
                      <p className="font-medium">Handoff</p>
                      <p className="whitespace-pre-wrap text-muted-foreground">{terms.handoff_details}</p>
                    </div>
                  )}
                  {!iAccepted && (
                    <Button size="lg" className="h-12" onClick={accept} disabled={busy}>
                      {busy ? "Accepting…" : "Accept these terms"}
                    </Button>
                  )}
                  <Button variant="outline" onClick={() => setProposing(true)}>
                    Propose different terms
                  </Button>
                </CardContent>
              </Card>
            )}
            {(!terms || proposing) && (
              <Card>
                <CardHeader>
                  <CardTitle>{terms ? "Propose different terms" : "Propose terms"}</CardTitle>
                  <CardDescription>
                    The {otherRole(deal.my_role)} will need to accept them. You&apos;ll both see the same numbers.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <ProposeForm
                    deal={deal}
                    onDone={(updated) => {
                      setDeal(updated);
                      setProposing(false);
                    }}
                  />
                </CardContent>
              </Card>
            )}
          </>
        );
      }}
    </DealScreen>
  );
}
