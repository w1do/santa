import type { Metadata } from "next";

import { RequireAuth } from "@/features/auth/ui/guards";
import { ProfileCabinet } from "@/widgets/profile-cabinet/ui/profile-cabinet";

export const metadata: Metadata = {
  title: "Личный кабинет",
  description: "Профиль участника «Тайного Санты», личный уровень, очки и история подарков.",
  robots: { index: false, follow: false },
};

export default function MePage() {
  return (
    <RequireAuth>
      <ProfileCabinet />
    </RequireAuth>
  );
}
