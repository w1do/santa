"use client";

import type { Stats } from "@/entities/stats/model/types";
import { clampProgress, useStats } from "@/entities/stats/model/use-stats";
import { formatMoney, formatPercent } from "@/shared/lib/format";
import { GiftIcon, SparklesIcon } from "@/shared/ui/icons";

import styles from "./cards.module.css";

interface CollectedCardProps {
  initialStats: Stats | null;
}

export function CollectedCard({ initialStats }: CollectedCardProps) {
  const { data: stats, isError, refetch } = useStats(initialStats);

  if (!stats) {
    return (
      <section className={`${styles.glass} ${styles.collectedCard}`} aria-label="Сбор подарков">
        {isError ? (
          <p className={styles.errorNote}>
            Не удалось загрузить сбор
            <button type="button" className={styles.retryButton} onClick={() => refetch()}>
              Повторить
            </button>
          </p>
        ) : (
          <div className={styles.loadingRows} aria-hidden="true">
            <div className={styles.loadingRow} />
            <div className={styles.loadingRow} />
          </div>
        )}
      </section>
    );
  }

  const atmosphere = stats.atmosphere;
  const collectionProgress = stats.goal_minor > 0 ? Math.min(100, (stats.collected_minor / stats.goal_minor) * 100) : 0;
  const atmosphereProgress = clampProgress(atmosphere.progress);

  return (
    <section className={`${styles.glass} ${styles.collectedCard}`} aria-labelledby="home-collected-title">
      <div className={styles.collectedTop}>
        <GiftIcon className={styles.collectedIcon} />
        <div>
          <p id="home-collected-title" className={styles.collectedLabel}>
            Собрано уже:
          </p>
          <p className={styles.collectedAmount}>{formatMoney(stats.collected_minor)}</p>
        </div>
      </div>
      <div className={styles.collectedProgressRow}>
        <div
          className={styles.progressTrack}
          role="progressbar"
          aria-label="Прогресс сбора подарков"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(collectionProgress)}
        >
          <div className={styles.progressFill} style={{ width: `${collectionProgress}%` }} />
        </div>
        <span className={styles.collectedGoal}>До цели: {formatMoney(stats.goal_minor)}</span>
      </div>
      <div
        className={styles.atmosphereRow}
        title={`Атмосфера: уровень ${atmosphere.level}, бонус к тикетам ${formatPercent(atmosphere.global_bonus)}`}
      >
        <SparklesIcon className={styles.atmosphereIcon} />
        <span className={styles.atmosphereName}>
          Атмосфера · Уровень {atmosphere.level} «{atmosphere.level_name}»
        </span>
        <span
          className={styles.atmosphereTrack}
          role="progressbar"
          aria-label="Прогресс уровня атмосферы"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(atmosphereProgress * 100)}
        >
          <span className={styles.atmosphereFill} style={{ width: `${atmosphereProgress * 100}%`, display: "block" }} />
        </span>
        <span className={styles.atmospherePercent}>{Math.round(atmosphereProgress * 100)}%</span>
      </div>
    </section>
  );
}
