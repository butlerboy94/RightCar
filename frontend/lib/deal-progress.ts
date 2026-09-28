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

/** A sentence describing what the deal is waiting on. */
export function waitingMessage(deal: ProgressFacts): string {
  const other = otherRole(deal.my_role);
  const me = deal.parties.find((p) => p.is_me);
  const them = deal.parties.find((p) => !p.is_me);

  switch (deal.state) {
    case "created":
      if (me?.identity_status === "pending") return "Checking your identity…";
      return `Invite the ${other} to get started.`;
    case "invited":
      if (!them?.joined) return `Waiting for the ${other} to open your invite link.`;
      if (me?.identity_status === "pending") return "Checking your identity…";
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
    case "handoff_confirmed":
      if (deal.release.buyer_approved) return "Escrow is releasing the funds…";
      return deal.my_role === "buyer" ? "Ready for you to release the funds." : "Waiting for the buyer to release the funds.";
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
    case "disputed":
      return "A problem was reported. The money stays in escrow while our team reviews it.";
    case "refunded":
      return "Escrow returned the funds to the buyer. Nobody was charged a fee.";
  }
}
