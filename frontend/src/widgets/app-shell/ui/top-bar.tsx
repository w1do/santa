"use client";

import type { ReactNode } from "react";

import type { Me } from "@/entities/user/model/types";
import { AuthButton } from "@/features/auth/ui/auth-button";
import { formatChance, formatInteger } from "@/shared/lib/format";
import { LogoutIcon, StarIcon, TargetIcon, TicketIcon } from "@/shared/ui/icons";
import { Badge } from "@/shared/ui/badge";

interface SectionMeta {
  eyebrow: string;
  title: string;
  personalized?: boolean;
}

const sections: Record<string, SectionMeta> = {
  "/me": { eyebrow: "Личный кабинет", title: "Личный кабинет", personalized: true },
  "/feed": { eyebrow: "Сообщество", title: "Лента подарков" },
  "/leaders": { eyebrow: "Соревнование", title: "Лидеры" },
  "/admin": { eyebrow: "Управление", title: "Админка" },
};

function resolveSection(pathname: string): SectionMeta {
  const match = Object.keys(sections).find((prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`));

  return (match && sections[match]) || { eyebrow: "Тайный Санта", title: "Тайный Санта" };
}

function CounterPill({ icon, label, value }: { icon: ReactNode; label: string; value: string }) {
  return (
    <span
      title={`${label}: ${value}`}
      className="inline-flex h-9 items-center gap-1.5 rounded-full border border-line bg-white/4 px-3 text-xs font-semibold text-ink"
    >
      <span className="text-gold [&_svg]:size-4">{icon}</span>
      <span className="sr-only">{label}:</span>
      <span className="tabular-nums">{value}</span>
    </span>
  );
}

interface TopBarProps {
  pathname: string;
  user: Me | null | undefined;
  initialUser?: Me | null;
  loading: boolean;
  logoutPending: boolean;
  onLogout: () => void;
}

export function TopBar({ pathname, user, initialUser, loading, logoutPending, onLogout }: TopBarProps) {
  const section = resolveSection(pathname);
  const title = section.personalized && user ? `Привет, ${user.nickname}` : section.title;

  return (
    <header className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-line px-4 py-3 md:px-6">
      <div className="min-w-0 flex-1 basis-40">
        <p className="text-[10px] font-semibold tracking-[0.2em] text-faint uppercase">{section.eyebrow}</p>
        <div className="mt-0.5 flex flex-wrap items-center gap-2">
          <h1 className="truncate text-lg font-extrabold tracking-tight text-ink">{title}</h1>
          {user ? (
            <Badge tone={user.is_blocked ? "red" : "green"}>{user.is_blocked ? "Заблокирован" : "В игре"}</Badge>
          ) : !loading ? (
            <Badge>Гость</Badge>
          ) : null}
        </div>
      </div>

      {user ? (
        <div className="flex flex-wrap items-center gap-1.5">
          <CounterPill icon={<StarIcon />} label="Очки" value={formatInteger(user.points)} />
          <CounterPill icon={<TicketIcon />} label="Тикеты" value={formatInteger(user.tickets)} />
          <CounterPill icon={<TargetIcon />} label="Шанс" value={formatChance(user.chance)} />
        </div>
      ) : null}

      <div className="flex items-center gap-2">
        <AuthButton initialUser={initialUser} />
        {user ? (
          <button
            type="button"
            onClick={onLogout}
            disabled={logoutPending}
            aria-label="Выйти из аккаунта"
            title="Выйти"
            className="inline-flex h-11 cursor-pointer items-center gap-1.5 rounded-full border border-line px-3 text-xs font-semibold text-muted transition hover:border-danger/50 hover:text-danger disabled:cursor-progress disabled:opacity-50"
          >
            <LogoutIcon className="size-4" />
            <span className="hidden sm:inline">Выйти</span>
          </button>
        ) : null}
      </div>
    </header>
  );
}
