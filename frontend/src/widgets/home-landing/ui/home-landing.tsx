import Link from "next/link";

import type { FeedPage } from "@/entities/feed/model/types";
import type { Leaderboard } from "@/entities/leaderboard/model/types";
import type { Stats } from "@/entities/stats/model/types";
import type { Me } from "@/entities/user/model/types";
import { ChevronRightIcon, GiftIcon } from "@/shared/ui/icons";
import { HOME_LIVE_DATA_ID, serializeHomeLiveData } from "@/widgets/home-landing/model/live-data";
import { CountdownTicker } from "@/widgets/home-landing/ui/countdown-ticker";
import { HomeCollectedCard } from "@/widgets/home-landing/ui/collected-card";
import { HomeDonateCard } from "@/widgets/home-landing/ui/donate-card";
import { GiftButton } from "@/widgets/home-landing/ui/gift-button";
import { HomeGiftFeedCard } from "@/widgets/home-landing/ui/gift-feed-card";
import { HomeHeroTimer } from "@/widgets/home-landing/ui/hero-timer";
import { HomeAuthButton } from "@/widgets/home-landing/ui/home-auth-button";
import { HomeLiveLoader } from "@/widgets/home-landing/ui/home-live-loader";
import { HomeLeaderboardCard } from "@/widgets/home-landing/ui/leaderboard-card";
import { Logo } from "@/widgets/home-landing/ui/logo";
import { HomeOnlinePill } from "@/widgets/home-landing/ui/online-pill";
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
  const liveData = serializeHomeLiveData({
    stats: initialStats,
    leaderboard: initialLeaderboard,
    feed: initialFeed,
    userKnown: initialUser !== undefined,
    user: initialUser ?? null,
  });

  return (
    <main id="main" className={styles.page}>
      <div className={styles.backdropFull} aria-hidden="true">
        <ScenePicture priority={false} />
      </div>
      <div className={styles.stage}>
        <div className={styles.backdrop}>
          <ScenePicture priority />
        </div>
        <div className={styles.overlay}>
          <div className={styles.topbar}>
            <Link href="/" prefetch={false} className={styles.logoPos}>
              <Logo />
            </Link>
            <div className={styles.topActions}>
              <div data-live-slot="online" className={styles.slot}>
                <HomeOnlinePill stats={initialStats} />
              </div>
              <div data-live-slot="auth" className={styles.slot}>
                <HomeAuthButton user={initialUser} />
              </div>
            </div>
          </div>
          <div className={styles.bubblePos}>
            <SpeechBubble />
          </div>
          <div className={styles.donatePos}>
            <HomeDonateCard stats={initialStats} user={initialUser} />
          </div>
          <div className={styles.collectedPos}>
            <div data-live-slot="collected" className={styles.slot}>
              <HomeCollectedCard data={initialStats} />
            </div>
          </div>
          <div className={styles.leadersPos}>
            <div data-live-slot="leaderboard" className={styles.slot}>
              <HomeLeaderboardCard data={initialLeaderboard} />
            </div>
          </div>
          <div className={styles.feedPos}>
            <div data-live-slot="feed" className={styles.slot}>
              <HomeGiftFeedCard data={initialFeed} />
            </div>
          </div>
          <div className={styles.starPos}>
            <StarChip />
          </div>
          <div className={styles.timerPos}>
            <div data-live-slot="timer" className={styles.slot}>
              <HomeHeroTimer stats={initialStats} />
            </div>
          </div>
          <div className={styles.giftPos}>
            <GiftButton anonymous={initialUser === null} className={cards.giftButton} errorClassName={cards.errorNote}>
              <GiftIcon className={cards.giftButtonIcon} />
              Подарить сюрприз
              <ChevronRightIcon className={cards.giftButtonChevron} />
            </GiftButton>
          </div>
          <CountdownTicker />
          <HomeLiveLoader />
          <script id={HOME_LIVE_DATA_ID} type="application/json" dangerouslySetInnerHTML={{ __html: liveData }} />
        </div>
      </div>
    </main>
  );
}

function ScenePicture({ priority }: { priority: boolean }) {
  return (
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
        loading={priority ? "eager" : "lazy"}
        fetchPriority={priority ? "high" : "low"}
        decoding="async"
      />
    </picture>
  );
}
