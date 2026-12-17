"use client";

import { useQuery } from "@tanstack/react-query";

import { fetchStats } from "@/entities/stats/api/stats";
import type { Stats } from "@/entities/stats/model/types";
import { queryKeys } from "@/shared/api/query-keys";
import { useLiveConnected } from "@/shared/ws/live-store";

export function useStats(initialData?: Stats | null) {
  const live = useLiveConnected();

  return useQuery({
    queryKey: queryKeys.stats,
    queryFn: fetchStats,
    initialData: initialData ?? undefined,
    staleTime: 10_000,
    refetchInterval: live ? false : 15_000,
  });
}

export function clampProgress(progress: number) {
  const ratio = progress > 1 ? progress / 100 : progress;

  return Math.min(1, Math.max(0, Number.isFinite(ratio) ? ratio : 0));
}
