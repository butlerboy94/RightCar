// Small SSR-safe media query hook, used by responsive-dialog.tsx to decide
// Dialog (desktop) vs Drawer (mobile). Not in the CLAUDE.md repo map by
// name, it is a implementation detail of that component.
"use client";

import { useEffect, useState } from "react";

export function useMediaQuery(query: string): boolean {
  // Lazy initializer reads the real value on first client render instead of
  // setting state from inside the effect, which would cause an extra render.
  const [matches, setMatches] = useState(
    () => typeof window !== "undefined" && window.matchMedia(query).matches,
  );

  useEffect(() => {
    const mediaQueryList = window.matchMedia(query);
    const listener = (event: MediaQueryListEvent) => setMatches(event.matches);
    mediaQueryList.addEventListener("change", listener);
    return () => mediaQueryList.removeEventListener("change", listener);
  }, [query]);

  return matches;
}
