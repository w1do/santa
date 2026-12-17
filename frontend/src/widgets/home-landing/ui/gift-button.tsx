"use client";

import { useRouter } from "next/navigation";

import type { Me } from "@/entities/user/model/types";
import { useMe } from "@/entities/user/model/use-me";
import { openDonateDialog } from "@/features/donate/model/donate-dialog-event";
import { ChevronRightIcon, GiftIcon } from "@/shared/ui/icons";

import styles from "./cards.module.css";

export function GiftButton({ initialUser }: { initialUser?: Me | null }) {
  const router = useRouter();
  const { data: user, isPending } = useMe(initialUser);

  const handleClick = () => {
    if (!user) {
      router.push("/enter?next=/");
      return;
    }

    openDonateDialog();
  };

  return (
    <button type="button" className={styles.giftButton} onClick={handleClick} disabled={isPending}>
      <GiftIcon className={styles.giftButtonIcon} />
      Подарить сюрприз
      <ChevronRightIcon className={styles.giftButtonChevron} />
    </button>
  );
}
