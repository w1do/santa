import { apiGet, withQuery } from "@/shared/api/client";
import type { FeedPage } from "@/entities/feed/model/types";

export function fetchFeed(limit: number, cursor?: string | null) {
  return apiGet<FeedPage>(withQuery("/feed", { limit, cursor: cursor ?? undefined }));
}
