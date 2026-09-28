// The frame around every screen: a slim header, the demo-mode banner
// while any partner is a mock (CLAUDE.md section 17 rule 14), and a
// single phone-width column. Mobile first (section 11): the column is
// sized for a phone held in one hand and simply stays centered on
// bigger screens.
"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { useSession } from "@/hooks/use-session";
import { logout } from "@/lib/api/auth";
import { errorMessage } from "@/lib/api/client";

export function DemoBanner() {
  const { data } = useSession();
  if (!data?.is_demo_mode) return null;
  return (
    <div
      role="status"
      className="bg-amber-100 px-4 py-2 text-center text-xs font-medium text-amber-950 dark:bg-amber-900 dark:text-amber-50"
    >
      Demo mode: identity checks, title checks, and escrow are simulated. No real money moves.
    </div>
  );
}

function SiteHeader() {
  const { data } = useSession();
  const router = useRouter();
  const queryClient = useQueryClient();
  const user = data?.user;

  async function signOut() {
    try {
      await logout();
      queryClient.clear();
      router.push("/");
    } catch (error) {
      toast.error(errorMessage(error));
    }
  }

  return (
    <header className="border-b pt-[env(safe-area-inset-top,0px)]">
      <div className="mx-auto flex h-14 max-w-xl items-center justify-between px-4">
        <Link href={user ? "/deals" : "/"} className="text-lg font-semibold tracking-tight">
          RightCar
        </Link>
        {user ? (
          <nav className="flex items-center gap-1">
            <Button asChild variant="ghost" size="sm">
              <Link href="/deals">My deals</Link>
            </Button>
            <Button asChild variant="ghost" size="sm">
              <Link href="/settings/security">Security</Link>
            </Button>
            <Button variant="ghost" size="sm" onClick={signOut}>
              Sign out
            </Button>
          </nav>
        ) : (
          <Button asChild variant="ghost" size="sm">
            <Link href="/login">Sign in</Link>
          </Button>
        )}
      </div>
    </header>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <>
      <SiteHeader />
      <DemoBanner />
      <main className="mx-auto flex w-full max-w-xl flex-1 flex-col gap-6 px-4 py-6 pb-[calc(env(safe-area-inset-bottom,0px)+1.5rem)]">
        {children}
      </main>
    </>
  );
}

/** A centered spinner-free placeholder while a screen loads. Text rather
 * than a spinner so screen readers announce it. */
export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <p role="status" className="py-16 text-center text-sm text-muted-foreground">
      {label}
    </p>
  );
}
