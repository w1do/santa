import type { FeedPage } from "@/entities/feed/model/types";
import type { Leaderboard } from "@/entities/leaderboard/model/types";
import type { Stats } from "@/entities/stats/model/types";
import type { Me } from "@/entities/user/model/types";

export interface HomeLiveData {
  stats: Stats | null;
  leaderboard: Leaderboard | null;
  feed: FeedPage | null;
  userKnown: boolean;
  user: Me | null;
}

export const HOME_LIVE_DATA_ID = "home-live-data";

export function emptyHomeLiveData(): HomeLiveData {
  return { stats: null, leaderboard: null, feed: null, userKnown: false, user: null };
}

export function serializeHomeLiveData(data: HomeLiveData) {
  return JSON.stringify(data)
    .replace(/</g, "\\u003c")
    .replace(/>/g, "\\u003e")
    .replace(/&/g, "\\u0026")
    .replace(/\u2028/g, "\\u2028")
    .replace(/\u2029/g, "\\u2029");
}
