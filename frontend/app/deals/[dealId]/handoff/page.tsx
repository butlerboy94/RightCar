// The handoff, in person, after funding (CLAUDE.md D12): the seller
// records the mileage, both people read and sign the bill of sale and
// the odometer disclosure, then both confirm the car and keys changed
// hands. This screen polls every 3 seconds in these states, so each
// phone follows the other almost immediately.
"use client";

import { useState } from "react";
import { toast } from "sonner";

import { DealScreen, NotThisStep } from "@/components/deal/deal-screen";
import { ResponsiveDialog } from "@/components/responsive-dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { errorMessage, type Schemas } from "@/lib/api/client";
import { confirmHandoff, recordOdometer, signDocument, type Deal, type DealDocument } from "@/lib/api/deals";
import { otherRole, waitingMessage } from "@/lib/deal-progress";

type OdometerStatus = Schemas["OdometerStatusEnum"];

const ODOMETER_STATUS_LABELS: Record<OdometerStatus, string> = {
  actual: "This is the actual mileage",
  exceeds_mechanical_limits: "The mileage has rolled over (exceeds the odometer's limits)",
  not_actual: "This is NOT the actual mileage (the odometer was replaced or is broken)",
};

function OdometerForm({ deal, onDone }: { deal: Deal; onDone: (deal: Deal) => void }) {
  const [miles, setMiles] = useState(deal.odometer.reading_miles?.toString() ?? "");
  const [status, setStatus] = useState<OdometerStatus>(deal.odometer.status);
  const [busy, setBusy] = useState(false);
  const reading = /^\d+$/.test(miles.replaceAll(",", "")) ? Number(miles.replaceAll(",", "")) : null;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (reading === null) return;
    setBusy(true);
    try {
      onDone(await recordOdometer(deal.id, { reading_miles: reading, status }));
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <div className="flex flex-col gap-2">
        <Label htmlFor="miles">What does the odometer show right now?</Label>
        <Input
          id="miles"
          inputMode="numeric"
          value={miles}
          onChange={(event) => setMiles(event.target.value)}
          className="h-12 text-lg"
          aria-invalid={miles !== "" && reading === null}
          required
        />
        <p className="text-xs text-muted-foreground">Whole miles, no tenths.</p>
      </div>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-sm font-medium">The reading is</legend>
        {(Object.keys(ODOMETER_STATUS_LABELS) as OdometerStatus[]).map((value) => (
          <label key={value} className="flex items-start gap-2 text-sm">
            <input
              type="radio"
              name="odometer-status"
              value={value}
              checked={status === value}
              onChange={() => setStatus(value)}
              className="mt-1"
            />
            {ODOMETER_STATUS_LABELS[value]}
          </label>
        ))}
      </fieldset>
      <Button type="submit" size="lg" className="h-12" disabled={busy || reading === null}>
        {deal.odometer.reading_miles === null ? "Save mileage" : "Correct mileage"}
      </Button>
    </form>
  );
}

/** One document: open it, then sign it. Signing sends back the
 * fingerprint of the version that was open, so nobody signs a version
 * they didn't see (backend sign_document()). */
