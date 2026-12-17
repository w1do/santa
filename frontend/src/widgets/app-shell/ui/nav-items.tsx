import type { ComponentType, SVGProps } from "react";

import { FeedIcon, HomeIcon, ShieldIcon, TrophyIcon, UserIcon } from "@/shared/ui/icons";

export interface NavItem {
  href: string;
  label: string;
  shortLabel: string;
  Icon: ComponentType<SVGProps<SVGSVGElement>>;
  adminOnly?: boolean;
}

export const navItems: NavItem[] = [
  { href: "/", label: "Главная", shortLabel: "Главная", Icon: HomeIcon },
  { href: "/me", label: "Личный кабинет", shortLabel: "ЛК", Icon: UserIcon },
  { href: "/feed", label: "Лента подарков", shortLabel: "Лента", Icon: FeedIcon },
  { href: "/leaders", label: "Лидеры", shortLabel: "Лидеры", Icon: TrophyIcon },
  { href: "/admin", label: "Админка", shortLabel: "Админка", Icon: ShieldIcon, adminOnly: true },
];

export function isActivePath(pathname: string, href: string) {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}

export function visibleNavItems(isAdmin: boolean) {
  return navItems.filter((item) => !item.adminOnly || isAdmin);
}
