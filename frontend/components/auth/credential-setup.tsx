// "How will you sign in?" right after registering. A passkey first (Face
// ID, a fingerprint, or the device PIN, CLAUDE.md D8), with an
// authenticator app as the fallback for devices that can't make one.
"use client";

import { browserSupportsWebAuthn } from "@simplewebauthn/browser";
import { useState, useSyncExternalStore } from "react";
import { toast } from "sonner";

import { AuthenticatorSetup } from "@/components/auth/authenticator-setup";
import { Button } from "@/components/ui/button";
import { addPasskey, getSession, type Session } from "@/lib/api/auth";
import { errorMessage } from "@/lib/api/client";

const noop = () => () => {};

export function CredentialSetup({ onDone }: { onDone: (session: Session) => void }) {
  // Read once on the client. The server render assumes support, which is
  // true for every current browser.
  const supported = useSyncExternalStore(noop, browserSupportsWebAuthn, () => true);
  const [mode, setMode] = useState<"passkey" | "authenticator">(supported ? "passkey" : "authenticator");
  const [busy, setBusy] = useState(false);

  async function createPasskey() {
    setBusy(true);
    try {
      await addPasskey();
      toast.success("Passkey saved. You'll use it to sign in.");
      onDone(await getSession());
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  if (mode === "authenticator" || !supported) {
    return (
      <div className="flex flex-col gap-4">
        <AuthenticatorSetup onDone={onDone} />
        {supported && (
          <Button variant="link" onClick={() => setMode("passkey")}>
            Use a passkey instead
          </Button>
        )}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-muted-foreground">
        A passkey lets you sign in and approve payments with Face ID, your fingerprint, or your phone&apos;s PIN.
        There&apos;s no password to remember or steal.
      </p>
      <Button size="lg" className="h-12" onClick={createPasskey} disabled={busy}>
        {busy ? "Waiting for your device…" : "Create a passkey"}
      </Button>
      <Button variant="link" onClick={() => setMode("authenticator")}>
        Use an authenticator app instead
      </Button>
    </div>
  );
}
