// "What's happening right now?" for a deal, in plain language (CLAUDE.md
// section 17 rule 4). Shown whenever the signed-in person has nothing to
// do themselves, so a waiting screen always says who or what it's
// waiting on instead of just looking stuck.
import type { Deal, Role } from "@/lib/api/deals";

export function otherRole(role: Role): Role {
  return role === "buyer" ? "seller" : "buyer";
}

type ProgressFacts = Pick<
  Deal,
  "state" | "my_role" | "parties" | "terms" | "funding" | "odometer" | "documents" | "handoff" | "release"
>;

/** How long until an ISO timestamp, in words: "41 hours", "about an
 * hour", "12 minutes". Used for the inspection window countdown
 * (CLAUDE.md D18). Rounds down on hours, so it never promises more time
 * than is left. */
export function formatTimeLeft(dueIso: string, now: Date = new Date()): string {
  const ms = new Date(dueIso).getTime() - now.getTime();
  if (ms <= 60_000) return "less than a minute";
  const hours = ms / 3_600_000;
  if (hours >= 2) return `${Math.floor(hours)} hours`;
  if (hours >= 1) return "about an hour";
  const minutes = Math.ceil(ms / 60_000);
  return `${minutes} minutes`;
}

/** A sentence describing what the deal is waiting on. `now` is only
 * passed by tests, for the inspection window countdown. */
export function waitingMessage(deal: ProgressFacts, now: Date = new Date()): string {
  const other = otherRole(deal.my_role);
  const me = deal.parties.find((p) => p.is_me);
  const them = deal.parties.find((p) => !p.is_me);

  switch (deal.state) {
    case "created":
      if (me?.identity_status === "pending") return "Checking your identity…";
      if (me?.identity_status === "needs_retry") return "Your ID check needs another try.";
      return `Invite the ${other} to get started.`;
    case "invited":
      if (!them?.joined) return `Waiting for the ${other} to open your invite link.`;
      if (me?.identity_status === "pending") return "Checking your identity…";
      if (me?.identity_status === "needs_retry") return "Your ID check needs another try.";
      if (them.identity_status !== "verified") return `Waiting for the ${other} to verify their identity.`;
      return "Checking identities…";
    case "parties_verified":
      return "Checking the car's VIN and title history…";
    case "vehicle_verified": {
      if (!deal.terms) return "Waiting for a price to be proposed.";
      const theyAccepted = other === "buyer" ? deal.terms.accepted_by_buyer : deal.terms.accepted_by_seller;
      return theyAccepted ? "Both of you have accepted." : `Waiting for the ${other} to accept the terms.`;
    }
    case "terms_agreed":
      if (deal.funding.status === "pending") return "Escrow is confirming the funds…";
      return deal.my_role === "buyer" ? "Ready for you to fund escrow." : "Waiting for the buyer to fund escrow.";
    case "funded": {
      if (deal.odometer.reading_miles === null) return "Waiting for the seller to record the mileage at the handoff.";
      if (deal.documents.length === 0) return "Preparing the documents…";
      if (deal.documents.every((d) => d.signed_by_me && d.signed_by_other)) return "Finalizing the signed documents…";
      if (deal.documents.every((d) => d.signed_by_me)) return `Waiting for the ${other} to sign.`;
      if (deal.documents.every((d) => d.signed_by_other)) return `The ${other} has signed. Your turn.`;
      return "Both of you need to sign the documents.";
    }
    case "documents_signed": {
      const mine = deal.my_role === "buyer" ? deal.handoff.buyer_confirmed : deal.handoff.seller_confirmed;
      return mine ? `Waiting for the ${other} to confirm the handoff.` : "Confirm once the car and keys have changed hands.";
    }
    case "handoff_confirmed": {
      if (deal.release.auto_release_requested) return "The inspection window ended. Escrow is releasing the funds…";
      if (deal.release.buyer_approved) return "Escrow is releasing the funds…";
      const left = deal.release.release_due_at ? formatTimeLeft(deal.release.release_due_at, now) : null;
      if (deal.my_role === "buyer") {
        return left
          ? `Check the car, then release the funds. If you don't, they release to the seller automatically in ${left}.`
          : "Ready for you to release the funds.";
      }
      return left
        ? `Waiting for the buyer to release the funds. If they don't report a problem, they release to you automatically in ${left}.`
        : "Waiting for the buyer to release the funds.";
    }
    case "funds_released":
      return "Funds released. Closing the deal…";
    case "closed":
      return deal.my_role === "buyer"
        ? "The deal is complete. Next, title and register the car."
        : "The deal is complete. Remove your plates before the buyer drives away.";
    case "cancelled":
      return "This deal was cancelled. Nobody was charged a fee.";
    case "expired":
      return "This deal expired. Nobody was charged a fee.";
    case "disputed": {
      const handedOver = deal.handoff.buyer_confirmed && deal.handoff.seller_confirmed;
      if (!handedOver) return "A problem was reported. The money stays in escrow while our team reviews it.";
      if (deal.release.seller_confirmed_return) return "The seller has the car back. Escrow is returning the buyer's money…";
      if (deal.release.buyer_approved) return "Escrow is releasing the funds…";
      return deal.my_role === "buyer"
        ? "You reported a problem, and the money stays in escrow. To get it back, return the car, keys, and title to the seller, who confirms it in the app. If it's sorted out, you can release the funds instead."
        : "The buyer reported a problem, and the money stays in escrow. If they return the car, keys, and title, confirm it here and escrow returns their money. Our team is reviewing it too.";
    }
    case "refunded":
      return "Escrow returned the funds to the buyer. Nobody was charged a fee.";
  }
}
