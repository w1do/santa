"use client";

import { useQueryClient, type InfiniteData, type QueryClient } from "@tanstack/react-query";
import { useEffect } from "react";

import type { FeedItem, FeedPage } from "@/entities/feed/model/types";
import type { Leaderboard, LeaderboardBoard, LeaderboardItem } from "@/entities/leaderboard/model/types";
import type { Stats } from "@/entities/stats/model/types";
import { queryKeys } from "@/shared/api/query-keys";
import { announceLevelUp } from "@/shared/lib/level-up";
import { setLiveConnected } from "@/shared/ws/live-store";

const wsUrl = process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:8300/api/v1/ws";

const boards: LeaderboardBoard[] = ["amount", "count", "santa_index"];

type LiveMessage =
  | { type: "hello"; online: number }
  | { type: "online"; online: number }
  | { type: "stats"; data: Stats }
  | { type: "leaderboard"; board: LeaderboardBoard; items: LeaderboardItem[] }
  | { type: "feed"; item: FeedItem }
  | { type: "atmosphere_level"; level: number; name: string; global_bonus: number };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function parseLiveMessage(raw: unknown): LiveMessage | null {
  if (typeof raw !== "string") {
    return null;
  }

  let parsed: unknown;

  try {
    parsed = JSON.parse(raw);
  } catch (error) {
    if (error instanceof SyntaxError) {
      return null;
    }

    throw error;
  }

  if (!isRecord(parsed) || typeof parsed.type !== "string") {
    return null;
  }

  return parsed as LiveMessage;
}

function prependFeedItem(current: FeedPage | undefined, item: FeedItem): FeedPage | undefined {
  if (!current) {
    return current;
  }

  return { ...current, items: [item, ...current.items.filter((entry) => entry.id !== item.id)] };
}

function updateInfiniteFeed(data: InfiniteData<FeedPage> | undefined, item: FeedItem) {
  if (!data || data.pages.length === 0) {
    return data;
  }

  const [first, ...rest] = data.pages;

  if (!first) {
    return data;
  }

  return { ...data, pages: [prependFeedItem(first, item) as FeedPage, ...rest] };
}

function updateLeaderboard(queryClient: QueryClient, board: LeaderboardBoard, items: LeaderboardItem[]) {
  for (const limit of [5, 10]) {
    queryClient.setQueryData<Leaderboard>(queryKeys.leaderboard(board, limit), (current) =>
      current ? { ...current, board, items: items.slice(0, limit) } : current,
    );
  }
}

function applyLiveMessage(queryClient: QueryClient, message: LiveMessage) {
  switch (message.type) {
    case "hello":
    case "online":
      queryClient.setQueryData<Stats>(queryKeys.stats, (current) => (current ? { ...current, online: message.online } : current));
      break;
    case "stats":
      queryClient.setQueryData<Stats>(queryKeys.stats, message.data);
      break;
    case "leaderboard": {
      if (boards.includes(message.board)) {
        updateLeaderboard(queryClient, message.board, message.items);
      }
      break;
    }
    case "feed":
      queryClient.setQueriesData<InfiniteData<FeedPage>>({ queryKey: ["feed", "infinite"] }, (current) =>
        updateInfiniteFeed(current, message.item),
      );
      queryClient.setQueriesData<FeedPage>({ queryKey: ["feed", "latest"] }, (current) =>
        prependFeedItem(current, message.item),
      );
      break;
    case "atmosphere_level":
      announceLevelUp({ level: message.level, name: message.name, global_bonus: message.global_bonus });
      break;
    default:
      break;
  }
}

export function LiveProvider() {
  const queryClient = useQueryClient();

  useEffect(() => {
    let socket: WebSocket | null = null;
    let reconnectTimer: number | undefined;
    let pingTimer: number | undefined;
    let attempt = 0;
    let disposed = false;

    const scheduleReconnect = () => {
      if (disposed) {
        return;
      }

      const delay = Math.min(30_000, 1000 * 2 ** Math.min(attempt, 5));

      attempt += 1;
      reconnectTimer = window.setTimeout(connect, delay);
    };

    const open = (): WebSocket | null => {
      try {
        return new WebSocket(wsUrl);
      } catch (error) {
        if (error instanceof Error) {
          setLiveConnected(false);
          scheduleReconnect();
          return null;
        }

        throw error;
      }
    };

    function connect() {
      if (disposed) {
        return;
      }

      socket = open();

      if (!socket) {
        return;
      }

      socket.onopen = () => {
        attempt = 0;
        setLiveConnected(true);
        pingTimer = window.setInterval(() => {
          if (socket?.readyState === WebSocket.OPEN) {
            socket.send(JSON.stringify({ type: "ping" }));
          }
        }, 25_000);
      };

      socket.onmessage = (event) => {
        const message = parseLiveMessage(event.data);

        if (message) {
          applyLiveMessage(queryClient, message);
        }
      };

      socket.onerror = () => {
        socket?.close();
      };

      socket.onclose = () => {
        setLiveConnected(false);
        window.clearInterval(pingTimer);
        socket = null;
        scheduleReconnect();
      };
    }

    connect();

    return () => {
      disposed = true;
      window.clearTimeout(reconnectTimer);
      window.clearInterval(pingTimer);
      socket?.close();
      setLiveConnected(false);
    };
  }, [queryClient]);

  return null;
}
