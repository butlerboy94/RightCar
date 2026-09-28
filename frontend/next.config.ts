// Next.js config. The important part is the proxy: the browser only ever
// talks to this server's origin, and /api/* and /documents/* are passed
// through to Django (CLAUDE.md D15). One origin means the session cookie
// is always same-site, CSRF only has one trusted origin, and passkeys
// work the same on localhost and through an HTTPS tunnel.
import type { NextConfig } from "next";

// Where the Django backend is reachable from this Next.js server (not
// from the browser). In Docker Compose that's the backend service name.
const BACKEND_INTERNAL_URL =
  process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8000";

// Extra hostnames allowed to load dev assets, for example a Cloudflare
// quick tunnel (docs/runbooks/phone-testing.md). Comma-separated
// hostnames, no scheme or port.
const DEV_ORIGINS = (process.env.DEV_ALLOWED_ORIGINS ?? "")
  .split(",")
  .map((origin) => origin.trim())
  .filter(Boolean);

const nextConfig: NextConfig = {
  // Every Django URL ends in a slash. Next's default would 308-redirect
  // /api/deals/ to /api/deals before the rewrite below ever ran, and
  // Django would then redirect it back, so turn that off.
  skipTrailingSlashRedirect: true,
  allowedDevOrigins: DEV_ORIGINS,
  // The service worker must never be cached, or a fix to it could take
  // days to reach phones (Next.js PWA guide). It may only load our own
  // scripts.
  async headers() {
    return [
      {
        source: "/sw.js",
        headers: [
          { key: "Content-Type", value: "application/javascript; charset=utf-8" },
          { key: "Cache-Control", value: "no-cache, no-store, must-revalidate" },
          { key: "Content-Security-Policy", value: "default-src 'self'; script-src 'self'" },
        ],
      },
    ];
  },
  async rewrites() {
    return [
      { source: "/api/:path*/", destination: `${BACKEND_INTERNAL_URL}/api/:path*/` },
      {
        source: "/documents/:path*/",
        destination: `${BACKEND_INTERNAL_URL}/documents/:path*/`,
      },
    ];
  },
};

export default nextConfig;
