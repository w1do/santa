"use client";

import { useMe } from "@/entities/user/model/use-me";
import { DonationsTable } from "@/widgets/profile-cabinet/ui/donations-table";
import { GiftsTable } from "@/widgets/profile-cabinet/ui/gifts-table";
import { LevelCard } from "@/widgets/profile-cabinet/ui/level-card";
import { ProfileCard } from "@/widgets/profile-cabinet/ui/profile-card";
import { StatsCard } from "@/widgets/profile-cabinet/ui/stats-card";

export function ProfileCabinet() {
  const { data: user } = useMe();

  if (!user) {
    return null;
  }

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-3">
        <ProfileCard user={user} />
        <LevelCard user={user} />
        <StatsCard user={user} />
      </div>
      <div className="grid gap-4 xl:grid-cols-2">
        <DonationsTable />
        <GiftsTable />
      </div>
    </div>
  );
}
