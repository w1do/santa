import Link from "next/link";

import type { Me } from "@/entities/user/model/types";
import { Avatar } from "@/entities/user/ui/avatar";

import styles from "./cards.module.css";

export function HomeAuthButton({ user }: { user: Me | null | undefined }) {
  if (user) {
    return (
      <Link
        href="/me"
        prefetch={false}
        aria-label={`Личный кабинет — ${user.nickname}`}
        title={user.nickname}
        className={styles.authLink}
      >
        <Avatar seed={user.avatar_seed} size={44} />
      </Link>
    );
  }

  return (
    <Link href="/enter" prefetch={false} className={styles.authLink}>
      Войти
    </Link>
  );
}
