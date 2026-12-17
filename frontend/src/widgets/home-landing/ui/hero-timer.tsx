"use client";

import { Fragment } from "react";

import type { Stats } from "@/entities/stats/model/types";
import { useStats } from "@/entities/stats/model/use-stats";
import { plural } from "@/shared/lib/format";
import { useCountdown } from "@/shared/lib/use-countdown";
import { ClockIcon } from "@/shared/ui/icons";

import styles from "./cards.module.css";

interface HeroTimerProps {
  initialStats: Stats | null;
}

function pad(value: number) {
  return String(value).padStart(2, "0");
}

function timerTarget(stats: Stats | null | undefined) {
  if (!stats) {
    return { label: "До окончания игры:", target: "" };
  }

  switch (stats.phase) {
    case "before_start":
      return { label: "До старта игры:", target: stats.dates.donations_start };
    case "frozen":
      return { label: "До розыгрыша:", target: stats.dates.draw_at };
    case "drawn":
      return { label: "Игра завершена", target: "" };
    default:
      return { label: "До окончания игры:", target: stats.dates.deadline };
  }
}

export function HeroTimer({ initialStats }: HeroTimerProps) {
  const { data: stats } = useStats(initialStats);
  const { label, target } = timerTarget(stats);
  const countdown = useCountdown(target, stats?.server_time ?? "");

  const cells =
    countdown.days > 0
      ? [
          { value: countdown.days, label: plural(countdown.days, ["день", "дня", "дней"]) },
          { value: countdown.hours, label: "часов" },
          { value: countdown.minutes, label: "минут" },
          { value: countdown.seconds, label: "секунд" },
        ]
      : [
          { value: countdown.hours, label: "часов" },
          { value: countdown.minutes, label: "минут" },
          { value: countdown.seconds, label: "секунд" },
        ];

  return (
    <section className={styles.timerCard} aria-label="Таймер игры">
      <ClockIcon className={styles.timerClock} />
      <div className={styles.timerBody}>
        <p className={styles.timerLabel}>{label}</p>
        {stats?.phase === "drawn" ? (
          <p className={styles.timerDone}>Итоги подведены</p>
        ) : stats ? (
          <div className={styles.timerValues} role="timer" aria-live="off">
            {cells.map((cell, index) => (
              <Fragment key={cell.label}>
                {index > 0 ? (
                  <span className={styles.timerColon} aria-hidden="true">
                    :
                  </span>
                ) : null}
                <span className={styles.timerCell}>
                  <span className={styles.timerNumber}>{pad(cell.value)}</span>
                  <span className={styles.timerUnit}>{cell.label}</span>
                </span>
              </Fragment>
            ))}
          </div>
        ) : (
          <p className={styles.timerDone} aria-hidden="true">
            — : — : —
          </p>
        )}
      </div>
    </section>
  );
}
