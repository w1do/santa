"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import type { Stats } from "@/entities/stats/model/types";
import type { Me } from "@/entities/user/model/types";
import { useMe } from "@/entities/user/model/use-me";
import { logoutUser } from "@/features/auth/model/auth";
import { getErrorMessage } from "@/shared/api/client";
import { queryKeys } from "@/shared/api/query-keys";
import { toast } from "@/shared/lib/notify";
import { AtmosphereBanner } from "@/widgets/atmosphere-banner/ui/atmosphere-banner";

import { MobileNav } from "./mobile-nav";
import { SideRail } from "./side-rail";
import { TopBar } from "./top-bar";

interface AppShellProps {
  children: ReactNode;
  initialStats: Stats | null;
  initialUser?: Me | null;
}

export function AppShell({ children, initialStats, initialUser }: AppShellProps) {
  const pathname = usePathname();
  const queryClient = useQueryClient();
  const { data: user, isPending } = useMe(initialUser);

  const logout = useMutation({
    mutationFn: logoutUser,
    onSuccess: () => {
      queryClient.setQueryData(queryKeys.me, null);
      queryClient.removeQueries({ queryKey: queryKeys.adminPrefix });
      queryClient.removeQueries({ queryKey: queryKeys.myDonations });
      queryClient.removeQueries({ queryKey: queryKeys.myGifts });
      if (pathname.startsWith("/me") || pathname.startsWith("/admin")) {
        window.location.assign(new URL("/", window.location.origin).toString());
        return;
      }

      window.location.reload();
    },
    onError: (error) => {
      toast({ title: "Не удалось выйти", description: getErrorMessage(error), tone: "error" });
    },
  });

  return (
    <div className="min-h-dvh lg:px-5 lg:py-5">
      <div className="mx-auto flex min-h-dvh w-full max-w-[1560px] border-line bg-[#110b08]/90 lg:min-h-[calc(100dvh-40px)] lg:overflow-hidden lg:rounded-[28px] lg:border">
        <SideRail pathname={pathname} isAdmin={Boolean(user?.is_admin)} />
        <div className="flex min-w-0 flex-1 flex-col">
          <TopBar
            pathname={pathname}
            user={user}
            initialUser={initialUser}
            loading={isPending}
            logoutPending={logout.isPending}
            onLogout={() => logout.mutate()}
          />
          <main id="main" className="flex-1 px-4 pt-4 pb-24 md:px-6 md:pb-10">
            <AtmosphereBanner initialStats={initialStats} />
            <div className="mt-4">{children}</div>
          </main>
        </div>
      </div>
      <MobileNav pathname={pathname} isAdmin={Boolean(user?.is_admin)} />
    </div>
  );
}
