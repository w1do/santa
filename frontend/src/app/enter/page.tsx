import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { AppProviders } from "@/app/providers";
import { AuthForm } from "@/features/auth/ui/auth-form";
import { GiftIcon } from "@/shared/ui/icons";
import { Skeleton } from "@/shared/ui/skeleton";

export const metadata: Metadata = {
  title: "Вход в игру",
  description: "Вход в «Тайный Санта 2027» в один клик: ник и email или телефон — без пароля.",
  robots: { index: false, follow: false },
};

export const dynamic = "force-dynamic";

export default function EnterPage() {
  return (
    <main id="main" className="flex min-h-dvh flex-col items-center justify-center px-4 py-10">
      <Link href="/" className="mb-6 inline-flex items-center gap-3 text-ink transition hover:text-gold">
        <GiftIcon className="size-9 text-gold" />
        <span className="text-lg font-extrabold leading-none">
          Тайный
          <br />
          Санта
        </span>
      </Link>

      <section className="glass w-full max-w-[440px] rounded-[28px] p-6 md:p-8" aria-labelledby="enter-title">
        <p className="text-[10px] font-semibold tracking-[0.18em] text-faint uppercase">Вход в игру</p>
        <h1 id="enter-title" className="mt-1 text-2xl font-extrabold tracking-tight text-ink">
          Один шаг до подарка
        </h1>
        <p className="mt-2 text-sm leading-relaxed text-muted">
          Придумайте ник и оставьте email или телефон. Этого достаточно, чтобы участвовать, дарить и получать сюрпризы.
        </p>
        <AppProviders>
          <Suspense
            fallback={
              <div className="mt-5 space-y-3" aria-hidden="true">
                <Skeleton className="h-12 rounded-full" />
                <Skeleton className="h-12 rounded-2xl" />
                <Skeleton className="h-12 rounded-2xl" />
                <Skeleton className="h-12 rounded-full" />
              </div>
            }
          >
            <AuthForm />
          </Suspense>
        </AppProviders>
      </section>

      <p className="mt-5 max-w-sm text-center text-[11px] leading-relaxed text-faint">
        Уже зарегистрированы? Переключите режим на «Уже участвую» и войдите по тому же контакту.
      </p>
    </main>
  );
}
