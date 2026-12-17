export type LeaderboardBoard = "amount" | "count" | "santa_index";

export interface LeaderboardUser {
  nickname: string;
  public_id: string;
  avatar_seed: string;
  badge: string;
  level: number;
}

export interface LeaderboardItem {
  rank: number;
  user: LeaderboardUser;
  total_minor: number;
  gifts_count: number;
  unique_recipients: number;
  santa_index: number;
}

export interface Leaderboard {
  board: LeaderboardBoard;
  frozen: boolean;
  frozen_at: string | null;
  items: LeaderboardItem[];
}
