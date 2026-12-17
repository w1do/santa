"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";

import { ApiError } from "@/shared/api/client";
import { LevelUpBanner } from "@/shared/ui/level-up-banner";
import { Toaster } from "@/shared/ui/toaster";
import { LiveProvider } from "@/shared/ws/live-provider";

function shouldRetry(failureCount: number, error: unknown) {
  if (error instanceof ApiError && error.status >= 400 && error.status < 500) {
    return false;
  }

  return failureCount < 1;
}

export function AppProviders({ children }: { children: ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 15_000,
            retry: shouldRetry,
            refetchOnWindowFocus: false,
          },
        },
      }),
  );

  return (
    <QueryClientProvider client={queryClient}>
      <LiveProvider />
      {children}
      <LevelUpBanner />
      <Toaster />
    </QueryClientProvider>
  );
}
