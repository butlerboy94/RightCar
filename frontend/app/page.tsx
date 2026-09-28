// Landing page: what RightCar does, in a few plain sentences, and the way
// in. Signed-in people get a shortcut to their deals.
"use client";

import Link from "next/link";

import { Button } from "@/components/ui/button";
import { useSession } from "@/hooks/use-session";

const STEPS = [
  ["Both of you verify your identity", "No more wondering who's really on the other end of the listing."],
  ["We check the car's title history", "A VIN decode and a title history check before any money moves."],
  ["The buyer's money waits in escrow", "A licensed escrow company holds it. Not the seller, and not RightCar."],
  ["Sign the paperwork at the handoff", "Bill of sale and odometer disclosure, signed on your phones."],
  ["The seller gets paid, the buyer gets a plan", "Funds release on the spot, then a step-by-step Maryland MVA checklist."],
] as const;

export default function Home() {
  const { data } = useSession();
  const signedIn = Boolean(data?.user);

  return (
    <div className="flex flex-col gap-8 py-4">
      <div className="flex flex-col gap-3">
        <h1 className="text-3xl font-semibold tracking-tight text-balance">Buy or sell a car privately, safely.</h1>
        <p className="text-balance text-muted-foreground">
          Found each other on Marketplace, Craigslist, or through a friend? RightCar handles the risky part, for
          Maryland private sales.
        </p>
      </div>

      <div className="flex flex-col gap-2">
        {signedIn ? (
          <Button asChild size="lg" className="h-12">
            <Link href="/deals">Go to my deals</Link>
          </Button>
        ) : (
          <>
            <Button asChild size="lg" className="h-12">
              <Link href="/register">Get started</Link>
            </Button>
            <Button asChild variant="secondary" size="lg" className="h-12">
              <Link href="/login">Sign in</Link>
            </Button>
          </>
        )}
      </div>

      <ol className="flex flex-col gap-4">
        {STEPS.map(([title, body], index) => (
          <li key={title} className="flex gap-3">
            <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-muted text-sm font-medium">
              {index + 1}
            </span>
            <div>
              <p className="font-medium">{title}</p>
              <p className="text-sm text-muted-foreground">{body}</p>
            </div>
          </li>
        ))}
      </ol>

      <p className="text-xs text-muted-foreground">
        A flat fee from each side, shown before you agree to anything, and only charged when the sale completes.
        Nothing if it doesn&apos;t.
      </p>
    </div>
  );
}
