import type { Stats } from "@/entities/stats/model/types";
import { plural } from "@/shared/lib/format";
import { ClockIcon } from "@/shared/ui/icons";

import styles from "./cards.module.css";

type TimerConfig = { kind: "done" } | { kind: "countdown"; label: string; target: string };

function pad(value: number) {
  return String(value).padStart(2, "0");
}

function resolveTimer(stats: Stats | null): TimerConfig | null {
  if (!stats) {
    return null;
  }

  switch (stats.phase) {
    case "drawn":
      return { kind: "done" };
    case "before_start":
      return { kind: "countdown", label: "До старта игры:", target: stats.dates.donations_start };
    case "frozen":
      return { kind: "countdown", label: "До розыгрыша:", target: stats.dates.draw_at };
    default:
      return { kind: "countdown", label: "До окончания игры:", target: stats.dates.deadline };
  }
}

function remainingSeconds(targetIso: string, nowIso: string) {
  const target = Date.parse(targetIso);
  const now = Date.parse(nowIso);

  if (Number.isNaN(target) || Number.isNaN(now)) {
    return 0;
  }

  return Math.max(0, Math.floor((target - now) / 1000));
}

export function HomeHeroTimer({ stats }: { stats: Stats | null }) {
  const config = resolveTimer(stats);
  const remaining = config?.kind === "countdown" ? remainingSeconds(config.target, stats?.server_time ?? "") : 0;
  const days = Math.floor(remaining / 86_400);
  const hours = Math.floor((remaining % 86_400) / 3_600);
  const minutes = Math.floor((remaining % 3_600) / 60);
  const seconds = remaining % 60;

  return (
    <section className={styles.timerCard} aria-label="Таймер игры">
      <ClockIcon className={styles.timerClock} />
      <div className={styles.timerBody}>
        <p className={styles.timerLabel}>{config?.kind === "done" ? "Игра завершена" : (config?.label ?? "До окончания игры:")}</p>
        {config?.kind === "done" ? (
          <p className={styles.timerDone}>Итоги подведены</p>
        ) : config ? (
          <div className={styles.timerValues} role="timer" aria-live="off" data-countdown-target={config.target}>
            <span className={styles.timerCell} data-countdown-days hidden={days === 0}>
              <span className={styles.timerNumber} data-countdown-part="days">
                {pad(days)}
              </span>
              <span className={styles.timerUnit} data-countdown-days-label>
                {plural(days, ["день", "дня", "дней"])}
              </span>
            </span>
            <span className={styles.timerColon} data-countdown-days-colon hidden={days === 0} aria-hidden="true">
              :
            </span>
            <TimerCell part="hours" value={hours} unit="часов" />
            <span className={styles.timerColon} aria-hidden="true">
              :
            </span>
            <TimerCell part="minutes" value={minutes} unit="минут" />
            <span className={styles.timerColon} aria-hidden="true">
              :
            </span>
            <TimerCell part="seconds" value={seconds} unit="секунд" />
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

function TimerCell({ part, value, unit }: { part: string; value: number; unit: string }) {
  return (
    <span className={styles.timerCell}>
      <span className={styles.timerNumber} data-countdown-part={part}>
        {pad(value)}
      </span>
      <span className={styles.timerUnit}>{unit}</span>
    </span>
  );
}
