"use client";

import { useQuery } from "@tanstack/react-query";

import { fetchLeaderboard } from "@/entities/leaderboard/api/leaderboard";
import type { Leaderboard, LeaderboardBoard } from "@/entities/leaderboard/model/types";
import { queryKeys } from "@/shared/api/query-keys";
import { useLiveConnected } from "@/shared/ws/live-store";

export function useLeaderboard(board: LeaderboardBoard, limit: number, initialData?: Leaderboard | null) {
  const live = useLiveConnected();

  return useQuery({
    queryKey: queryKeys.leaderboard(board, limit),
    queryFn: () => fetchLeaderboard(board, limit),
    initialData: initialData ?? undefined,
    staleTime: 10_000,
    refetchInterval: live ? false : 15_000,
  });
}
