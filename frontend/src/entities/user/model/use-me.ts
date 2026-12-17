"use client";

import { useQuery } from "@tanstack/react-query";

import { fetchMe } from "@/entities/user/api/me";
import type { Me } from "@/entities/user/model/types";
import { queryKeys } from "@/shared/api/query-keys";

export function useMe(initialUser?: Me | null) {
  return useQuery({
    queryKey: queryKeys.me,
    queryFn: fetchMe,
    initialData: initialUser === undefined ? undefined : initialUser,
    retry: false,
    staleTime: 30_000,
  });
}
