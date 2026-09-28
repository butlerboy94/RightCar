// "Your next step" on the deal overview: the one thing this person should
// do now, as a big button, or a plain sentence saying what the deal is
// waiting on. Driven entirely by the server's available_actions
// (apps/deals/api/actions.py).
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { Deal } from "@/lib/api/deals";
import { actionHref, DEAL_ACTIONS, primaryAction } from "@/lib/deal-actions";
import { waitingMessage } from "@/lib/deal-progress";
import { TERMINAL_STATES } from "@/lib/deal-states";

export function NextStep({ deal, inviteSlot }: { deal: Deal; inviteSlot: React.ReactNode }) {
  const action = primaryAction(deal.available_actions);

  if (action === "invite") {
    return (
      <Card>
        <CardHeader>
          <CardTitle>{DEAL_ACTIONS.invite.label}</CardTitle>
          <CardDescription>{DEAL_ACTIONS.invite.description}</CardDescription>
        </CardHeader>
        <CardContent>{inviteSlot}</CardContent>
      </Card>
    );
  }

  if (action) {
    const info = DEAL_ACTIONS[action];
    return (
      <Card>
        <CardHeader>
          <CardTitle>Your next step</CardTitle>
          <CardDescription>{info.description}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <Button asChild size="lg" className="h-12 w-full">
            <Link href={actionHref(deal.id, info.route)}>{info.label}</Link>
          </Button>
          {/* A deal can be waiting on the other person while you have
              something optional to do too (verify while they join). */}
          <p className="text-xs text-muted-foreground">{waitingMessage(deal)}</p>
          {/* The invite link stays reachable while it's still unclaimed,
              even when there's something else to do meanwhile. */}
          {inviteSlot && <div className="border-t pt-3">{inviteSlot}</div>}
        </CardContent>
      </Card>
    );
  }

  const finished = TERMINAL_STATES.includes(deal.state);
  return (
    <Card>
      <CardHeader>
        <CardTitle>{finished ? "All done" : "Nothing for you to do right now"}</CardTitle>
        <CardDescription aria-live="polite">{waitingMessage(deal)}</CardDescription>
      </CardHeader>
      {inviteSlot && <CardContent>{inviteSlot}</CardContent>}
    </Card>
  );
}
