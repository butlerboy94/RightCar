// Inviting the other person: enter how you'll reach them, then copy or
// share the link. Delivery is up to the person for now (text it, send it
// in Marketplace chat), RightCar doesn't send it itself yet (see
// backend apps/deals/invites.py).
"use client";

import { useState, useSyncExternalStore } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { errorMessage } from "@/lib/api/client";
import { inviteOtherParty, type Deal } from "@/lib/api/deals";
import { otherRole } from "@/lib/deal-progress";

export function InviteForm({ deal, onInvited }: { deal: Deal; onInvited: (deal: Deal) => void }) {
  const [contact, setContact] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      const result = await inviteOtherParty(deal.id, contact);
      onInvited(result.deal);
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-3">
      <Label htmlFor="invite-contact">The {otherRole(deal.my_role)}&apos;s email or phone number</Label>
      <Input
        id="invite-contact"
        value={contact}
        onChange={(event) => setContact(event.target.value)}
        autoComplete="off"
        required
      />
      <Button type="submit" size="lg" className="h-12" disabled={busy}>
        {busy ? "Creating link…" : "Create invite link"}
      </Button>
    </form>
  );
}

const noop = () => () => {};
const browserCanShare = () => typeof navigator.share === "function";

export function InviteLink({ url }: { url: string }) {
  // Read on the client only, the server render has no navigator.
  const canShare = useSyncExternalStore(noop, browserCanShare, () => false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(url);
      toast.success("Link copied.");
    } catch {
      toast.error("Couldn't copy. Press and hold the link to copy it.");
    }
  }

  async function share() {
    try {
      await navigator.share({ title: "Join my RightCar deal", url });
    } catch {
      // Closing the share sheet throws too, and that's not an error.
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm text-muted-foreground">
        Send this link to the other person. It works for 7 days, and only the first person to open it can join.
      </p>
      <Input readOnly value={url} onFocus={(event) => event.target.select()} aria-label="Invite link" />
      <div className="flex gap-2">
        {canShare && (
          <Button className="h-11 flex-1" onClick={share}>
            Share
          </Button>
        )}
        <Button variant="secondary" className="h-11 flex-1" onClick={copy}>
          Copy link
        </Button>
      </div>
    </div>
  );
}
