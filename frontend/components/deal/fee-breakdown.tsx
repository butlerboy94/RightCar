// Every number explained (CLAUDE.md guiding principles): the price, each
// side's RightCar fee, what the buyer pays in total, and what the seller
// receives. Every amount comes from the backend already computed, this
// component only formats (section 11: components never do math on money).
import type { Deal } from "@/lib/api/deals";
import { formatCents } from "@/lib/money";

type Terms = NonNullable<Deal["terms"]>;

function Row({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return (
    <div className={`flex justify-between gap-4 py-1.5 ${strong ? "border-t pt-2 font-semibold" : ""}`}>
      <dt>{label}</dt>
      <dd className="tabular-nums">{value}</dd>
    </div>
  );
}

export function FeeBreakdown({ terms, role }: { terms: Terms; role: Deal["my_role"] }) {
  return (
    <div className="flex flex-col gap-3 text-sm">
      <dl>
        <Row label="Price" value={formatCents(terms.price_cents)} />
        {role === "buyer" ? (
          <>
            <Row label="Your RightCar fee" value={formatCents(terms.buyer_fee_cents)} />
            <Row label="You pay into escrow" value={formatCents(terms.total_due_from_buyer_cents)} strong />
          </>
        ) : (
          <>
            <Row label="Your RightCar fee" value={`−${formatCents(terms.seller_fee_cents)}`} />
            <Row label="You receive" value={formatCents(terms.seller_proceeds_cents)} strong />
          </>
        )}
      </dl>
      <p className="text-xs text-muted-foreground">
        RightCar charges the buyer {formatCents(terms.buyer_fee_cents)} and the seller{" "}
        {formatCents(terms.seller_fee_cents)}, flat, and only if the deal completes. If it&apos;s cancelled or
        refunded, nobody pays a fee. Maryland taxes and MVA fees are separate, paid by the buyer at
        the MVA, and shown on your titling checklist.
      </p>
    </div>
  );
}
