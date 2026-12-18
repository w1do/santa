"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { DonateReturnView } from "@/features/donate/ui/donate-return";

function PaymentReturn() {
  const paymentId = useSearchParams().get("payment")?.trim();

  if (!paymentId) {
    return null;
  }

  return (
    <section className="glass rounded-3xl p-5 md:p-6" aria-labelledby="me-payment-title">
      <p className="text-[10px] font-semibold tracking-[0.18em] text-faint uppercase">Оплата доната</p>
      <h2 id="me-payment-title" className="mt-1 text-xl font-extrabold tracking-tight text-ink">
        Подтверждение оплаты
      </h2>
      <p className="mt-2 text-sm leading-relaxed text-muted">
        Платёжный сервис сообщает результат оплаты. Донат и подарок появятся после подтверждения платежа.
      </p>
      <div className="mt-4">
        <DonateReturnView />
      </div>
    </section>
  );
}

export function MePaymentReturn() {
  return (
    <Suspense fallback={null}>
      <PaymentReturn />
    </Suspense>
  );
}
