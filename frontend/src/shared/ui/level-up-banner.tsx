"use client";

import { useEffect, useState } from "react";

import { LEVEL_UP_EVENT, type LevelUpDetail } from "@/shared/lib/level-up";
import { SparklesIcon } from "@/shared/ui/icons";

export function LevelUpBanner() {
  const [banner, setBanner] = useState<LevelUpDetail | null>(null);

  useEffect(() => {
    let timer: number | undefined;

    const onLevelUp = (event: Event) => {
      const detail = (event as CustomEvent<LevelUpDetail>).detail;

      setBanner(detail);
      window.clearTimeout(timer);
      timer = window.setTimeout(() => setBanner(null), 6500);
    };

    window.addEventListener(LEVEL_UP_EVENT, onLevelUp);

    return () => {
      window.removeEventListener(LEVEL_UP_EVENT, onLevelUp);
      window.clearTimeout(timer);
    };
  }, []);

  return (
    <div className="pointer-events-none fixed inset-x-0 top-4 z-[80] flex justify-center px-4" aria-live="assertive">
      {banner ? (
        <div
          role="status"
          className="toast-enter glass flex max-w-full items-center gap-3 rounded-2xl border border-gold/40 px-5 py-3 shadow-[0_18px_60px_rgba(246,195,67,0.25)]"
        >
          <span className="grid size-10 shrink-0 place-items-center rounded-full bg-gold/15 text-gold">
            <SparklesIcon className="size-5" />
          </span>
          <div className="min-w-0">
            <p className="text-sm font-bold text-ink">Новый уровень атмосферы — {banner.level}</p>
            <p className="text-xs text-muted">
              {banner.name ? `«${banner.name}»` : "Уровень достигнут"}
              {banner.global_bonus ? ` · бонус к тикетам +${Math.round(banner.global_bonus * 100)}%` : ""}
            </p>
          </div>
        </div>
      ) : null}
    </div>
  );
}
