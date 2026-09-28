// Sign in: a passkey first (one tap, no email needed), or email plus a
// code from an authenticator app (CLAUDE.md D8).
"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useSetSession } from "@/hooks/use-session";
import { signInWithCode, signInWithPasskey, type Session } from "@/lib/api/auth";
import { errorMessage } from "@/lib/api/client";
import { safeNextPath } from "@/lib/navigation";

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const next = safeNextPath(params.get("next"));
  const setSession = useSetSession();
  const [busy, setBusy] = useState(false);
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");

  function signedIn(session: Session) {
    setSession(session);
    router.push(next);
  }

  async function withPasskey() {
    setBusy(true);
    try {
      signedIn(await signInWithPasskey());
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
      signedIn(await signInWithCode({ email, code }));
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <h1 className="text-2xl font-semibold tracking-tight">Sign in</h1>
      <Button size="lg" className="h-12" onClick={withPasskey} disabled={busy}>
        Sign in with a passkey
      </Button>

      <Card>
        <CardHeader>
          <CardTitle>Use an authenticator app</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={withCode} className="flex flex-col gap-4">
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
            <div className="flex flex-col gap-2">
              <Label htmlFor="code">6-digit code</Label>
              <Input
                id="code"
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={7}
                value={code}
                onChange={(event) => setCode(event.target.value)}
                required
              />
            </div>
            <Button type="submit" variant="secondary" size="lg" className="h-11" disabled={busy}>
              Sign in with code
            </Button>
          </form>
        </CardContent>
      </Card>

      <p className="text-center text-sm text-muted-foreground">
        New to RightCar?{" "}
        <Link href={`/register?next=${encodeURIComponent(next)}`} className="font-medium text-foreground underline">
          Create an account
        </Link>
      </p>
    </>
  );
}

export default function LoginPage() {
  // useSearchParams needs a Suspense boundary to be prerendered.
  return (
    <Suspense>
      <LoginForm />
    </Suspense>
  );
}
