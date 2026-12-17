"use client";

import type { Stats } from "@/entities/stats/model/types";
import { useStats } from "@/entities/stats/model/use-stats";
import { UsersIcon } from "@/shared/ui/icons";

import styles from "./cards.module.css";

interface OnlinePillProps {
  initialStats: Stats | null;
}

export function OnlinePill({ initialStats }: OnlinePillProps) {
  const { data } = useStats(initialStats);
  const online = data?.online;

  return (
    <div className={styles.onlinePill} aria-label={online === undefined ? "Онлайн участников" : `Онлайн: ${online}`}>
      <span className={styles.onlineDot} aria-hidden="true" />
      <span>
        Онлайн: {online === undefined ? "—" : online}
      </span>
      <UsersIcon className={styles.onlineUsers} />
    </div>
  );
}
