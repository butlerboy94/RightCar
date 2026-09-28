// The only place money gets formatted for display. See CLAUDE.md section 7:
// every amount everywhere else is an integer number of cents, never a float.
// Components must call formatCents() instead of doing their own math or
// division by 100.

/**
 * Formats an integer cent amount as US dollars, e.g. 3000000 -> "$30,000.00".
 * Throws on a non-integer input so a stray float can never reach the UI.
 */
export function formatCents(cents: number): string {
  if (!Number.isInteger(cents)) {
    throw new Error(`formatCents received a non-integer value: ${cents}`);
  }

  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
  }).format(cents / 100);
}

/**
 * Formats an integer cent amount without the currency symbol, e.g.
 * 9900 -> "99.00". Useful inline in copy that already says "$".
 */
export function formatCentsPlain(cents: number): string {
  if (!Number.isInteger(cents)) {
    throw new Error(`formatCentsPlain received a non-integer value: ${cents}`);
  }

  return (cents / 100).toFixed(2);
}

/**
 * Parses what a person typed into a dollar field ("24,500", "$24,500.5",
 * "24500.00") into integer cents, or null if it isn't a valid amount.
 * Works on the digits as text, never through a float, so "0.29" is 29
 * cents exactly (CLAUDE.md section 7 rule 1).
 */
export function parseDollarsToCents(input: string): number | null {
  const cleaned = input.trim().replace(/^\$/, "").replaceAll(",", "");
  const match = /^(\d+)(?:\.(\d{0,2}))?$/.exec(cleaned);
  if (!match) return null;
  const dollars = match[1];
  const cents = (match[2] ?? "").padEnd(2, "0");
  const total = Number(dollars) * 100 + Number(cents);
  return Number.isSafeInteger(total) ? total : null;
}
