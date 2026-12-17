"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";

import { fetchFeed } from "@/entities/feed/api/feed";
import type { FeedPage } from "@/entities/feed/model/types";
import { queryKeys } from "@/shared/api/query-keys";
import { useLiveConnected } from "@/shared/ws/live-store";

export function useLatestFeed(limit: number, initialData?: FeedPage | null) {
  const live = useLiveConnected();

  return useQuery({
    queryKey: queryKeys.feedLatest(limit),
    queryFn: () => fetchFeed(limit),
    initialData: initialData ?? undefined,
    staleTime: 10_000,
    refetchInterval: live ? false : 15_000,
  });
}

export function useFeedInfinite(limit: number, initialPage?: FeedPage | null) {
  const live = useLiveConnected();

  return useInfiniteQuery({
    queryKey: queryKeys.feedInfinite(limit),
    queryFn: ({ pageParam }) => fetchFeed(limit, pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined,
    initialData: initialPage ? { pages: [initialPage], pageParams: [null] } : undefined,
    staleTime: 10_000,
    refetchInterval: live ? false : 20_000,
  });
}
