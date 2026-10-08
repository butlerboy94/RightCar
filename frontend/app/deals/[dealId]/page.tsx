// The deal overview: what this deal is, where it stands, and the one
// thing to do next. Every step screen links back here, and this screen
// keeps itself current by polling (hooks/use-deal.ts), so when the other
// person acts, it changes within seconds.
"use client";

import Link from "next/link";
import { useState } from "react";
import { MessageCircleQuestion } from "lucide-react";
import { toast } from "sonner";

import { DealScreen } from "@/components/deal/deal-screen";
import { DealTimeline } from "@/components/deal/deal-timeline";
import { InviteForm, InviteLink } from "@/components/deal/invite-panel";
import { NextStep } from "@/components/deal/next-step";
import { InstallPrompt } from "@/components/pwa";
import { ResponsiveDialog } from "@/components/responsive-dialog";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { errorMessage } from "@/lib/api/client";
import { cancelDeal, disputeDeal, type Deal } from "@/lib/api/deals";
import type { Schemas } from "@/lib/api/client";
import { DEAL_ACTIONS, HANDOFF_PROBLEM_LABELS } from "@/lib/deal-actions";
import { DEAL_STATE_DESCRIPTIONS } from "@/lib/deal-states";

const IDENTITY_LABELS: Record<Deal["parties"][number]["identity_status"], string> = {
  not_started: "Not verified yet",
  pending: "Checking…",
  verified: "Identity verified",
  needs_retry: "ID check needs another try",
  rejected: "Identity check didn't pass",
};

function People({ deal }: { deal: Deal }) {
  return (
    <Card size="sm">
      <CardHeader>
        <CardTitle>Who&apos;s on this deal</CardTitle>
      </CardHeader>
      <CardContent>
        <ul className="flex flex-col gap-2 text-sm">
          {deal.parties.map((party) => (
            <li key={party.role} className="flex justify-between gap-2">
              <span>
                <span className="capitalize">{party.role}</span>
                {party.is_me ? " (you)" : party.first_name ? `: ${party.first_name}` : ""}
              </span>
              <span className="text-muted-foreground">
                {party.joined ? IDENTITY_LABELS[party.identity_status] : "Hasn't joined yet"}
              </span>
            </li>
          ))}
          {deal.parties.length === 1 && (
            <li className="text-muted-foreground">The other person hasn&apos;t been invited yet.</li>
          )}
        </ul>
      </CardContent>
    </Card>
  );
}

/** Cancel (before funding) or report a problem (after), each behind a
 * confirmation, since neither can be undone from here. After the handoff
 * the buyer also picks what's wrong from a short list, since a private
 * sale is as-is (CLAUDE.md D18). */
function StopDeal({ deal, setDeal }: { deal: Deal; setDeal: (deal: Deal) => void }) {
  const [open, setOpen] = useState<"cancel" | "dispute" | null>(null);
  const [reason, setReason] = useState("");
  const [reasonCode, setReasonCode] = useState<Schemas["ReasonCodeEnum"]>();
  const [busy, setBusy] = useState(false);
  const canCancel = deal.available_actions.includes("cancel");
  const canDispute = deal.available_actions.includes("dispute");
  if (!canCancel && !canDispute) return null;
  const afterHandoff = deal.state === "handoff_confirmed";

  async function confirm() {
    setBusy(true);
    try {
      setDeal(
        open === "cancel"
          ? await cancelDeal(deal.id)
          : await disputeDeal(deal.id, reason, afterHandoff ? reasonCode : undefined),
      );
      setOpen(null);
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  const action = open ? DEAL_ACTIONS[open] : null;
  return (
    <>
      <div className="flex justify-center">
        {canCancel && (
          <Button variant="link" className="text-muted-foreground" onClick={() => setOpen("cancel")}>
            {DEAL_ACTIONS.cancel.label}
          </Button>
        )}
        {canDispute && (
          <Button variant="link" className="text-muted-foreground" onClick={() => setOpen("dispute")}>
            {DEAL_ACTIONS.dispute.label}
          </Button>
        )}
      </div>
      <ResponsiveDialog
        open={open !== null}
        onOpenChange={(isOpen) => !isOpen && setOpen(null)}
        title={action?.label ?? ""}
        description={action?.description}
      >
        <div className="flex flex-col gap-3 pb-4">
          {open === "dispute" && afterHandoff && (
            <fieldset className="flex flex-col gap-2">
              <legend className="mb-1 text-sm font-medium">What doesn&apos;t match the documents?</legend>
              {(Object.keys(HANDOFF_PROBLEM_LABELS) as Schemas["ReasonCodeEnum"][]).map((code) => (
                <label key={code} className="flex items-center gap-2 rounded-md border p-3 text-sm">
                  <input
                    type="radio"
                    name="dispute-reason-code"
                    value={code}
                    checked={reasonCode === code}
                    onChange={() => setReasonCode(code)}
                  />
                  {HANDOFF_PROBLEM_LABELS[code]}
                </label>
              ))}
              <p className="text-xs text-muted-foreground">
                A private sale is as-is, so these are the problems that count once you have the car. The money stays
                in escrow while it&apos;s sorted out.
              </p>
            </fieldset>
          )}
          {open === "dispute" && (
            <>
              <Label htmlFor="dispute-reason">{afterHandoff ? "Tell us more" : "What went wrong?"}</Label>
              <textarea
                id="dispute-reason"
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                rows={4}
                className="rounded-md border bg-transparent p-2 text-sm"
                required
              />
            </>
          )}
          <Button
            variant="destructive"
            size="lg"
            className="h-12"
            onClick={confirm}
            disabled={busy || (open === "dispute" && (!reason.trim() || (afterHandoff && !reasonCode)))}
          >
            {open === "cancel" ? "Yes, cancel the deal" : "Report the problem"}
          </Button>
          <Button variant="ghost" onClick={() => setOpen(null)}>
            Keep going
          </Button>
        </div>
      </ResponsiveDialog>
    </>
  );
}

/** The way into this deal's assistant (CLAUDE.md section 9). */
function AskAboutThisDeal({ deal }: { deal: Deal }) {
  return (
    <Link
      href={`/deals/${deal.id}/assistant`}
      className="flex items-center gap-3 rounded-lg border p-4 hover:bg-muted"
    >
      <MessageCircleQuestion className="size-5 shrink-0 text-muted-foreground" aria-hidden />
      <span className="flex flex-col">
        <span className="text-sm font-medium">Ask about this deal</span>
        <span className="text-xs text-muted-foreground">Fees, documents, and what happens next, in plain words.</span>
      </span>
    </Link>
  );
}

export default function DealOverviewPage() {
  return (
    <DealScreen isOverview>
      {(deal, setDeal) => (
        <>
          <NextStep
            deal={deal}
            inviteSlot={
              deal.available_actions.includes("invite") ? (
                <InviteForm deal={deal} onInvited={setDeal} />
              ) : deal.invite_url ? (
                <InviteLink url={deal.invite_url} contact={deal.invite_contact} />
              ) : null
            }
          />
          <InstallPrompt />
          <AskAboutThisDeal deal={deal} />
          <People deal={deal} />
          <Card size="sm">
            <CardHeader>
              <CardTitle>Progress</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-3">
              <p className="text-sm text-muted-foreground">{DEAL_STATE_DESCRIPTIONS[deal.state]}</p>
              <DealTimeline deal={deal} />
            </CardContent>
          </Card>
          <StopDeal deal={deal} setDeal={setDeal} />
        </>
      )}
    </DealScreen>
  );
}
