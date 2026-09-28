// Authenticator app setup (the passkey fallback, CLAUDE.md D8): show a QR
// code for the app to scan, with the secret underneath for typing in by
// hand, then confirm with the first 6-digit code the app shows.
"use client";

import QRCode from "qrcode";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { confirmAuthenticator, startAuthenticatorSetup, type Session } from "@/lib/api/auth";
import { errorMessage } from "@/lib/api/client";

export function AuthenticatorSetup({ onDone }: { onDone: (session: Session) => void }) {
  const [secret, setSecret] = useState<string>();
  const [qr, setQr] = useState<string>();
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    startAuthenticatorSetup()
      .then(async (setup) => {
        if (cancelled) return;
        setSecret(setup.secret);
        setQr(await QRCode.toDataURL(setup.otpauth_uri, { margin: 1, width: 220 }));
      })
      .catch((error) => toast.error(errorMessage(error)));
    return () => {
      cancelled = true;
    };
  }, []);

  async function confirm(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      onDone(await confirmAuthenticator(code));
      toast.success("Authenticator app is set up.");
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={confirm} className="flex flex-col gap-4">
      <p className="text-sm text-muted-foreground">
        Open an authenticator app (Google Authenticator, 1Password, Authy, and others) and scan this code.
      </p>
      {qr ? (
        // A data: URL generated on this device, next/image adds nothing here.
        // eslint-disable-next-line @next/next/no-img-element
        <img src={qr} alt="QR code for your authenticator app" className="mx-auto size-[220px] rounded-md border" />
      ) : (
        <div className="mx-auto size-[220px] animate-pulse rounded-md bg-muted" aria-hidden />
      )}
      {secret && (
        <p className="text-center text-xs text-muted-foreground">
          Can&apos;t scan it? Enter this key instead:
          <span className="mt-1 block font-mono text-sm tracking-wider text-foreground break-all">{secret}</span>
        </p>
      )}
      <div className="flex flex-col gap-2">
        <Label htmlFor="totp-code">6-digit code from the app</Label>
        <Input
          id="totp-code"
          inputMode="numeric"
          autoComplete="one-time-code"
          pattern="[0-9 ]*"
          maxLength={7}
          value={code}
          onChange={(event) => setCode(event.target.value)}
          className="h-12 text-center text-lg tracking-[0.3em]"
          required
        />
      </div>
      <Button type="submit" size="lg" className="h-12" disabled={busy || code.replace(/\D/g, "").length !== 6}>
        {busy ? "Checking…" : "Confirm"}
      </Button>
    </form>
  );
}
