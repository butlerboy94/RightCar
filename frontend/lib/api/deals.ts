// Deal API calls (backend apps/deals/api/). Each action returns the
// refreshed deal, which callers put straight into the TanStack Query
// cache so the screen updates without waiting for the next poll.
import { apiFetch, type Schemas } from "./client";

export type Deal = Schemas["DealDetail"];
export type DealSummary = Schemas["DealSummary"];
export type DealAction = Schemas["AvailableActionsEnum"];
export type DealDocument = Schemas["DocumentSummary"];
export type Role = Schemas["DealRoleEnum"];

export function listDeals(): Promise<DealSummary[]> {
  return apiFetch<DealSummary[]>("/api/deals/");
}

export function getDeal(id: string): Promise<Deal> {
  return apiFetch<Deal>(`/api/deals/${id}/`);
}

export function createDeal(body: Schemas["CreateDeal"]): Promise<Deal> {
  return apiFetch<Deal>("/api/deals/", { method: "POST", body });
}

export function inviteOtherParty(
  id: string,
  contact: string,
): Promise<Schemas["InviteResult"]> {
  return apiFetch<Schemas["InviteResult"]>(`/api/deals/${id}/invite/`, {
    method: "POST",
    body: { contact },
  });
}

export type InvitePreview = Schemas["InvitePreview"];

/** What an invite link is for. Works signed out (CLAUDE.md D17). */
export function getInvitePreview(token: string): Promise<InvitePreview> {
  return apiFetch<InvitePreview>(`/api/invites/preview/?token=${encodeURIComponent(token)}`);
}

export function claimInvite(token: string): Promise<Schemas["ClaimInviteResult"]> {
  return apiFetch<Schemas["ClaimInviteResult"]>("/api/invites/claim/", {
    method: "POST",
    body: { token },
  });
}

function post(id: string, action: string, body?: unknown, idempotencyKey?: string) {
  return apiFetch<Deal>(`/api/deals/${id}/${action}/`, {
    method: "POST",
    body,
    idempotencyKey,
  });
}

export const verifyIdentity = (id: string) => post(id, "verify-identity");

export const proposeTerms = (id: string, body: Schemas["ProposeTerms"]) =>
  post(id, "propose-terms", body);

export const acceptTerms = (id: string, termsId: string) =>
  post(id, "accept-terms", { terms_id: termsId });

/** Money action: needs a recent step-up and an idempotency key made when
 * the drawer opened (lib/idempotency.ts). */
export const fundEscrow = (id: string, idempotencyKey: string) =>
  post(id, "fund", undefined, idempotencyKey);

export const recordOdometer = (id: string, body: Schemas["RecordOdometer"]) =>
  post(id, "record-odometer", body);

export const signDocument = (id: string, body: Schemas["SignDocument"]) =>
  post(id, "sign-document", body);

export const confirmHandoff = (id: string) => post(id, "confirm-handoff");

/** Money action, same rules as fundEscrow. */
export const approveRelease = (id: string, idempotencyKey: string) =>
  post(id, "approve-release", undefined, idempotencyKey);

export const cancelDeal = (id: string) => post(id, "cancel");

/** reasonCode is required after the handoff, and only then (D18). */
export const disputeDeal = (id: string, reason: string, reasonCode?: Schemas["ReasonCodeEnum"]) =>
  post(id, "dispute", { reason, reason_code: reasonCode ?? "" });

/** Money action, same rules as fundEscrow: the seller confirms the car,
 * keys, and title are back, and escrow returns the buyer's money. */
export const confirmReturn = (id: string, idempotencyKey: string) =>
  post(id, "confirm-return", undefined, idempotencyKey);
