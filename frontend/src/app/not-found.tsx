import Link from "next/link";

import { GiftIcon } from "@/shared/ui/icons";

export const dynamic = "force-dynamic";

export default function NotFound() {
  return (
    <main id="main" className="flex min-h-dvh flex-col items-center justify-center px-4 py-16 text-center">
      <span className="grid size-16 place-items-center rounded-full bg-gold/12 text-gold">
        <GiftIcon className="size-8" />
      </span>
      <p className="mt-5 text-xs font-semibold tracking-[0.2em] text-faint uppercase">Ошибка 404</p>
      <h1 className="mt-1 text-2xl font-extrabold text-ink">Такой страницы нет</h1>
      <p className="mt-2 max-w-md text-sm leading-relaxed text-muted">
        Возможно, ссылка устарела или в адресе опечатка. Вернитесь на главную — там Санта, сундук и подарки.
      </p>
      <Link
        href="/"
        className="mt-6 inline-flex h-11 items-center rounded-full bg-gold px-6 text-sm font-bold text-[#2b1b08] transition hover:brightness-105"
      >
        На главную
      </Link>
    </main>
  );
}
