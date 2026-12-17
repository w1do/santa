import type { Metadata } from "next";

import { AdminView } from "@/features/admin/admin-view";
import { RequireAdmin } from "@/features/auth/ui/guards";

export const metadata: Metadata = {
  title: "Админка",
  description: "Управление участниками, донатами, конфигурацией и розыгрышем.",
  robots: { index: false, follow: false },
};

export default function AdminPage() {
  return (
    <RequireAdmin>
      <AdminView />
    </RequireAdmin>
  );
}
