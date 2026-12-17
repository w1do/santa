"use client";

import Link from "next/link";

import type { Me } from "@/entities/user/model/types";
import { useMe } from "@/entities/user/model/use-me";
import { Avatar } from "@/entities/user/ui/avatar";
import { cn } from "@/shared/lib/utils";

export function AuthButton({ className, initialUser }: { className?: string; initialUser?: Me | null }) {
  const { data: user, isPending } = useMe(initialUser);

  if (isPending) {
    return <span aria-hidden="true" className={cn("inline-flex size-11 animate-pulse rounded-full border border-line bg-white/5", className)} />;
  }

  if (!user) {
    return (
      <Link
        href="/enter"
        className={cn(
          "inline-flex h-11 items-center justify-center rounded-full border border-line-strong bg-white/5 px-4 text-sm font-semibold text-ink transition hover:bg-white/10",
          className,
        )}
      >
        Войти
      </Link>
    );
  }

  return (
    <Link
      href="/me"
      aria-label={`Личный кабинет — ${user.nickname}`}
      title={user.nickname}
      className={cn(
        "inline-flex size-11 items-center justify-center overflow-hidden rounded-full border border-gold/45 transition hover:border-gold",
        className,
      )}
    >
      <Avatar seed={user.avatar_seed} size={44} />
    </Link>
  );
}
