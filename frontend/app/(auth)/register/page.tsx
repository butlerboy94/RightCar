// Create an account: name and email, then straight into setting up a way
// to sign in (a passkey, or an authenticator app). There's no password
// step, RightCar customers don't have one (CLAUDE.md D16).
"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { toast } from "sonner";

import { CredentialSetup } from "@/components/auth/credential-setup";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useSession, useSetSession } from "@/hooks/use-session";
import { register, type Session } from "@/lib/api/auth";
import { errorMessage } from "@/lib/api/client";
import { safeNextPath } from "@/lib/navigation";

function RegisterFlow() {
  const router = useRouter();
  const params = useSearchParams();
  const next = safeNextPath(params.get("next"));
  const session = useSession();
  const setSession = useSetSession();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);

  // Signed in already (just registered, or sent back here to finish
  // setup): go straight to choosing a way to sign in.
  const user = session.data?.user;
  const needsCredential = user && !user.has_passkey && !user.has_authenticator;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      setSession(await register({ email, full_name: fullName }));
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  function finished(updated: Session) {
    setSession(updated);
    router.push(next);
  }

  if (user && !needsCredential) {
    return (
      <>
        <h1 className="text-2xl font-semibold tracking-tight">You&apos;re signed in</h1>
        <Button size="lg" className="h-12" onClick={() => router.push(next)}>
          Continue
        </Button>
      </>
    );
  }

  if (needsCredential) {
    return (
      <>
        <h1 className="text-2xl font-semibold tracking-tight">How will you sign in?</h1>
        <CredentialSetup onDone={finished} />
      </>
    );
  }

  return (
    <>
      <h1 className="text-2xl font-semibold tracking-tight">Create your account</h1>
      <form onSubmit={submit} className="flex flex-col gap-4">
        <div className="flex flex-col gap-2">
          <Label htmlFor="full-name">Full legal name</Label>
          <Input
            id="full-name"
            autoComplete="name"
            value={fullName}
            onChange={(event) => setFullName(event.target.value)}
            required
          />
          <p className="text-xs text-muted-foreground">
            As it appears on your driver&apos;s license. It goes on the bill of sale.
          </p>
        </div>
        <div className="flex flex-col gap-2">
          <Label htmlFor="email">Email</Label>
          <Input
            id="email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
          />
        </div>
        <Button type="submit" size="lg" className="h-12" disabled={busy}>
          {busy ? "Creating…" : "Continue"}
        </Button>
      </form>
      <p className="text-center text-sm text-muted-foreground">
        Already have an account?{" "}
        <Link href={`/login?next=${encodeURIComponent(next)}`} className="font-medium text-foreground underline">
          Sign in
        </Link>
      </p>
    </>
  );
}

export default function RegisterPage() {
  return (
    <Suspense>
      <RegisterFlow />
    </Suspense>
  );
}
