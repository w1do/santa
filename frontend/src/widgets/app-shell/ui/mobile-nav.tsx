"use client";

import Link from "next/link";

import { cn } from "@/shared/lib/utils";

import { isActivePath, visibleNavItems } from "./nav-items";

interface MobileNavProps {
  pathname: string;
  isAdmin: boolean;
}

export function MobileNav({ pathname, isAdmin }: MobileNavProps) {
  return (
    <nav
      aria-label="Основная навигация"
      className="fixed inset-x-3 bottom-3 z-40 flex items-center justify-around rounded-2xl border border-line bg-[#160f0c]/95 px-1.5 py-1.5 backdrop-blur md:hidden"
    >
      {visibleNavItems(isAdmin).map((item) => {
        const active = isActivePath(pathname, item.href);

        return (
          <Link
            key={item.href}
            href={item.href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "flex min-h-11 min-w-11 flex-1 flex-col items-center justify-center gap-0.5 rounded-xl text-[10px] font-semibold transition",
              active ? "bg-gold/12 text-gold" : "text-muted",
            )}
          >
            <item.Icon className="size-5" />
            {item.shortLabel}
          </Link>
        );
      })}
    </nav>
  );
}
