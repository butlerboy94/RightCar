// Root layout for every page. Sets the safe-area padding every mobile
// screen relies on (see CLAUDE.md section 11) and wraps the app in the
// shared providers (TanStack Query, toasts) and the app shell (header,
// demo banner, the phone-width column).
import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { AppShell } from "@/components/app-shell";
import { Providers } from "./providers";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "RightCar",
  description:
    "Maryland private party car sales, verified, escrow protected, and simple.",
  manifest: "/manifest.webmanifest",
  // iOS ignores most of the manifest: it needs its own icon (a PNG, not
  // SVG) and these flags to open full screen from the home screen.
  icons: { icon: "/icons/icon.svg", apple: "/icons/apple-touch-icon.png" },
  appleWebApp: { capable: true, title: "RightCar", statusBarStyle: "default" },
};

// viewport-fit=cover lets the app draw under the notch/home indicator on
// iOS so fixed bottom bars (like "Release funds") can pad for the safe
// area instead of leaving a dead strip or getting covered by the home bar.
export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#0f172a",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">
        <Providers>
          <AppShell>{children}</AppShell>
        </Providers>
      </body>
    </html>
  );
}
