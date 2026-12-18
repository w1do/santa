"use client";

import { QueryClientProvider } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";

import { createQueryClient } from "@/shared/api/query-client";
import { LevelUpBanner } from "@/shared/ui/level-up-banner";
import { Toaster } from "@/shared/ui/toaster";
import { LiveProvider } from "@/shared/ws/live-provider";

export function AppProviders({ children }: { children: ReactNode }) {
  const [queryClient] = useState(() => createQueryClient());

  return (
    <QueryClientProvider client={queryClient}>
      <LiveProvider />
      {children}
      <LevelUpBanner />
      <Toaster />
    </QueryClientProvider>
  );
}
