// Deal state labels, descriptions, and step order for the UI. Mirrors
// backend/apps/deals/states.py exactly, see CLAUDE.md section 6.1 and 6.4:
// adding a state means updating both files together.

export const DEAL_STATES = [
  "created",
  "invited",
  "parties_verified",
  "vehicle_verified",
  "terms_agreed",
  "funded",
  "documents_signed",
  "handoff_confirmed",
  "funds_released",
  "closed",
] as const;

export const DEAL_SIDE_STATES = [
  "cancelled",
  "expired",
  "disputed",
  "refunded",
] as const;

export type DealState = (typeof DEAL_STATES)[number];
export type DealSideState = (typeof DEAL_SIDE_STATES)[number];
export type AnyDealState = DealState | DealSideState;

export const DEAL_STATE_LABELS: Record<AnyDealState, string> = {
  created: "Deal started",
  invited: "Waiting on the other party",
  parties_verified: "Identities verified",
  vehicle_verified: "Vehicle verified",
  terms_agreed: "Terms agreed",
  funded: "Funds in escrow",
  documents_signed: "Documents signed",
  handoff_confirmed: "Handoff confirmed",
  funds_released: "Funds released",
  closed: "Deal complete",
  cancelled: "Cancelled",
  expired: "Expired",
  disputed: "Under review",
  refunded: "Refunded",
};

export const DEAL_STATE_DESCRIPTIONS: Record<AnyDealState, string> = {
  created: "One party started the deal with a VIN and asking price.",
  invited: "The other party has been invited to join.",
  parties_verified: "Both buyer and seller identities are verified.",
  vehicle_verified:
    "The VIN is decoded, the title history is checked, and the seller confirmed title in hand with no lien.",
  terms_agreed: "Both parties accepted the same price and terms.",
  funded: "The escrow partner confirmed the buyer's funds are held.",
  documents_signed:
    "The odometer reading is recorded, and both parties signed the bill of sale and odometer disclosure.",
  handoff_confirmed:
    "Both parties confirmed the car and keys changed hands. The buyer has until the end of the inspection window to release the funds or report a problem.",
  funds_released: "Escrow released the funds to the seller.",
  closed: "The ledger is balanced and the deal is complete.",
  cancelled: "Either party cancelled before funding. No fees were charged.",
  expired: "A timeout passed without progress. No fees were charged.",
  disputed: "A problem was reported. Funds stay held in escrow while it's sorted out.",
  refunded: "Escrow returned the funds to the buyer. No fees were charged.",
};

/** Terminal states never poll and never advance further. */
export const TERMINAL_STATES: readonly AnyDealState[] = [
  "closed",
  "cancelled",
  "expired",
  "refunded",
];

/** The one-word badge a finished deal wears in "My deals", in place of
 * "Your turn". Every terminal state has one. */
export const FINISHED_BADGES: Record<"closed" | "cancelled" | "expired" | "refunded", string> = {
  closed: "Completed",
  cancelled: "Cancelled",
  expired: "Expired",
  refunded: "Refunded",
};

export function finishedBadge(state: AnyDealState): string | null {
  return (FINISHED_BADGES as Partial<Record<AnyDealState, string>>)[state] ?? null;
}
