import type { ReactNode } from "react";
import { cookies } from "next/headers";

import type { Stats } from "@/entities/stats/model/types";
import { serverGet, serverGetMe, sessionCookieHeader } from "@/shared/api/server";
import { AppProviders } from "@/app/providers";
import { AppShell } from "@/widgets/app-shell/ui/app-shell";

export const dynamic = "force-dynamic";

export default async function InnerLayout({ children }: { children: ReactNode }) {
  const session = (await cookies()).get("santa_session")?.value;
  const [stats, me] = await Promise.all([serverGet<Stats>("/stats"), serverGetMe(sessionCookieHeader(session))]);

  return (
    <AppProviders>
      <AppShell initialStats={stats} initialUser={me}>
        {children}
      </AppShell>
    </AppProviders>
  );
}
