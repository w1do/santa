import type { Metadata } from "next";

import type { FeedPage } from "@/entities/feed/model/types";
import { serverGet } from "@/shared/api/server";
import { FeedView } from "@/widgets/feed-view/ui/feed-view";

export const metadata: Metadata = {
  title: "Лента подарков",
  description: "Публичная лента подарков «Тайного Санты»: кто дарит, сколько и с какими словами.",
  alternates: { canonical: "/feed" },
};

export const dynamic = "force-dynamic";

export default async function FeedPage() {
  const initialPage = await serverGet<FeedPage>("/feed?limit=20");

  return <FeedView initialPage={initialPage} />;
}
