"use client";

import Link from "next/link";

import { useLiveConnected } from "@/shared/ws/live-store";
import { GiftIcon } from "@/shared/ui/icons";
import { cn } from "@/shared/lib/utils";

import { isActivePath, visibleNavItems } from "./nav-items";

interface SideRailProps {
  pathname: string;
  isAdmin: boolean;
}

export function SideRail({ pathname, isAdmin }: SideRailProps) {
  const live = useLiveConnected();

  return (
    <aside className="hidden w-[68px] shrink-0 flex-col items-center border-r border-line py-5 md:flex">
      <Link
        href="/"
        aria-label="Тайный Санта — на главную"
        className="mb-8 grid size-11 place-items-center rounded-2xl text-gold transition hover:bg-white/5"
      >
        <GiftIcon className="size-7" />
      </Link>
      <nav aria-label="Основная навигация" className="flex flex-col items-center gap-2">
        {visibleNavItems(isAdmin).map((item) => {
          const active = isActivePath(pathname, item.href);

          return (
            <Link
              key={item.href}
              href={item.href}
              title={item.label}
              aria-current={active ? "page" : undefined}
              className={cn(
                "relative grid size-11 place-items-center rounded-2xl transition",
                active ? "bg-gold/12 text-gold" : "text-muted hover:bg-white/6 hover:text-ink",
              )}
            >
              {active ? (
                <span className="absolute top-1/2 -left-[13px] h-6 w-[3px] -translate-y-1/2 rounded-full bg-gold" aria-hidden="true" />
              ) : null}
              <item.Icon className="size-[22px]" />
              <span className="sr-only">{item.label}</span>
            </Link>
          );
        })}
      </nav>
      <div className="mt-auto flex flex-col items-center">
        <span
          title={live ? "Обновления по WebSocket подключены" : "WebSocket переподключается, данные обновляются опросом"}
          className="grid size-9 place-items-center rounded-full border border-line"
        >
          <span className={cn("size-2 rounded-full", live ? "bg-online" : "bg-faint")} aria-hidden="true" />
          <span className="sr-only">{live ? "Онлайн-обновления подключены" : "Онлайн-обновления переподключаются"}</span>
        </span>
      </div>
    </aside>
  );
}
