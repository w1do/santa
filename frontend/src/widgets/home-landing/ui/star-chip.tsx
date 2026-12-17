import { HeartIcon, StarIcon } from "@/shared/ui/icons";

import styles from "./cards.module.css";

export function StarChip() {
  return (
    <aside className={styles.starChip} aria-label="Пожелание">
      <StarIcon className={styles.starIcon} />
      <p className={styles.starText}>
        Давай сделаем
        <br />
        этот Новый год особенным!
      </p>
      <HeartIcon className={styles.starHeart} />
    </aside>
  );
}
