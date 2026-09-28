// Where to send someone after they sign in. The ?next= value comes from
// the URL, which anyone can craft, so only same-site paths are allowed:
// a link like /login?next=https://evil.example must never bounce a
// freshly signed-in person to another site (an open redirect).

export function safeNextPath(next: string | null | undefined, fallback = "/deals"): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) {
    return fallback;
  }
  return next;
}
