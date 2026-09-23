// UUID creation for money-action idempotency keys. See CLAUDE.md section
// 5.5: a key is created once when a money-action drawer (fund, release)
// opens, sent as the Idempotency-Key header, and reused on every retry of
// that same action, never regenerated on retry.

/** Creates a new idempotency key. Call this once per money action attempt. */
export function createIdempotencyKey(): string {
  return crypto.randomUUID();
}
