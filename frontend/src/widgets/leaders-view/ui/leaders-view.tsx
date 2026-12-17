"use client";

import { useState } from "react";

import { useLeaderboard } from "@/entities/leaderboard/model/use-leaderboard";
import type { Leaderboard, LeaderboardBoard } from "@/entities/leaderboard/model/types";
import { RankBadge } from "@/entities/leaderboard/ui/rank-badge";
import { Avatar } from "@/entities/user/ui/avatar";
import { getErrorMessage } from "@/shared/api/client";
import { formatInteger, formatMoney } from "@/shared/lib/format";
import { cn } from "@/shared/lib/utils";
import { Badge } from "@/shared/ui/badge";
import { EmptyState } from "@/shared/ui/empty-state";
import { ErrorState } from "@/shared/ui/error-state";
import { TrophyIcon } from "@/shared/ui/icons";
import { LocalDateTime } from "@/shared/ui/local-date-time";
import { Skeleton } from "@/shared/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/shared/ui/tabs";

const boardTabs: { value: LeaderboardBoard; label: string; description: string }[] = [
  { value: "amount", label: "По сумме", description: "Кто собрал больше всех — сумма донатов." },
  { value: "count", label: "По количеству", description: "Кто отправил больше всех подарков." },
  {
    value: "santa_index",
    label: "Santa-индекс",
    description: "Сумма × число уникальных получателей. В зачёт идут участники с тремя подарками и больше.",
  },
];

const columns = ["Место", "Участник", "Сумма", "Подарков", "Получателей", "Santa-индекс"] as const;

function BoardSkeleton() {
  return (
    <div className="space-y-2" aria-hidden="true">
      <Skeleton className="h-12 rounded-2xl" />
      <Skeleton className="h-12 rounded-2xl" />
      <Skeleton className="h-12 rounded-2xl" />
      <Skeleton className="h-12 rounded-2xl" />
    </div>
  );
}

function BoardPanel({ board, initialData }: { board: LeaderboardBoard; initialData: Leaderboard | null }) {
  const query = useLeaderboard(board, 10, initialData);
  const meta = boardTabs.find((tab) => tab.value === board) ?? boardTabs[0]!;
  const items = query.data?.items ?? [];

  return (
    <div className="glass rounded-3xl p-4 md:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-muted">{meta.description}</p>
        {query.data ? (
          query.data.frozen ? (
            <Badge tone="gold">
              Зафиксировано
              {query.data.frozen_at ? (
                <>
                  {" "}
                  <LocalDateTime iso={query.data.frozen_at} />
                </>
              ) : null}
            </Badge>
          ) : (
            <Badge tone="green">Приём донатов идёт</Badge>
          )
        ) : null}
      </div>

      <div className="mt-3">
        {query.isPending ? (
          <BoardSkeleton />
        ) : query.isError ? (
          <ErrorState
            title="Не удалось загрузить лидерборд"
            message={getErrorMessage(query.error)}
            action={
              <button
                type="button"
                onClick={() => query.refetch()}
                className="rounded-full border border-gold/50 px-4 py-1.5 text-xs font-semibold text-gold transition hover:bg-gold/10"
              >
                Повторить
              </button>
            }
          />
        ) : items.length === 0 ? (
          <EmptyState
            icon={<TrophyIcon />}
            title="Пока пусто"
            description="В топ попадают участники, отправившие три подарка и больше."
          />
        ) : (
          <div className="scroll-thin overflow-x-auto">
            <table className="w-full min-w-[640px] border-collapse text-left text-[13px]">
              <caption className="sr-only">{`Лидерборд: ${meta.label}`}</caption>
              <thead>
                <tr className="text-[11px] font-semibold text-faint">
                  {columns.map((column) => (
                    <th key={column} scope="col" className="py-2 pr-4 font-semibold whitespace-nowrap">
                      {column}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={`${item.rank}-${item.user.public_id}`} className="border-t border-white/6">
                    <td className="py-2.5 pr-4">
                      <RankBadge rank={item.rank} />
                    </td>
                    <td className="py-2.5 pr-4">
                      <div className="flex items-center gap-2.5">
                        <Avatar seed={item.user.avatar_seed} size={34} />
                        <div className="min-w-0">
                          <p className="truncate text-sm font-semibold text-ink">{item.user.nickname}</p>
                          <p className="truncate text-[11px] text-faint">
                            {item.user.badge} · уровень {item.user.level}
                          </p>
                        </div>
                      </div>
                    </td>
                    <td className={cn("py-2.5 pr-4 whitespace-nowrap tabular-nums", board === "amount" ? "font-bold text-gold" : "text-muted")}>
                      {formatMoney(item.total_minor)}
                    </td>
                    <td className={cn("py-2.5 pr-4 tabular-nums", board === "count" ? "font-bold text-gold" : "text-muted")}>
                      {formatInteger(item.gifts_count)}
                    </td>
                    <td className="py-2.5 pr-4 text-muted tabular-nums">{formatInteger(item.unique_recipients)}</td>
                    <td className={cn("py-2.5 tabular-nums", board === "santa_index" ? "font-bold text-gold" : "text-muted")}>
                      {formatInteger(item.santa_index)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

export function LeadersView({ initialBoard }: { initialBoard: Leaderboard | null }) {
  const [board, setBoard] = useState<LeaderboardBoard>("amount");

  return (
    <div className="space-y-4">
      <p className="max-w-2xl text-sm leading-relaxed text-muted">
        Три взгляда на одних и тех же героев. Участники с тремя подарками и больше попадают в зачёт, а после дедлайна
        результаты фиксируются.
      </p>
      <Tabs value={board} onValueChange={(value) => setBoard(value as LeaderboardBoard)}>
        <TabsList aria-label="Виды лидерборда" className="w-fit max-w-full">
          {boardTabs.map((tab) => (
            <TabsTrigger key={tab.value} value={tab.value}>
              {tab.label}
            </TabsTrigger>
          ))}
        </TabsList>
        {boardTabs.map((tab) => (
          <TabsContent key={tab.value} value={tab.value}>
            <BoardPanel board={tab.value} initialData={tab.value === "amount" ? initialBoard : null} />
          </TabsContent>
        ))}
      </Tabs>
    </div>
  );
}
