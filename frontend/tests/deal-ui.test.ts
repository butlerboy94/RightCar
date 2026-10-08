// The small pieces of deal UI logic: which action is "your next step",
// where it goes, what a waiting screen says, and where sign-in may send
// someone afterwards, and the badge a finished deal wears in "My deals".
import { describe, expect, it } from "vitest";

import type { Deal } from "@/lib/api/deals";
import { actionHref, DEAL_ACTIONS, primaryAction } from "@/lib/deal-actions";
import { formatTimeLeft, otherRole, waitingMessage } from "@/lib/deal-progress";
import { finishedBadge, TERMINAL_STATES } from "@/lib/deal-states";
import { safeNextPath } from "@/lib/navigation";

describe("primaryAction", () => {
  it("skips the always-available cancel and dispute", () => {
    expect(primaryAction(["cancel"])).toBeUndefined();
    expect(primaryAction(["cancel", "fund"])).toBe("fund");
    expect(primaryAction(["sign_documents", "dispute"])).toBe("sign_documents");
  });
});

describe("actionHref", () => {
  it("routes each action to its screen", () => {
    expect(actionHref("d1", DEAL_ACTIONS.fund.route)).toBe("/deals/d1/fund");
    expect(actionHref("d1", DEAL_ACTIONS.sign_documents.route)).toBe("/deals/d1/handoff");
    expect(actionHref("d1", DEAL_ACTIONS.start_checklist.route)).toBe("/checklist/d1");
    expect(actionHref("d1", DEAL_ACTIONS.invite.route)).toBe("/deals/d1");
  });
});

const baseDeal = {
  my_role: "buyer",
  parties: [],
  terms: null,
  funding: { status: "not_started", amount_cents: null },
  odometer: { reading_miles: null, status: "actual" },
  documents: [],
  handoff: { buyer_confirmed: false, seller_confirmed: false },
  release: {
    buyer_approved: false,
    escrow_confirmed: false,
    release_due_at: null,
    auto_release_requested: false,
    seller_confirmed_return: false,
  },
} as const satisfies Omit<Parameters<typeof waitingMessage>[0], "state">;

function message(overrides: Partial<Parameters<typeof waitingMessage>[0]>) {
  return waitingMessage({ ...baseDeal, state: "created", ...overrides } as Parameters<typeof waitingMessage>[0]);
}

describe("waitingMessage", () => {
  it("names who the deal is waiting on", () => {
    expect(message({ state: "terms_agreed", my_role: "seller" })).toBe("Waiting for the buyer to fund escrow.");
    expect(message({ state: "funded", my_role: "buyer" })).toContain("seller to record the mileage");
    expect(message({ state: "handoff_confirmed", my_role: "seller" })).toContain("buyer to release");
    const me = { role: "buyer", is_me: true, joined: true, first_name: "Bea", identity_attempts_left: 2 } as const;
    expect(message({ state: "created", parties: [{ ...me, identity_status: "needs_retry" }] })).toContain(
      "needs another try",
    );
  });

  it("says when escrow is working rather than a person", () => {
    const pending = { status: "pending", amount_cents: 100 } as Deal["funding"];
    expect(message({ state: "terms_agreed", funding: pending })).toContain("Escrow is confirming");
  });

  it("covers every state without throwing", () => {
    const states = [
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
      "cancelled",
      "expired",
      "disputed",
      "refunded",
    ] as const;
    for (const state of states) {
      expect(message({ state }).length).toBeGreaterThan(0);
    }
  });

  it("otherRole flips the side", () => {
    expect(otherRole("buyer")).toBe("seller");
    expect(otherRole("seller")).toBe("buyer");
  });
});

describe("the inspection window (D18)", () => {
  const now = new Date("2026-10-08T12:00:00Z");
  const release = (overrides: Partial<Deal["release"]>) => ({ ...baseDeal.release, ...overrides });
  const handedOver = { buyer_confirmed: true, seller_confirmed: true };

  it("counts down without promising more time than is left", () => {
    expect(formatTimeLeft("2026-10-10T11:30:00Z", now)).toBe("47 hours");
    expect(formatTimeLeft("2026-10-08T13:30:00Z", now)).toBe("about an hour");
    expect(formatTimeLeft("2026-10-08T12:12:00Z", now)).toBe("12 minutes");
    expect(formatTimeLeft("2026-10-08T11:00:00Z", now)).toBe("less than a minute");
  });

  it("tells both people the money releases on its own", () => {
    const due = release({ release_due_at: "2026-10-10T12:00:00Z" });
    const deal = { ...baseDeal, state: "handoff_confirmed", release: due } as Parameters<typeof waitingMessage>[0];
    expect(waitingMessage(deal, now)).toContain("automatically in 48 hours");
    expect(waitingMessage({ ...deal, my_role: "seller" }, now)).toContain("release to you automatically");
    const ended = { ...deal, release: release({ auto_release_requested: true }) };
    expect(waitingMessage(ended, now)).toContain("inspection window ended");
  });

  it("explains how a problem after the handoff ends", () => {
    const disputed = { ...baseDeal, state: "disputed", handoff: handedOver } as Parameters<typeof waitingMessage>[0];
    expect(waitingMessage(disputed)).toContain("return the car, keys, and title");
    expect(waitingMessage({ ...disputed, my_role: "seller" })).toContain("confirm it here");
    const returned = { ...disputed, release: release({ seller_confirmed_return: true }) };
    expect(waitingMessage(returned)).toContain("returning the buyer's money");
  });

  it("routes the seller's return step to its own screen", () => {
    expect(actionHref("d1", DEAL_ACTIONS.confirm_return.route)).toBe("/deals/d1/return");
  });
});

describe("safeNextPath", () => {
  it("keeps same-site paths", () => {
    expect(safeNextPath("/deals/abc")).toBe("/deals/abc");
    expect(safeNextPath("/join/token?x=1")).toBe("/join/token?x=1");
  });

  it.each(["https://evil.example", "//evil.example", "/\\evil.example", "", null, undefined, "deals"])(
    "refuses %j",
    (next) => {
      expect(safeNextPath(next)).toBe("/deals");
    },
  );
});

describe("waitingMessage while signing", () => {
  const doc = (signed_by_me: boolean, signed_by_other: boolean) =>
    ({ signed_by_me, signed_by_other }) as Deal["documents"][number];
  const funded = (documents: Deal["documents"]) =>
    message({ state: "funded", odometer: { reading_miles: 1000, status: "actual" }, documents });

  it("says whose turn it is", () => {
    expect(funded([doc(false, true), doc(false, true)])).toBe("The seller has signed. Your turn.");
    expect(funded([doc(true, false), doc(true, false)])).toBe("Waiting for the seller to sign.");
    expect(funded([doc(false, false), doc(false, false)])).toBe("Both of you need to sign the documents.");
    expect(funded([doc(true, true), doc(true, true)])).toContain("Finalizing");
  });
});

describe("finishedBadge", () => {
  it("labels every finished deal, and nothing still in progress", () => {
    expect(finishedBadge("closed")).toBe("Completed");
    expect(finishedBadge("cancelled")).toBe("Cancelled");
    expect(finishedBadge("expired")).toBe("Expired");
    expect(finishedBadge("refunded")).toBe("Refunded");
    for (const state of TERMINAL_STATES) expect(finishedBadge(state)).not.toBeNull();
    expect(finishedBadge("funded")).toBeNull();
    expect(finishedBadge("disputed")).toBeNull();
  });
});
