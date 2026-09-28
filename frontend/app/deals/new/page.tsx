// Start a deal: which side you're on, the car's VIN, and the asking
// price. The next screen is the deal itself, where you invite the other
// person. VIN entry is manual for now; a barcode scanner can be added on
// top later, but typing must always work (CLAUDE.md section 11).
"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { Loading } from "@/components/app-shell";
import { markInstallMoment } from "@/components/pwa";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useSetDeal } from "@/hooks/use-deal";
import { useRequireSession } from "@/hooks/use-session";
import { errorMessage } from "@/lib/api/client";
import { createDeal, type Role } from "@/lib/api/deals";
import { parseDollarsToCents } from "@/lib/money";

// 17 characters, never I, O, or Q (they look like 1 and 0).
const VIN_PATTERN = /^[A-HJ-NPR-Z0-9]{17}$/;

export default function NewDealPage() {
  const { user } = useRequireSession();
  const router = useRouter();
  const setDeal = useSetDeal();
  const [role, setRole] = useState<Role>("seller");
  const [vin, setVin] = useState("");
  const [price, setPrice] = useState("");
  const [busy, setBusy] = useState(false);

  if (!user) return <Loading />;

  const cleanVin = vin.trim().toUpperCase();
  const vinValid = VIN_PATTERN.test(cleanVin);
  const cents = parseDollarsToCents(price);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!vinValid || cents === null || cents <= 0) return;
    setBusy(true);
    try {
      const deal = await createDeal({ role, vin: cleanVin, asking_price_cents: cents });
      setDeal(deal);
      markInstallMoment();
      router.push(`/deals/${deal.id}`);
    } catch (error) {
      toast.error(errorMessage(error));
      setBusy(false);
    }
  }

  return (
    <>
      <h1 className="text-2xl font-semibold tracking-tight">Start a deal</h1>
      <form onSubmit={submit} className="flex flex-col gap-5">
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 text-sm font-medium">I&apos;m the</legend>
          <div className="grid grid-cols-2 gap-2">
            {(["seller", "buyer"] as const).map((value) => (
              <label
                key={value}
                className={`flex h-12 cursor-pointer items-center justify-center rounded-lg border text-sm font-medium capitalize has-[:checked]:border-primary has-[:checked]:bg-primary has-[:checked]:text-primary-foreground has-[:focus-visible]:ring-3 has-[:focus-visible]:ring-ring/50`}
              >
                <input
                  type="radio"
                  name="role"
                  value={value}
                  checked={role === value}
                  onChange={() => setRole(value)}
                  className="sr-only"
                />
                {value}
              </label>
            ))}
          </div>
        </fieldset>

        <div className="flex flex-col gap-2">
          <Label htmlFor="vin">VIN</Label>
          <Input
            id="vin"
            value={vin}
            onChange={(event) => setVin(event.target.value)}
            autoCapitalize="characters"
            autoComplete="off"
            spellCheck={false}
            maxLength={17}
            className="h-12 font-mono uppercase tracking-wider"
            aria-invalid={vin.length > 0 && !vinValid}
            required
          />
          <p className="text-xs text-muted-foreground">
            17 characters. It&apos;s on the driver&apos;s side dashboard (look through the windshield), the door
            jamb, and the title.
          </p>
        </div>

        <div className="flex flex-col gap-2">
          <Label htmlFor="price">Asking price</Label>
          <div className="relative">
            <span className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted-foreground">$</span>
            <Input
              id="price"
              inputMode="decimal"
              value={price}
              onChange={(event) => setPrice(event.target.value)}
              className="h-12 pl-7 text-lg"
              aria-invalid={price.length > 0 && cents === null}
              required
            />
          </div>
          <p className="text-xs text-muted-foreground">You&apos;ll agree on the final price together later.</p>
        </div>

        <p className="rounded-md bg-muted p-3 text-xs text-muted-foreground">
          RightCar v1 is for Maryland cars with the title in hand and no loan on them. RightCar charges each side a
          flat fee, only if the sale completes.
        </p>

        <Button type="submit" size="lg" className="h-12" disabled={busy || !vinValid || cents === null || cents <= 0}>
          {busy ? "Starting…" : "Start the deal"}
        </Button>
      </form>
    </>
  );
}
