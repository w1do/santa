"use client";

import type { ReactNode } from "react";

import type { Stats } from "@/entities/stats/model/types";
import { clampProgress } from "@/entities/stats/model/progress";
import { useStats } from "@/entities/stats/model/use-stats";
import { formatInteger, formatPercent } from "@/shared/lib/format";
import { Badge } from "@/shared/ui/badge";
import { ErrorState } from "@/shared/ui/error-state";
import { SparklesIcon } from "@/shared/ui/icons";
import { Skeleton } from "@/shared/ui/skeleton";

interface AtmosphereBannerProps {
  initialStats: Stats | null;
}

function RetryButton({ onRetry }: { onRetry: () => void }) {
  return (
    <button
      type="button"
      onClick={onRetry}
      className="rounded-full border border-gold/50 px-4 py-1.5 text-xs font-semibold text-gold transition hover:bg-gold/10"
    >
      Повторить
    </button>
  );
}

export function AtmosphereBanner({ initialStats }: AtmosphereBannerProps) {
  const { data: stats, isError, isPending, refetch } = useStats(initialStats);

  if (!stats) {
    if (isError && !isPending) {
      return (
        <ErrorState
          title="Шкала атмосферы недоступна"
          message="Не удалось загрузить уровень атмосферы. Остальные разделы работают."
          action={<RetryButton onRetry={() => refetch()} />}
        />
      );
    }

    return <Skeleton className="h-[104px] w-full rounded-3xl" />;
  }

  const atmosphere = stats.atmosphere;
  const progress = clampProgress(atmosphere.progress);

  return (
    <section className="glass flex flex-col gap-3 rounded-3xl p-4 md:flex-row md:items-center md:gap-5 md:p-5" aria-labelledby="atmosphere-title">
      <div className="flex items-center gap-3">
        <span className="grid size-11 shrink-0 place-items-center rounded-2xl bg-gold/12 text-gold">
          <SparklesIcon className="size-5" />
        </span>
        <div>
          <p className="text-[10px] font-semibold tracking-[0.18em] text-faint uppercase">Атмосфера</p>
          <h2 id="atmosphere-title" className="text-sm font-bold text-ink">
            Уровень {atmosphere.level} — {atmosphere.level_name}
          </h2>
        </div>
      </div>
      <div className="flex flex-1 items-center gap-3">
        <div
          className="h-2.5 flex-1 overflow-hidden rounded-full bg-white/10"
          role="progressbar"
          aria-label="Прогресс уровня атмосферы"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(progress * 100)}
        >
          <div
            className="h-full rounded-full bg-gradient-to-r from-[#ffd866] to-[#f0a830] transition-[width] duration-500"
            style={{ width: `${progress * 100}%` }}
          />
        </div>
        <span className="text-xs font-bold text-ink tabular-nums">{Math.round(progress * 100)}%</span>
      </div>
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
        <Badge tone="gold">Бонус к тикетам +{formatPercent(atmosphere.global_bonus)}</Badge>
        <span className="tabular-nums">
          {formatInteger(atmosphere.points)} из {formatInteger(atmosphere.next_threshold)} очков
        </span>
      </div>
    </section>
  );
}

export function PageIntro({ children }: { children: ReactNode }) {
  return <p className="text-sm leading-relaxed text-muted">{children}</p>;
}
