// Client-side providers for the whole app. Kept in one place so root
// layout.tsx stays a server component and only this file pays the
// "use client" cost.
"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";

import { PwaSetup } from "@/components/pwa";
import { Toaster } from "@/components/ui/sonner";

export function Providers({ children }: { children: React.ReactNode }) {
  // One QueryClient per browser session. useState (not a module-level
  // constant) so a server-rendered client is never shared across requests.
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          // A 4xx means "no" (not found, not allowed), retrying won't
          // change the answer. Network blips still get retried.
          queries: {
            retry: (failureCount, error) =>
              !(error && "status" in error && Number(error.status) < 500) && failureCount < 3,
          },
        },
      }),
  );

  return (
    <QueryClientProvider client={queryClient}>
      {children}
      <Toaster position="top-center" richColors />
      <PwaSetup />
    </QueryClientProvider>
  );
}
