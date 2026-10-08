// What each server-side action name means in the UI: the button label,
// and which screen handles it. The backend decides WHICH actions are
// available (apps/deals/api/actions.py), this file only decides how
// they look. Adding an action there means adding it here too, and the
// Record type below makes TypeScript insist on it.
import type { Schemas } from "@/lib/api/client";
import type { DealAction } from "@/lib/api/deals";

export type ActionRoute =
  | "overview"
  | "verify"
  | "terms"
  | "fund"
  | "handoff"
  | "release"
  | "return"
  | "checklist";

interface ActionInfo {
  /** Short label for the "your next step" button. */
  label: string;
  /** One sentence on what happens, in plain language. */
  description: string;
  route: ActionRoute;
}

export const DEAL_ACTIONS: Record<DealAction, ActionInfo> = {
  invite: {
    label: "Invite the other person",
    description: "Send them a link to join this deal.",
    route: "overview",
  },
  verify_identity: {
    label: "Verify your identity",
    description: "A quick ID check, so both of you know who you're dealing with.",
    route: "verify",
  },
  propose_terms: {
    label: "Propose a price",
    description: "Put the price and handoff details in writing.",
    route: "terms",
  },
  accept_terms: {
    label: "Review and accept the terms",
    description: "Check the price and fees, then agree to them.",
    route: "terms",
  },
  fund: {
    label: "Fund escrow",
    description: "Send the money to escrow. It's held there until the handoff.",
    route: "fund",
  },
  record_odometer: {
    label: "Record the mileage",
    description: "Enter what the odometer shows right now.",
    route: "handoff",
  },
  sign_documents: {
    label: "Sign the documents",
    description: "Review and sign the bill of sale and odometer disclosure.",
    route: "handoff",
  },
  confirm_handoff: {
    label: "Confirm the handoff",
    description: "Confirm the car and keys changed hands.",
    route: "handoff",
  },
  approve_release: {
    label: "Release the funds",
    description: "Pay the seller from escrow.",
    route: "release",
  },
  confirm_return: {
    label: "Confirm the car is back",
    description: "Confirm you have the car, keys, and title back, so escrow returns the buyer's money.",
    route: "return",
  },
  start_checklist: {
    label: "Title and register the car",
    description: "Your step-by-step Maryland MVA checklist.",
    route: "checklist",
  },
  cancel: {
    label: "Cancel the deal",
    description: "Stop the deal. Nobody is charged a fee.",
    route: "overview",
  },
  dispute: {
    label: "Report a problem",
    description: "Pause the deal. The money stays in escrow while we review.",
    route: "overview",
  },
};

/** What a buyer can report once the car changed hands (CLAUDE.md D18).
 * Keys match HANDOFF_PROBLEM_REASONS in backend/apps/deals/services.py,
 * and the generated type makes TypeScript insist on all of them. */
export const HANDOFF_PROBLEM_LABELS: Record<Schemas["ReasonCodeEnum"], string> = {
  title_problem: "There's a problem with the title",
  vin_mismatch: "The VIN on the car doesn't match the documents",
  mileage_mismatch: "The mileage doesn't match the odometer disclosure",
};

/** Actions that are always on offer but never "your turn". */
const BACKGROUND_ACTIONS: readonly DealAction[] = ["cancel", "dispute"];

/** The action to feature as "your next step", or undefined when the
 * deal is waiting on someone (or something) else. */
export function primaryAction(actions: readonly DealAction[]): DealAction | undefined {
  return actions.find((action) => !BACKGROUND_ACTIONS.includes(action));
}

/** The URL for a route on a given deal. */
export function actionHref(dealId: string, route: ActionRoute): string {
  if (route === "checklist") return `/checklist/${dealId}`;
  if (route === "overview") return `/deals/${dealId}`;
  return `/deals/${dealId}/${route}`;
}
