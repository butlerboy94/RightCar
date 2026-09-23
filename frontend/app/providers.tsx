// Client-side providers for the whole app. Kept in one place so root
// layout.tsx stays a server component and only this file pays the
// "use client" cost.
"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";

export function Providers({ children }: { children: React.ReactNode }) {
  // One QueryClient per browser session. useState (not a module-level
  // constant) so a server-rendered client is never shared across requests.
  const [queryClient] = useState(() => new QueryClient());

  return (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
}
