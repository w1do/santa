import Link from "next/link";

import type { FeedPage } from "@/entities/feed/model/types";
import type { Leaderboard } from "@/entities/leaderboard/model/types";
import type { Stats } from "@/entities/stats/model/types";
import type { Me } from "@/entities/user/model/types";
import { AuthButton } from "@/features/auth/ui/auth-button";
import { DonateDialogHost } from "@/features/donate/ui/donate-dialog-host";
import { CollectedCard } from "@/widgets/home-landing/ui/collected-card";
import { DonateCard } from "@/widgets/home-landing/ui/donate-card";
import { GiftButton } from "@/widgets/home-landing/ui/gift-button";
import { GiftFeedCard } from "@/widgets/home-landing/ui/gift-feed-card";
import { HeroTimer } from "@/widgets/home-landing/ui/hero-timer";
import { LeaderboardCard } from "@/widgets/home-landing/ui/leaderboard-card";
import { Logo } from "@/widgets/home-landing/ui/logo";
import { OnlinePill } from "@/widgets/home-landing/ui/online-pill";
import { SpeechBubble } from "@/widgets/home-landing/ui/speech-bubble";
import { StarChip } from "@/widgets/home-landing/ui/star-chip";

import cards from "./cards.module.css";
import styles from "./home-landing.module.css";

interface HomeLandingProps {
  initialStats: Stats | null;
  initialLeaderboard: Leaderboard | null;
  initialFeed: FeedPage | null;
  initialUser?: Me | null;
}

export function HomeLanding({ initialStats, initialLeaderboard, initialFeed, initialUser }: HomeLandingProps) {
  return (
    <main id="main" className={styles.page}>
      <div className={styles.backdrop}>
        <picture>
          <source
            media="(min-width: 1200px)"
            type="image/avif"
            srcSet="/bg/scene-960.avif 960w, /bg/scene-1280.avif 1280w, /bg/scene-1672.avif 1672w"
            sizes="100vw"
          />
          <source
            media="(min-width: 1200px)"
            type="image/webp"
            srcSet="/bg/scene-960.webp 960w, /bg/scene-1280.webp 1280w, /bg/scene-1672.webp 1672w"
            sizes="100vw"
          />
          <source type="image/avif" srcSet="/bg/scene-mobile.avif" />
          <img
            className={styles.backdropImage}
            src="/bg/scene-mobile.webp"
            alt=""
            width={1672}
            height={941}
            loading="eager"
            fetchPriority="high"
            decoding="async"
          />
        </picture>
      </div>
      <div className={styles.stage}>
        <div className={styles.overlay}>
          <div className={styles.topbar}>
            <Link href="/" className={styles.logoPos}>
              <Logo />
            </Link>
            <div className={styles.topActions}>
              <OnlinePill initialStats={initialStats} />
              <AuthButton className={cards.authLink} initialUser={initialUser} />
            </div>
          </div>
          <div className={styles.bubblePos}>
            <SpeechBubble />
          </div>
          <div className={styles.donatePos}>
            <DonateCard initialStats={initialStats} initialUser={initialUser} />
          </div>
          <div className={styles.collectedPos}>
            <CollectedCard initialStats={initialStats} />
          </div>
          <div className={styles.leadersPos}>
            <LeaderboardCard initialLeaderboard={initialLeaderboard} />
          </div>
          <div className={styles.feedPos}>
            <GiftFeedCard initialFeed={initialFeed} />
          </div>
          <div className={styles.starPos}>
            <StarChip />
          </div>
          <div className={styles.timerPos}>
            <HeroTimer initialStats={initialStats} />
          </div>
          <div className={styles.giftPos}>
            <GiftButton initialUser={initialUser} />
          </div>
          <DonateDialogHost />
        </div>
      </div>
    </main>
  );
}
