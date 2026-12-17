"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import type { Me } from "@/entities/user/model/types";
import { useMe } from "@/entities/user/model/use-me";
import { openDonateDialog } from "@/features/donate/model/donate-dialog-event";
import type { Stats } from "@/entities/stats/model/types";
import { useStats } from "@/entities/stats/model/use-stats";
import { formatMoney, parseRublesToMinor } from "@/shared/lib/format";
import { CoinsIcon, GiftIcon, HeartIcon, SparklesIcon } from "@/shared/ui/icons";

import styles from "./cards.module.css";

interface DonateCardProps {
  initialStats: Stats | null;
  initialUser?: Me | null;
}

export function DonateCard({ initialStats, initialUser }: DonateCardProps) {
  const router = useRouter();
  const { data: user, isPending: userPending } = useMe(initialUser);
  const { data: stats } = useStats(initialStats);
  const [amount, setAmount] = useState("");
  const [fieldError, setFieldError] = useState<string | null>(null);
  const minMinor = stats?.min_donation_minor ?? 10_000;

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    const minor = parseRublesToMinor(amount);

    if (minor === null || minor <= 0) {
      setFieldError("Введите сумму числом, например 500");
      return;
    }

    if (minor < minMinor) {
      setFieldError(`Минимальный донат — ${formatMoney(minMinor)}`);
      return;
    }

    setFieldError(null);

    if (!user) {
      router.push("/enter?next=/");
      return;
    }

    openDonateDialog({ amountMinor: minor });
  };

  return (
    <section className={`${styles.glass} ${styles.donateCard}`} aria-labelledby="home-donate-title">
      <div className={styles.donateHead}>
        <CoinsIcon className={styles.donateCoins} />
        <h2 id="home-donate-title" className={styles.donateTitle}>
          Внести донат
        </h2>
        <SparklesIcon className={styles.donateSparkles} />
      </div>
      <p className={styles.donateNote}>
        Поддержите игру и помогите
        <br />
        сделать больше подарков!
        <HeartIcon className={styles.donateNoteHeart} />
      </p>
      <form onSubmit={handleSubmit} noValidate aria-label="Форма доната">
        <div className={styles.amountField}>
          <input
            className={styles.amountInput}
            inputMode="decimal"
            autoComplete="off"
            aria-label="Сумма доната, рублей"
            aria-invalid={Boolean(fieldError)}
            placeholder={`От ${formatMoney(minMinor)}`}
            value={amount}
            onChange={(event) => setAmount(event.target.value)}
          />
          <span className={styles.amountSuffix} aria-hidden="true">
            ₽
          </span>
        </div>
        {fieldError ? (
          <p className={styles.donateError} role="alert">
            {fieldError}
          </p>
        ) : null}
        <button className={styles.donateButton} type="submit" disabled={userPending}>
          Поддержать
          <GiftIcon className={styles.donateButtonIcon} />
        </button>
      </form>
    </section>
  );
}
