// State-aware polling for a single deal. See CLAUDE.md section 11:
// terminal states never poll, handoff states poll fast, everything else
// polls slowly. The full TanStack Query hook is wired up in build step 7
// once the deal API exists; getPollingIntervalMs is pure and safe to use
// (and test) today.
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
export function getPollingIntervalMs(
  state: AnyDealState,
): number | false {
  if (TERMINAL_STATES.includes(state)) {
    return false;
  }

  if (HANDOFF_STATES.includes(state)) {
    return HANDOFF_POLL_MS;
  }

  return WAITING_POLL_MS;
}

// TODO(build step 7): add useDeal(dealId) built on useQuery, using
// getPollingIntervalMs for refetchInterval and refetchOnWindowFocus: true.