function DocumentRow({ deal, document, onSigned }: { deal: Deal; document: DealDocument; onSigned: (deal: Deal) => void }) {
  const [viewedHash, setViewedHash] = useState<string>();
  const [open, setOpen] = useState(false);
  const [typedName, setTypedName] = useState("");
  const [busy, setBusy] = useState(false);
  const viewedThisVersion = viewedHash === document.content_sha256;

  async function sign() {
    setBusy(true);
    try {
      onSigned(
        await signDocument(deal.id, {
          document_id: document.id,
          typed_name: typedName,
          viewed_sha256: document.content_sha256,
        }),
      );
      setOpen(false);
      toast.success(`${document.title} signed.`);
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="flex flex-col gap-2 rounded-lg border p-3">
      <div className="flex items-center justify-between gap-2">
        <p className="font-medium">{document.title}</p>
        <div className="flex gap-1">
          {document.signed_by_me && <Badge variant="secondary">You signed</Badge>}
          {document.signed_by_other && (
            <Badge variant="secondary" className="capitalize">
              {otherRole(deal.my_role)} signed
            </Badge>
          )}
        </div>
      </div>
      <Button asChild variant="outline" className="h-11">
        <a
          href={document.signed_view_url ?? document.view_url}
          target="_blank"
          rel="noopener"
          onClick={() => setViewedHash(document.content_sha256)}
        >
          {document.signed_view_url ? "Open the signed copy" : "Read the document"}
        </a>
      </Button>
      {!document.signed_by_me && document.status === "awaiting_signatures" && (
        <>
          <Button className="h-11" disabled={!viewedThisVersion} onClick={() => setOpen(true)}>
            Sign
          </Button>
          {!viewedThisVersion && <p className="text-xs text-muted-foreground">Open and read it first.</p>}
          <ResponsiveDialog
            open={open}
            onOpenChange={setOpen}
            title={`Sign the ${document.title.toLowerCase()}`}
            description={deal.consent_text}
          >
            <div className="flex flex-col gap-3 pb-4">
              <Label htmlFor={`name-${document.id}`}>Type your full legal name</Label>
              <Input
                id={`name-${document.id}`}
                autoComplete="name"
                value={typedName}
                onChange={(event) => setTypedName(event.target.value)}
                className="h-12"
              />
              <Button size="lg" className="h-12" onClick={sign} disabled={busy || !typedName.trim()}>
                {busy ? "Signing…" : "Sign"}
              </Button>
              <Button variant="ghost" onClick={() => setOpen(false)}>
                Not yet
              </Button>
            </div>
          </ResponsiveDialog>
        </>
      )}
    </li>
  );
}

function ConfirmHandoff({ deal, onDone }: { deal: Deal; onDone: (deal: Deal) => void }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const isBuyer = deal.my_role === "buyer";

  async function confirm() {
    setBusy(true);
    try {
      onDone(await confirmHandoff(deal.id));
      setOpen(false);
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Button size="lg" className="h-12 w-full" onClick={() => setOpen(true)}>
        Confirm the handoff
      </Button>
      <ResponsiveDialog
        open={open}
        onOpenChange={setOpen}
        title="Confirm the handoff?"
        description={
          isBuyer
            ? "Confirm you have the car, the keys, and the title signed over to you."
            : "Confirm you've handed over the car, the keys, and the signed title, and removed your plates."
        }
      >
        <div className="flex flex-col gap-3 pb-4">
          <Button size="lg" className="h-12" onClick={confirm} disabled={busy}>
            Yes, it&apos;s done
          </Button>
          <Button variant="ghost" onClick={() => setOpen(false)}>
            Not yet
          </Button>
        </div>
      </ResponsiveDialog>
    </>
  );
}

export default function HandoffPage() {
  return (
    <DealScreen>
      {(deal, setDeal) => {
        if (deal.state === "documents_signed") {
          const canConfirm = deal.available_actions.includes("confirm_handoff");
          return (
            <Card>
              <CardHeader>
                <CardTitle>Both documents are signed</CardTitle>
                <CardDescription aria-live="polite">{waitingMessage(deal)}</CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-3">
                {canConfirm && <ConfirmHandoff deal={deal} onDone={setDeal} />}
                <ul className="flex flex-col gap-2">
                  {deal.documents.map((document) => (
                    <DocumentRow key={document.id} deal={deal} document={document} onSigned={setDeal} />
                  ))}
                </ul>
              </CardContent>
            </Card>
          );
        }
        if (deal.state !== "funded") {
          return <NotThisStep deal={deal} message={waitingMessage(deal)} />;
        }

        const canRecord = deal.available_actions.includes("record_odometer");
        return (
          <>
            {canRecord ? (
              <Card>
                <CardHeader>
                  <CardTitle>Record the mileage</CardTitle>
                  <CardDescription>
                    Federal law requires the mileage at the moment the car changes hands. It goes on the odometer
                    disclosure you&apos;ll both sign. You can correct it until someone signs.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <OdometerForm deal={deal} onDone={setDeal} />
                </CardContent>
              </Card>
            ) : (
              deal.odometer.reading_miles !== null && (
                <p className="text-sm text-muted-foreground">
                  Mileage recorded: {deal.odometer.reading_miles.toLocaleString("en-US")} miles.
                </p>
              )
            )}
            <Card>
              <CardHeader>
                <CardTitle>Documents</CardTitle>
                <CardDescription aria-live="polite">{waitingMessage(deal)}</CardDescription>
              </CardHeader>
              {deal.documents.length > 0 && (
                <CardContent>
                  <ul className="flex flex-col gap-2">
                    {deal.documents.map((document) => (
                      <DocumentRow key={document.id} deal={deal} document={document} onSigned={setDeal} />
                    ))}
                  </ul>
                </CardContent>
              )}
            </Card>
          </>
        );
      }}
    </DealScreen>
  );
}
