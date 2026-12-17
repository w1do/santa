import Link from "next/link";

import type { FeedPage } from "@/entities/feed/model/types";
import { Avatar } from "@/entities/user/ui/avatar";
import { ArrowRightIcon, GiftIcon } from "@/shared/ui/icons";

import styles from "./cards.module.css";

interface GiftFeedCardProps {
  data: FeedPage | null;
  errorMessage?: string;
  onRetry?: () => void;
}

export function HomeGiftFeedCard({ data, errorMessage, onRetry }: GiftFeedCardProps) {
  const items = data?.items.slice(0, 3) ?? [];

  return (
    <section className={`${styles.glass} ${styles.feedCard}`} aria-labelledby="home-feed-title">
      <div className={styles.feedHead}>
        <GiftIcon className={styles.feedHeadIcon} />
        <h2 id="home-feed-title" className={styles.feedTitle}>
          Кто кому подарил?
        </h2>
        <Link href="/feed" prefetch={false} className={styles.headLink}>
          Все подарки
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
        <p className={styles.emptyNote}>Подарков пока нет. Сделайте первый — и он появится здесь.</p>
      ) : (
        <ul className={styles.feedList}>
          {items.map((item) => (
            <li key={item.id} className={styles.feedRow}>
              <Avatar seed={item.donor.avatar_seed} size={42} className={styles.feedAvatar} />
              <div className={styles.feedBody}>
                <div className={styles.feedNames}>
                  <span>{item.donor.nickname}</span>
                  <ArrowRightIcon className={styles.feedArrow} />
                  <GiftIcon className={styles.feedMiniGift} />
                  {item.recipient ? (
                    <span>{item.recipient.nickname}</span>
                  ) : (
                    <span className={styles.feedSecret}>Тайный получатель</span>
                  )}
                </div>
                {item.message ? (
                  <p className={styles.feedMessage} title={item.message}>
                    {item.message}
                  </p>
                ) : null}
              </div>
              <GiftIcon className={styles.feedGift} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
