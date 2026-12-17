import { apiGet } from "@/shared/api/client";
import type { Stats } from "@/entities/stats/model/types";

export function fetchStats() {
  return apiGet<Stats>("/stats");
}
