"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { createPortal, flushSync } from "react-dom";
import { createRoot, type Root } from "react-dom/client";

import type { FeedPage } from "@/entities/feed/model/types";
import type { Leaderboard } from "@/entities/leaderboard/model/types";
import type { Stats } from "@/entities/stats/model/types";
import type { Me } from "@/entities/user/model/types";
import { useLatestFeed } from "@/entities/feed/model/use-feed";
import { useLeaderboard } from "@/entities/leaderboard/model/use-leaderboard";
import { useStats } from "@/entities/stats/model/use-stats";
import { fetchMe } from "@/entities/user/api/me";
import { useMe } from "@/entities/user/model/use-me";
import {
  OPEN_DONATE_EVENT,
  setPendingDonate,
  type DonateDialogDetail,
} from "@/features/donate/model/donate-dialog-event";
import { DonateDialogHost } from "@/features/donate/ui/donate-dialog-host";
import { ApiError, getErrorMessage } from "@/shared/api/client";
import { queryKeys } from "@/shared/api/query-keys";
import { toast } from "@/shared/lib/notify";
import { LevelUpBanner } from "@/shared/ui/level-up-banner";
import { Toaster } from "@/shared/ui/toaster";
import { LiveProvider } from "@/shared/ws/live-provider";

import { HomeAuthButton } from "../ui/home-auth-button";
import { HomeCollectedCard } from "../ui/collected-card";
import { HomeGiftFeedCard } from "../ui/gift-feed-card";
import { HomeHeroTimer } from "../ui/hero-timer";
import { HomeLeaderboardCard } from "../ui/leaderboard-card";
import { HomeOnlinePill } from "../ui/online-pill";
import { HOME_LIVE_DATA_ID, emptyHomeLiveData, type HomeLiveData } from "./live-data";

let queryClient: QueryClient | null = null;
let root: Root | null = null;
let mounted = false;

function shouldRetry(failureCount: number, error: unknown) {
  if (error instanceof ApiError && error.status >= 400 && error.status < 500) {
    return false;
  }

  return failureCount < 1;
}

function readLiveData(): HomeLiveData {
  const element = document.getElementById(HOME_LIVE_DATA_ID);

  if (!element?.textContent) {
    return emptyHomeLiveData();
  }

  try {
    return JSON.parse(element.textContent) as HomeLiveData;
  } catch (error) {
    if (error instanceof SyntaxError) {
      return emptyHomeLiveData();
    }

    throw error;
  }
}

function getClient() {
  if (queryClient) {
    return queryClient;
  }

  const data = readLiveData();

  queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 15_000,
        retry: shouldRetry,
        refetchOnWindowFocus: false,
      },
    },
  });

  if (data.userKnown) {
    queryClient.setQueryData(queryKeys.me, data.user);
  }

  return queryClient;
}

function OnlineLive({ initial }: { initial: Stats | null }) {
  const { data } = useStats(initial);

  return <HomeOnlinePill stats={data ?? null} />;
}

function CollectedLive({ initial }: { initial: Stats | null }) {
  const query = useStats(initial);

  return (
    <HomeCollectedCard
      data={query.data ?? null}
      errorMessage={query.isError ? getErrorMessage(query.error, "Не удалось загрузить сбор") : undefined}
      onRetry={() => {
        query.refetch();
      }}
    />
  );
}

function LeaderboardLive({ initial }: { initial: Leaderboard | null }) {
  const query = useLeaderboard("amount", 5, initial);

  return (
    <HomeLeaderboardCard
      data={query.data ?? null}
      errorMessage={query.isError ? getErrorMessage(query.error, "Не удалось загрузить лидеров") : undefined}
      onRetry={() => {
        query.refetch();
      }}
    />
  );
}

function FeedLive({ initial }: { initial: FeedPage | null }) {
  const query = useLatestFeed(3, initial);

  return (
    <HomeGiftFeedCard
      data={query.data ?? null}
      errorMessage={query.isError ? getErrorMessage(query.error, "Не удалось загрузить ленту") : undefined}
      onRetry={() => {
        query.refetch();
      }}
    />
  );
}

function TimerLive({ initial }: { initial: Stats | null }) {
  const { data } = useStats(initial);

  return <HomeHeroTimer stats={data ?? null} />;
}

function AuthLive({ initial }: { initial: Me | null | undefined }) {
  const { data } = useMe(initial);

  return <HomeAuthButton user={data} />;
}

function Slot({ target, children }: { target: HTMLElement | undefined; children: ReactNode }) {
  return target ? createPortal(children, target) : null;
}

function HomeLiveSlots({ data, slots }: { data: HomeLiveData; slots: Record<string, HTMLElement> }) {
  return (
    <>
      <Slot target={slots.online}>
        <OnlineLive initial={data.stats} />
      </Slot>
      <Slot target={slots.auth}>
        <AuthLive initial={data.userKnown ? data.user : undefined} />
      </Slot>
      <Slot target={slots.collected}>
        <CollectedLive initial={data.stats} />
      </Slot>
      <Slot target={slots.leaderboard}>
        <LeaderboardLive initial={data.leaderboard} />
      </Slot>
      <Slot target={slots.feed}>
        <FeedLive initial={data.feed} />
      </Slot>
      <Slot target={slots.timer}>
        <TimerLive initial={data.stats} />
      </Slot>
    </>
  );
}

function collectSlots() {
  const slots: Record<string, HTMLElement> = {};

  document.querySelectorAll<HTMLElement>("[data-live-slot]").forEach((element) => {
    const name = element.dataset.liveSlot;

    if (!name) {
      return;
    }

    element.replaceChildren();
    slots[name] = element;
  });

  return slots;
}

export function ensureRuntime() {
  if (mounted) {
    return;
  }

  mounted = true;

  const data = readLiveData();
  const client = getClient();
  const slots = collectSlots();
  const host = document.createElement("div");
  host.setAttribute("data-home-live-root", "");
  document.body.appendChild(host);
  root = createRoot(host);

  flushSync(() => {
    root?.render(
      <QueryClientProvider client={client}>
        <LiveProvider />
        <HomeLiveSlots data={data} slots={slots} />
        <DonateDialogHost />
        <LevelUpBanner />
        <Toaster />
      </QueryClientProvider>,
    );
  });
}

export async function openDonateDialogLazy(detail: DonateDialogDetail = {}) {
  ensureRuntime();

  const client = getClient();
  let user = client.getQueryData<Me | null>(queryKeys.me);

  if (user === undefined) {
    try {
      user = await fetchMe();
      client.setQueryData(queryKeys.me, user);
    } catch (error) {
      if (!(error instanceof Error)) {
        throw error;
      }

      toast({ title: "Не удалось проверить вход", description: getErrorMessage(error), tone: "error" });
      return;
    }
  }

  if (!user) {
    window.location.assign(new URL("/enter?next=/", window.location.origin).toString());
    return;
  }

  setPendingDonate(detail);
  window.dispatchEvent(new CustomEvent<DonateDialogDetail>(OPEN_DONATE_EVENT, { detail }));
}
