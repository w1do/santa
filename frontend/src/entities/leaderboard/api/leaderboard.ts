import { apiGet, withQuery } from "@/shared/api/client";
import type { Leaderboard, LeaderboardBoard } from "@/entities/leaderboard/model/types";

export function fetchLeaderboard(board: LeaderboardBoard, limit: number) {
  return apiGet<Leaderboard>(withQuery("/leaderboard", { board, limit }));
}
