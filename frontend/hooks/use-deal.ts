// State-aware polling for a single deal (CLAUDE.md section 11, D7):
// terminal states never poll, handoff states poll every 3 seconds so the
// other person's screen catches up almost immediately, and everything
// else polls every 15 seconds. It always refetches when the window
// regains focus, which covers someone switching back from their texts.
"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";

import { getDeal, type Deal } from "@/lib/api/deals";
import { TERMINAL_STATES, type AnyDealState } from "@/lib/deal-states";

const HANDOFF_STATES: readonly AnyDealState[] = [
  "funded",
  "documents_signed",
  "handoff_confirmed",
  "funds_released",
];

const HANDOFF_POLL_MS = 3_000;
const WAITING_POLL_MS = 15_000;

/**
 * Returns the polling interval for a deal in the given state, or false to
 * disable polling entirely (TanStack Query's convention for "don't poll").
 */
export function getPollingIntervalMs(state: AnyDealState): number | false {
  if (TERMINAL_STATES.includes(state)) {
    return false;
  }

  if (HANDOFF_STATES.includes(state)) {
    return HANDOFF_POLL_MS;
  }

  return WAITING_POLL_MS;
}

/**
 * The interval for a specific deal. Same as getPollingIntervalMs, plus
 * the rule for `created`: nothing changes on its own there, so it only
 * polls while something is actually pending, an invite waiting to be
 * claimed or an identity check that's running.
 */
export function pollingIntervalForDeal(deal: Pick<Deal, "state" | "invite_url" | "parties">): number | false {
  if (deal.state === "created") {
    const identityPending = deal.parties.some((p) => p.identity_status === "pending");
    return deal.invite_url || identityPending ? WAITING_POLL_MS : false;
  }
  return getPollingIntervalMs(deal.state);
}

export const dealQueryKey = (id: string) => ["deal", id] as const;

export function useDeal(id: string) {
  return useQuery({
    queryKey: dealQueryKey(id),
    queryFn: () => getDeal(id),
    refetchInterval: (query) => (query.state.data ? pollingIntervalForDeal(query.state.data) : false),
    refetchOnWindowFocus: true,
  });
}

/** Puts a deal returned by an action into the cache, so the screen
 * updates right away instead of on the next poll. */
export function useSetDeal() {
  const queryClient = useQueryClient();
  return (deal: Deal) => {
    queryClient.setQueryData(dealQueryKey(deal.id), deal);
    // The "my deals" list shows state too.
    void queryClient.invalidateQueries({ queryKey: ["deals"] });
  };
}
