// Who is signed in, shared by every screen through TanStack Query. The
// backend answers "nobody" with user: null rather than a 401, so this
// never errors just because someone is signed out.
"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";

import { getSession, type Session } from "@/lib/api/auth";

export const sessionQueryKey = ["session"] as const;

export function useSession() {
  return useQuery({ queryKey: sessionQueryKey, queryFn: getSession, staleTime: 60_000 });
}

/** Replaces the cached session after signing in, out, or adding a
 * credential, so the whole app sees the change at once. */
export function useSetSession() {
  const queryClient = useQueryClient();
  return (session: Session) => {
    queryClient.setQueryData(sessionQueryKey, session);
    void queryClient.invalidateQueries({ queryKey: ["deals"] });
  };
}

/**
 * For screens that need a signed-in person. Sends anyone else to the
 * sign-in page and back here afterwards. Also sends someone who never
 * finished setting up a way to sign in (no passkey, no authenticator)
 * to finish that first, since they'd be locked out once the session
 * ends.
 */
export function useRequireSession() {
  const session = useSession();
  const router = useRouter();
  const pathname = usePathname();
  const user = session.data?.user;

  useEffect(() => {
    if (!session.data) return;
    const next = encodeURIComponent(pathname);
    if (!user) {
      router.replace(`/login?next=${next}`);
    } else if (!user.has_passkey && !user.has_authenticator) {
      router.replace(`/register?step=credential&next=${next}`);
    }
  }, [session.data, user, pathname, router]);

  const ready = Boolean(user && (user.has_passkey || user.has_authenticator));
  return { user: ready ? user : undefined, isLoading: !ready };
}
