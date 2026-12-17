import { cookies } from "next/headers";

import type { FeedPage } from "@/entities/feed/model/types";
import type { Leaderboard } from "@/entities/leaderboard/model/types";
import type { Stats } from "@/entities/stats/model/types";
import { serverGet, serverGetMe, sessionCookieHeader } from "@/shared/api/server";
import { siteDescription, siteName, siteUrl } from "@/shared/lib/site";
import { HomeLanding } from "@/widgets/home-landing/ui/home-landing";

export const dynamic = "force-dynamic";

const structuredData = {
  "@context": "https://schema.org",
  "@type": "WebSite",
  name: siteName,
  url: siteUrl,
  description: siteDescription,
  inLanguage: "ru",
  potentialAction: {
    "@type": "DonateAction",
    name: "Внести донат на подарки",
    target: `${siteUrl}/`,
  },
};

export default async function HomePage() {
  const session = (await cookies()).get("santa_session")?.value;
  const [stats, leaderboard, feed, me] = await Promise.all([
    serverGet<Stats>("/stats"),
    serverGet<Leaderboard>("/leaderboard?board=amount&limit=5"),
    serverGet<FeedPage>("/feed?limit=3"),
    serverGetMe(sessionCookieHeader(session)),
  ]);

  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(structuredData) }} />
      <HomeLanding initialStats={stats} initialLeaderboard={leaderboard} initialFeed={feed} initialUser={me} />
    </>
  );
}
