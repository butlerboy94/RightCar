// The confirm drawer for a money action (funding escrow, releasing funds).
// Two protections live here (CLAUDE.md sections 5.5 and 8):
//
// 1. An idempotency key is made the moment the drawer opens and reused
//    for every retry of that one action. If a parking-lot connection
//    drops after tapping "Release" and the person taps again, the server
//    sees the same key and does it once.
// 2. Step-up: if the server says this needs a fresh confirmation
//    ("step_up_required"), the drawer asks for a passkey (or an
//    authenticator code), then retries automatically with the same key.
"use client";

import { useEffect, useState } from "react";
import { toast } from "sonner";

import { ResponsiveDialog } from "@/components/responsive-dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { stepUpOptions, stepUpWithCode, stepUpWithPasskey } from "@/lib/api/auth";
import { ApiError, errorMessage } from "@/lib/api/client";
import type { Deal } from "@/lib/api/deals";
import { createIdempotencyKey } from "@/lib/idempotency";

type Phase = "confirm" | "step_up" | "working";

interface MoneyActionProps {
  dealId: string;
  /** The button that opens the drawer. */
  triggerLabel: string;
  title: string;
  description: string;
  confirmLabel: string;
  /** Shown in the drawer above the confirm button, e.g. the amount. */
  children: React.ReactNode;
  action: (idempotencyKey: string) => Promise<Deal>;
  onDone: (deal: Deal) => void;
}

export function MoneyAction({
  dealId,
  triggerLabel,
  title,
  description,
  confirmLabel,
  children,
  action,
  onDone,
}: MoneyActionProps) {
  const [open, setOpen] = useState(false);
  const [key, setKey] = useState("");
  const [phase, setPhase] = useState<Phase>("confirm");

  function openDrawer() {
    // One key per opening of the drawer, never per tap (section 5.5).
    setKey(createIdempotencyKey());
    setPhase("confirm");
    setOpen(true);
  }

  async function attempt() {
    setPhase("working");
    try {
      const deal = await action(key);
      setOpen(false);
      onDone(deal);
    } catch (error) {
      if (error instanceof ApiError && error.code === "step_up_required") {
        setPhase("step_up");
        return;
      }
      toast.error(errorMessage(error));
      setPhase("confirm");
    }
  }

  return (
    <>
      <Button size="lg" className="h-12 w-full" onClick={openDrawer}>
        {triggerLabel}
      </Button>
      <ResponsiveDialog open={open} onOpenChange={setOpen} title={title} description={description}>
        <div className="flex flex-col gap-4 pb-4">
          {children}
          {phase === "step_up" ? (
            <StepUp dealId={dealId} onVerified={attempt} />
          ) : (
            <Button size="lg" className="h-12" onClick={attempt} disabled={phase === "working"}>
              {phase === "working" ? "Working…" : confirmLabel}
            </Button>
          )}
          <Button variant="ghost" onClick={() => setOpen(false)}>
            Not now
          </Button>
        </div>
      </ResponsiveDialog>
    </>
  );
}

/** "Confirm it's you": passkey first, authenticator code as the fallback.
 * The server remembers a success for 5 minutes, for this deal only. */
function StepUp({ dealId, onVerified }: { dealId: string; onVerified: () => void }) {
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [methods, setMethods] = useState<string[]>();

  // Ask up front which methods this person has, so someone with only an
  // authenticator app never sees a passkey button that can't work.
  useEffect(() => {
    stepUpOptions(dealId)
      .then((options) => setMethods(options.methods))
      .catch((error) => toast.error(errorMessage(error)));
  }, [dealId]);

  async function withPasskey() {
    setBusy(true);
    try {
      // Fresh options every time: each passkey challenge is single use.
      const options = await stepUpOptions(dealId);
      setMethods(options.methods);
      await stepUpWithPasskey(dealId, options.passkey_options);
      onVerified();
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  async function withCode(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      await stepUpWithCode(dealId, code);
      onVerified();
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  const passkeyAvailable = methods?.includes("passkey") ?? false;
  const codeAvailable = methods?.includes("authenticator") ?? false;
  if (methods === undefined) {
    return <p className="text-sm text-muted-foreground">One moment…</p>;
  }

  return (
    <div className="flex flex-col gap-3 rounded-lg border p-3">
      <p className="text-sm font-medium">For your security, confirm it&apos;s you.</p>
      {passkeyAvailable && (
        <Button size="lg" className="h-12" onClick={withPasskey} disabled={busy}>
          Confirm with passkey
        </Button>
      )}
      {codeAvailable && (
      <form onSubmit={withCode} className="flex flex-col gap-2">
        <Label htmlFor="step-up-code">
          {passkeyAvailable ? "Or enter a code from your authenticator app" : "Enter a code from your authenticator app"}
        </Label>
        <div className="flex gap-2">
          <Input
            id="step-up-code"
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={7}
            value={code}
            onChange={(event) => setCode(event.target.value)}
            className="h-11"
          />
          <Button type="submit" variant="secondary" className="h-11" disabled={busy || code.length < 6}>
            Confirm
          </Button>
        </div>
      </form>
      )}
    </div>
  );
}
