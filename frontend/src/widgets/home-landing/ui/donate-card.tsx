import type { Stats } from "@/entities/stats/model/types";
import type { Me } from "@/entities/user/model/types";
import { formatMoney } from "@/shared/lib/format";
import { CoinsIcon, GiftIcon, HeartIcon, SparklesIcon } from "@/shared/ui/icons";

import styles from "./cards.module.css";
import { DonateForm } from "./donate-form";

interface DonateCardProps {
  stats: Stats | null;
  user: Me | null | undefined;
}

export function HomeDonateCard({ stats, user }: DonateCardProps) {
  const minMinor = stats?.min_donation_minor ?? 10_000;
  const minLabel = formatMoney(minMinor);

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
      <DonateForm
        anonymous={user === null}
        minMinor={minMinor}
        minLabel={minLabel}
        errorClassName={styles.donateError}
        fields={
          <div className={styles.amountField}>
            <input
              className={styles.amountInput}
              name="amount"
              inputMode="decimal"
              autoComplete="off"
              aria-label="Сумма доната, рублей"
              placeholder={`От ${minLabel}`}
            />
            <span className={styles.amountSuffix} aria-hidden="true">
              ₽
            </span>
          </div>
        }
        submit={
          <button className={styles.donateButton} type="submit">
            Поддержать
            <GiftIcon className={styles.donateButtonIcon} />
          </button>
        }
      />
    </section>
  );
}
