// Opening an invite link. Someone signed out sees what the link is and
// how to continue (create an account or sign in, then come straight
// back here). Once signed in, the link is claimed and they land on the
// deal. The backend makes sure each link can only ever be claimed by one
// person (apps/deals/invites.py).
"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Loading } from "@/components/app-shell";
import { markInstallMoment } from "@/components/pwa";
import { Button } from "@/components/ui/button";
import { useSession } from "@/hooks/use-session";
import { errorMessage } from "@/lib/api/client";
import { claimInvite } from "@/lib/api/deals";

export default function JoinPage() {
  const { token } = useParams<{ token: string }>();
  const router = useRouter();
  const session = useSession();
  const [error, setError] = useState<string>();
  const claimed = useRef(false);
  const user = session.data?.user;
  const ready = Boolean(user && (user.has_passkey || user.has_authenticator));
  const here = encodeURIComponent(`/join/${token}`);

  useEffect(() => {
    // Once per page load, even under React's development double effects.
    if (!ready || claimed.current) return;
    claimed.current = true;
    claimInvite(token)
      .then(({ deal_id }) => {
        markInstallMoment();
        router.replace(`/deals/${deal_id}`);
      })
      .catch((err) => setError(errorMessage(err)));
  }, [ready, token, router]);

  if (session.isPending) return <Loading />;

  if (error) {
    return (
      <div className="flex flex-col gap-4 py-8 text-center">
        <h1 className="text-xl font-semibold">This invite didn&apos;t work</h1>
        <p className="text-sm text-muted-foreground">{error}</p>
        <Button asChild variant="secondary">
          <Link href="/deals">Go to my deals</Link>
        </Button>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="flex flex-col gap-4 py-4">
        <h1 className="text-2xl font-semibold tracking-tight">You&apos;ve been invited to a car deal</h1>
        <p className="text-sm text-muted-foreground">
          RightCar keeps private car sales safe: both of you verify your identity, the buyer&apos;s money is held
          by a licensed escrow company until the handoff, and the paperwork is signed right in the app.
        </p>
        <Button asChild size="lg" className="h-12">
          <Link href={`/register?next=${here}`}>Create an account to join</Link>
        </Button>
        <Button asChild variant="secondary" size="lg" className="h-12">
          <Link href={`/login?next=${here}`}>I already have an account</Link>
        </Button>
      </div>
    );
  }

  if (!ready) {
    // Signed in but never finished setting up a way to sign in.
    return (
      <div className="flex flex-col gap-4 py-4">
        <h1 className="text-xl font-semibold">One more step</h1>
        <p className="text-sm text-muted-foreground">Set up how you&apos;ll sign in, then you&apos;ll join the deal.</p>
        <Button asChild size="lg" className="h-12">
          <Link href={`/register?step=credential&next=${here}`}>Continue</Link>
        </Button>
      </div>
    );
  }

  return <Loading label="Joining the deal…" />;
}
