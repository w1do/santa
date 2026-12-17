import type { Stats } from "@/entities/stats/model/types";
import { clampProgress } from "@/entities/stats/model/progress";
import { formatMoney, formatPercent } from "@/shared/lib/format";
import { GiftIcon, SparklesIcon } from "@/shared/ui/icons";

import styles from "./cards.module.css";

interface CollectedCardProps {
  data: Stats | null;
  errorMessage?: string;
  onRetry?: () => void;
}

export function HomeCollectedCard({ data, errorMessage, onRetry }: CollectedCardProps) {
  return (
    <section className={`${styles.glass} ${styles.collectedCard}`} aria-labelledby="home-collected-title">
      <div className={styles.collectedTop}>
        <GiftIcon className={styles.collectedIcon} />
        <div>
          <p id="home-collected-title" className={styles.collectedLabel}>
            Собрано уже:
          </p>
          {data ? (
            <p className={styles.collectedAmount}>{formatMoney(data.collected_minor)}</p>
          ) : (
            <div className={styles.loadingValue} aria-hidden="true" />
          )}
        </div>
      </div>

      {errorMessage ? (
        <p className={styles.errorNote} role="alert">
          {errorMessage}
          {onRetry ? (
            <button type="button" className={styles.retryButton} onClick={onRetry}>
              Повторить
            </button>
          ) : null}
        </p>
      ) : !data ? (
        <div className={styles.loadingRows} aria-hidden="true">
          <div className={styles.loadingRow} />
          <div className={styles.loadingRow} />
        </div>
      ) : (
        <>
          <CollectedProgress stats={data} />
          <AtmosphereRow stats={data} />
        </>
      )}
    </section>
  );
}

function CollectedProgress({ stats }: { stats: Stats }) {
  const progress = stats.goal_minor > 0 ? Math.min(100, (stats.collected_minor / stats.goal_minor) * 100) : 0;

  return (
    <div className={styles.collectedProgressRow}>
      <div
        className={styles.progressTrack}
        role="progressbar"
        aria-label="Прогресс сбора подарков"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(progress)}
      >
        <div className={styles.progressFill} style={{ width: `${progress}%` }} />
      </div>
      <span className={styles.collectedGoal}>До цели: {formatMoney(stats.goal_minor)}</span>
    </div>
  );
}

function AtmosphereRow({ stats }: { stats: Stats }) {
  const atmosphere = stats.atmosphere;
  const progress = clampProgress(atmosphere.progress);

  return (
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
        aria-valuenow={Math.round(progress * 100)}
      >
        <span className={styles.atmosphereFill} style={{ width: `${progress * 100}%`, display: "block" }} />
      </span>
      <span className={styles.atmospherePercent}>{Math.round(progress * 100)}%</span>
    </div>
  );
}
