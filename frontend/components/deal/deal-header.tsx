// The top of every deal screen: which car, the agreed (or asking) price,
// the deal's current state, and which side of the sale you're on.
import { Badge } from "@/components/ui/badge";
import type { Deal } from "@/lib/api/deals";
import { DEAL_STATE_LABELS, TERMINAL_STATES } from "@/lib/deal-states";
import { formatCents } from "@/lib/money";

export function vehicleName(vehicle: Deal["vehicle"]): string {
  if (vehicle.decoded && vehicle.make) {
    return [vehicle.year, vehicle.make, vehicle.model].filter(Boolean).join(" ");
  }
  return `VIN ${vehicle.vin}`;
}

export function DealHeader({ deal }: { deal: Deal }) {
  const price = deal.terms?.price_cents ?? deal.asking_price_cents;
  const finished = TERMINAL_STATES.includes(deal.state);
  const agreed = deal.terms?.accepted_by_buyer && deal.terms.accepted_by_seller;
  const priceLabel = agreed ? "Agreed price" : deal.terms ? "Proposed price" : "Asking price";
  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-center gap-2">
        <Badge variant={finished ? "secondary" : "default"}>{DEAL_STATE_LABELS[deal.state]}</Badge>
        <span className="text-xs text-muted-foreground">You&apos;re the {deal.my_role}</span>
      </div>
      <h1 className="text-2xl font-semibold tracking-tight">{vehicleName(deal.vehicle)}</h1>
      <p className="text-sm text-muted-foreground">
        {priceLabel} {formatCents(price)}
      </p>
    </div>
  );
}
