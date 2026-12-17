import type { Metadata } from "next";

import type { Leaderboard } from "@/entities/leaderboard/model/types";
import { serverGet } from "@/shared/api/server";
import { LeadersView } from "@/widgets/leaders-view/ui/leaders-view";

export const metadata: Metadata = {
  title: "Лидеры",
  description: "Лидерборд «Тайного Санты»: по сумме донатов, по количеству подарков и по Santa-индексу.",
  alternates: { canonical: "/leaders" },
};

export const dynamic = "force-dynamic";

export default async function LeadersPage() {
  const initialBoard = await serverGet<Leaderboard>("/leaderboard?board=amount&limit=10");

  return <LeadersView initialBoard={initialBoard} />;
}
