import { GiftIcon } from "@/shared/ui/icons";

import styles from "./cards.module.css";

export function Logo() {
  return (
    <span className={styles.logo}>
      <GiftIcon className={styles.logoMark} />
      <h1 className={styles.logoText}>
        Тайный
        <br />
        Санта
      </h1>
    </span>
  );
}
