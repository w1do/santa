"use client";

import { useInfiniteQuery } from "@tanstack/react-query";

import { fetchMyDonations, fetchMyGifts } from "@/entities/donation/api/donations";
import { queryKeys } from "@/shared/api/query-keys";

const HISTORY_LIMIT = 20;

export function useMyDonations() {
  return useInfiniteQuery({
    queryKey: queryKeys.myDonations,
    queryFn: ({ pageParam }) => fetchMyDonations(pageParam, HISTORY_LIMIT),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined,
  });
}

export function useMyGifts() {
  return useInfiniteQuery({
    queryKey: queryKeys.myGifts,
    queryFn: ({ pageParam }) => fetchMyGifts(pageParam, HISTORY_LIMIT),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined,
  });
}
