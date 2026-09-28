// lib/money.ts: the only place money is formatted or parsed (CLAUDE.md
// section 7). Integer cents in, integer cents out, never a float.
import { describe, expect, it } from "vitest";

import { formatCents, formatCentsPlain, parseDollarsToCents } from "@/lib/money";

describe("formatCents", () => {
  it("formats integer cents as dollars", () => {
    expect(formatCents(3_000_000)).toBe("$30,000.00");
    expect(formatCents(9_900)).toBe("$99.00");
    expect(formatCents(0)).toBe("$0.00");
  });

  it("refuses a float, so one can never reach the UI", () => {
    expect(() => formatCents(99.5)).toThrow();
    expect(() => formatCentsPlain(0.1)).toThrow();
  });
});

describe("parseDollarsToCents", () => {
  it.each([
    ["24500", 2_450_000],
    ["24,500", 2_450_000],
    ["$24,500.00", 2_450_000],
    ["24500.5", 2_450_050],
    ["0.29", 29],
    ["0.07", 7],
    [" 100 ", 10_000],
  ])("parses %j as %i cents", (input, cents) => {
    expect(parseDollarsToCents(input)).toBe(cents);
  });

  it("gets amounts right that floats get wrong", () => {
    // 0.29 * 100 is 28.999999999999996 in floating point.
    expect(parseDollarsToCents("0.29")).toBe(29);
    expect(parseDollarsToCents("1.15")).toBe(115);
  });

  it.each(["", "abc", "12.345", "-5", "1e5", "$", "12.3.4"])("rejects %j", (input) => {
    expect(parseDollarsToCents(input)).toBeNull();
  });
});
