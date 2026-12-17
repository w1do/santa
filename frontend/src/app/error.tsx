"use client";

import Link from "next/link";

import { AlertIcon } from "@/shared/ui/icons";

export default function GlobalError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <main id="main" className="flex min-h-dvh flex-col items-center justify-center px-4 py-16 text-center">
      <span className="grid size-16 place-items-center rounded-full bg-danger/12 text-danger">
        <AlertIcon className="size-8" />
      </span>
      <p className="mt-5 text-xs font-semibold tracking-[0.2em] text-faint uppercase">Что-то сломалось</p>
      <h1 className="mt-1 text-2xl font-extrabold text-ink">Не удалось открыть страницу</h1>
      <p className="mt-2 max-w-md text-sm leading-relaxed text-muted">
        Мы уже знаем об ошибке. Попробуйте обновить страницу или вернуться на главную.
      </p>
      <div className="mt-6 flex flex-wrap items-center justify-center gap-2">
        <button
          type="button"
          onClick={() => reset()}
          className="inline-flex h-11 cursor-pointer items-center rounded-full bg-gold px-6 text-sm font-bold text-[#2b1b08] transition hover:brightness-105"
        >
          Попробовать снова
        </button>
        <Link
          href="/"
          className="inline-flex h-11 items-center rounded-full border border-line-strong px-6 text-sm font-semibold text-ink transition hover:bg-white/5"
        >
          На главную
        </Link>
      </div>
    </main>
  );
}
