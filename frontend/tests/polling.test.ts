// hooks/use-deal.ts polling rules (CLAUDE.md section 11): terminal states
// never poll, handoff states every 3 seconds, waiting states every 15.
import { describe, expect, it } from "vitest";

import { getPollingIntervalMs, pollingIntervalForDeal } from "@/hooks/use-deal";
import type { Deal } from "@/lib/api/deals";
import { DEAL_SIDE_STATES, DEAL_STATES } from "@/lib/deal-states";

type Party = Deal["parties"][number];

const party = (overrides: Partial<Party> = {}): Party => ({
  role: "buyer",
  is_me: true,
  joined: true,
  first_name: "Bea",
  identity_status: "not_started",
  identity_attempts_left: 3,
  ...overrides,
});

describe("getPollingIntervalMs", () => {
  it.each(["closed", "cancelled", "expired", "refunded"] as const)("never polls a %s deal", (state) => {
    expect(getPollingIntervalMs(state)).toBe(false);
  });

  it.each(["funded", "documents_signed", "handoff_confirmed", "funds_released"] as const)(
    "polls %s every 3 seconds",
    (state) => {
      expect(getPollingIntervalMs(state)).toBe(3_000);
    },
  );

  it.each(["invited", "parties_verified", "vehicle_verified", "terms_agreed", "disputed"] as const)(
    "polls %s every 15 seconds",
    (state) => {
      expect(getPollingIntervalMs(state)).toBe(15_000);
    },
  );

  it("has a rule for every state", () => {
    for (const state of [...DEAL_STATES, ...DEAL_SIDE_STATES]) {
      const interval = getPollingIntervalMs(state);
      expect(interval === false || interval > 0).toBe(true);
    }
  });
});

describe("pollingIntervalForDeal in created", () => {
  it("doesn't poll while nothing is pending", () => {
    expect(pollingIntervalForDeal({ state: "created", invite_url: null, parties: [party()] })).toBe(false);
  });

  it("polls while an invite is out", () => {
    expect(
      pollingIntervalForDeal({ state: "created", invite_url: "https://x/join/abc", parties: [party()] }),
    ).toBe(15_000);
  });

  it("polls while an identity check is running", () => {
    expect(
      pollingIntervalForDeal({
        state: "created",
        invite_url: null,
        parties: [party({ identity_status: "pending" })],
      }),
    ).toBe(15_000);
  });
});
