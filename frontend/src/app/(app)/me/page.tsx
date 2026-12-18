import type { Metadata } from "next";

import { RequireAuth } from "@/features/auth/ui/guards";
import { MePaymentReturn } from "@/features/donate/ui/me-payment-return";
import { ProfileCabinet } from "@/widgets/profile-cabinet/ui/profile-cabinet";

export const metadata: Metadata = {
  title: "Личный кабинет",
  description: "Профиль участника «Тайного Санты», личный уровень, очки и история подарков.",
  robots: { index: false, follow: false },
};

export default function MePage() {
  return (
    <RequireAuth>
      <div className="space-y-4">
        <MePaymentReturn />
        <ProfileCabinet />
      </div>
    </RequireAuth>
  );
}
