import type { Stats } from "@/entities/stats/model/types";
import { UsersIcon } from "@/shared/ui/icons";

import styles from "./cards.module.css";

export function HomeOnlinePill({ stats }: { stats: Stats | null }) {
  const online = stats?.online;

  return (
    <div className={styles.onlinePill} aria-label={online === undefined ? "Онлайн участников" : `Онлайн: ${online}`}>
      <span className={styles.onlineDot} aria-hidden="true" />
      <span>Онлайн: {online ?? "—"}</span>
      <UsersIcon className={styles.onlineUsers} />
    </div>
  );
}
