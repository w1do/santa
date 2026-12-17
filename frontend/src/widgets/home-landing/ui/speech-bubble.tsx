import { HeartIcon } from "@/shared/ui/icons";

import styles from "./cards.module.css";

export function SpeechBubble() {
  return (
    <div className={styles.bubble}>
      <p className={styles.bubbleText}>
        Подарки делают
        <br />
        мир лучше!
        <HeartIcon className={styles.bubbleHeart} />
      </p>
    </div>
  );
}
