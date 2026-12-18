import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { AppProviders } from "@/app/providers";
import { DonateReturnView } from "@/features/donate/ui/donate-return";
import { GiftIcon } from "@/shared/ui/icons";
import { Skeleton } from "@/shared/ui/skeleton";

export const metadata: Metadata = {
  title: "Подтверждение оплаты",
  description: "Статус оплаты доната в «Тайный Санта 2027».",
  robots: { index: false, follow: false },
};

export const dynamic = "force-dynamic";

export default function DonateReturnPage() {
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

      <section className="glass w-full max-w-[440px] rounded-[28px] p-6 md:p-8" aria-labelledby="donate-return-title">
        <p className="text-[10px] font-semibold tracking-[0.18em] text-faint uppercase">Оплата доната</p>
        <h1 id="donate-return-title" className="mt-1 text-2xl font-extrabold tracking-tight text-ink">
          Подтверждение оплаты
        </h1>
        <p className="mt-2 text-sm leading-relaxed text-muted">
          Платёжный сервис сообщает результат оплаты. Донат и подарок появятся после подтверждения платежа.
        </p>
        <div className="mt-5">
          <AppProviders>
            <Suspense
              fallback={
                <div className="space-y-3" aria-hidden="true">
                  <Skeleton className="h-12 rounded-2xl" />
                  <Skeleton className="h-10 w-40 rounded-full" />
                </div>
              }
            >
              <DonateReturnView />
            </Suspense>
          </AppProviders>
        </div>
      </section>
    </main>
  );
}
