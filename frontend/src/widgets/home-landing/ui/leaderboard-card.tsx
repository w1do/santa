import Link from "next/link";

import type { Leaderboard } from "@/entities/leaderboard/model/types";
import { Avatar } from "@/entities/user/ui/avatar";
import { formatMoney } from "@/shared/lib/format";
import { cn } from "@/shared/lib/utils";
import { ArrowRightIcon, GiftIcon, TrophyIcon } from "@/shared/ui/icons";

import styles from "./cards.module.css";

interface LeaderboardCardProps {
  data: Leaderboard | null;
  errorMessage?: string;
  onRetry?: () => void;
}

export function HomeLeaderboardCard({ data, errorMessage, onRetry }: LeaderboardCardProps) {
  const items = data?.items.slice(0, 5) ?? [];

  return (
    <section className={`${styles.glass} ${styles.leadersCard}`} aria-labelledby="home-leaders-title">
      <div className={styles.leadersHead}>
        <TrophyIcon className={styles.leadersTrophy} />
        <h2 id="home-leaders-title" className={styles.headTitle}>
          Лидеры
        </h2>
        <Link href="/leaders" prefetch={false} className={styles.headLink}>
          Все участники
          <ArrowRightIcon className={styles.headLinkIcon} />
        </Link>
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
          <div className={styles.loadingRow} />
        </div>
      ) : items.length === 0 ? (
        <p className={styles.emptyNote}>Пока нет лидеров — сделайте первый донат и возглавьте список.</p>
      ) : (
        <ol className={styles.leadersList}>
          {items.map((item) => (
            <li key={`${item.rank}-${item.user.public_id}`} className={styles.leaderRow}>
              <span
                className={cn(
                  styles.rank,
                  item.rank === 1 && styles.rankFirst,
                  item.rank === 2 && styles.rankSecond,
                  item.rank === 3 && styles.rankThird,
                )}
              >
                {item.rank}
              </span>
              <Avatar seed={item.user.avatar_seed} size={38} className={styles.leaderAvatar} />
              <span className={styles.leaderName}>{item.user.nickname}</span>
              <GiftIcon className={styles.leaderGift} />
              <span className={styles.leaderAmount}>{formatMoney(item.total_minor)}</span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
