// Opening an invite link. First a preview of what it's for (the car, the
// asking price, who sent it, which side you'd be on) that works without
// an account, because looking never needs one (CLAUDE.md D17). Joining
// does: signed-out visitors create an account (with a passkey) or sign
// in, then come straight back here to tap Join. The backend makes sure
// each link can only ever be claimed by one person, and a claimed link
// shows nothing about the deal to anyone else (apps/deals/invites.py).
"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { Loading } from "@/components/app-shell";
import { markInstallMoment } from "@/components/pwa";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useSession } from "@/hooks/use-session";
import { errorMessage } from "@/lib/api/client";
import { claimInvite, getInvitePreview, type InvitePreview } from "@/lib/api/deals";
import { otherRole } from "@/lib/deal-progress";
import { formatCents } from "@/lib/money";

const PROTECTIONS = [
  "You both verify your identity first.",
  "The car's title history is checked before any money moves.",
  "The buyer's money waits with a licensed escrow company until the handoff.",
  "You sign the bill of sale on your phones, and nothing happens without your OK.",
];

function Problem({ title, body }: { title: string; body: string }) {
  return (
    <div className="flex flex-col gap-4 py-8 text-center">
      <h1 className="text-xl font-semibold">{title}</h1>
      <p className="text-sm text-muted-foreground">{body}</p>
      <Button asChild variant="secondary">
        <Link href="/deals">Go to my deals</Link>
      </Button>
    </div>
  );
}

function Summary({ details }: { details: NonNullable<InvitePreview["details"]> }) {
  const theirRole = otherRole(details.your_role);
  return (
    <Card>
      <CardHeader>
        <CardDescription>
          {details.invited_by_first_name || "Someone"} invited you to {details.your_role === "buyer" ? "buy" : "sell"}{" "}
          a car with RightCar
        </CardDescription>
        <CardTitle className="text-xl">Asking price {formatCents(details.asking_price_cents)}</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3 text-sm">
        <div className="flex justify-between gap-2">
          <span className="text-muted-foreground">VIN</span>
          <span className="font-mono">{details.vin}</span>
        </div>
        <div className="flex justify-between gap-2">
          <span className="text-muted-foreground">You&apos;d be the</span>
          <span className="capitalize">{details.your_role}</span>
        </div>
        <div className="flex justify-between gap-2">
          <span className="text-muted-foreground">They&apos;re the</span>
          <span className="capitalize">{theirRole}</span>
        </div>
        <p className="text-xs text-muted-foreground">
          The price isn&apos;t final. You&apos;ll agree on it together, in writing, and see every fee before you
          accept.
        </p>
      </CardContent>
    </Card>
  );
}

export default function JoinPage() {
  // useParams() hands back the path segment still URL-encoded, and invite
  // tokens contain ":" (Django signing), which arrives as "%3A". Decode
  // it once, or both the preview and the claim see an invalid token.
  const token = decodeURIComponent(useParams<{ token: string }>().token);
  const router = useRouter();
  const session = useSession();
  const preview = useQuery({
    // The session is part of the key: signing in changes what the
    // preview shows (for example "joined" once it's yours).
    queryKey: ["invite-preview", token, session.data?.user?.id ?? null],
    queryFn: () => getInvitePreview(token),
    enabled: !session.isPending,
  });
  const [joining, setJoining] = useState(false);

  if (session.isPending || preview.isPending) return <Loading />;
  if (preview.error) return <Problem title="This invite didn't work" body={errorMessage(preview.error)} />;

  const { status, details, deal_id } = preview.data;
  if (status === "taken") {
    return (
      <Problem
        title="Someone already joined with this link"
        body="Each invite link works for one person. If this was meant for you, ask for a new one."
      />
    );
  }
  if (status === "closed") {
    return <Problem title="This deal has ended" body="It was cancelled or expired, so the invite no longer works." />;
  }
  if ((status === "joined" || status === "own_link") && deal_id) {
    return (
      <div className="flex flex-col gap-4 py-4">
        <h1 className="text-2xl font-semibold tracking-tight">
          {status === "joined" ? "You're on this deal" : "This is the invite you sent"}
        </h1>
        {details && <Summary details={details} />}
        <Button asChild size="lg" className="h-12">
          <Link href={`/deals/${deal_id}`}>Go to the deal</Link>
        </Button>
      </div>
    );
  }
  if (!details) return <Problem title="This invite didn't work" body="Ask for a new link." />;

  const user = session.data?.user;
  const ready = Boolean(user && (user.has_passkey || user.has_authenticator));
  const here = encodeURIComponent(`/join/${token}`);

  async function join() {
    setJoining(true);
    try {
      const { deal_id: joined } = await claimInvite(token);
      markInstallMoment();
      router.replace(`/deals/${joined}`);
    } catch (error) {
      toast.error(errorMessage(error));
      setJoining(false);
    }
  }

  return (
    <div className="flex flex-col gap-5 py-4">
      <h1 className="text-2xl font-semibold tracking-tight">You&apos;ve been invited to a car deal</h1>
      <Summary details={details} />

      <div className="flex flex-col gap-2">
        <p className="text-sm font-medium">How RightCar keeps you safe</p>
        <ul className="flex list-disc flex-col gap-1 pl-5 text-sm text-muted-foreground">
          {PROTECTIONS.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      </div>

      {ready ? (
        <Button size="lg" className="h-12" onClick={join} disabled={joining}>
          {joining ? "Joining…" : `Join as the ${details.your_role}`}
        </Button>
      ) : user ? (
        // Signed in, but never finished setting up a way to sign in.
        <Button asChild size="lg" className="h-12">
          <Link href={`/register?step=credential&next=${here}`}>Finish setting up your account to join</Link>
        </Button>
      ) : (
        <>
          <Button asChild size="lg" className="h-12">
            <Link href={`/register?next=${here}`}>Create an account to join</Link>
          </Button>
          <Button asChild variant="secondary" size="lg" className="h-12">
            <Link href={`/login?next=${here}`}>I already have an account</Link>
          </Button>
          <p className="text-center text-xs text-muted-foreground">
            It takes a minute: your name, your email, and a passkey (Face ID or a fingerprint) so only you can
            sign in and approve payments.
          </p>
        </>
      )}
    </div>
  );
}
