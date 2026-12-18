"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { fetchPaymentStatus, type PaymentStatusValue } from "@/features/donate/api/donations";
import { getErrorMessage } from "@/shared/api/client";
import { queryKeys } from "@/shared/api/query-keys";
import { toast } from "@/shared/lib/notify";
import { Button } from "@/shared/ui/button";
import { Skeleton } from "@/shared/ui/skeleton";

const POLL_INTERVAL_MS = 2_500;
const WAIT_TIMEOUT_MS = 60_000;

function isSuccessStatus(status: PaymentStatusValue | undefined) {
  return status === "succeeded" || status === "paid";
}

function isFinalStatus(status: PaymentStatusValue | undefined) {
  return isSuccessStatus(status) || status === "failed" || status === "expired";
}

export function DonateReturnView() {
  const searchParams = useSearchParams();
  const paymentId = searchParams.get("payment")?.trim() ?? "";
  const queryClient = useQueryClient();
  const [startedAt, setStartedAt] = useState(() => Date.now());
  const [timedOut, setTimedOut] = useState(false);

  const statusQuery = useQuery({
    queryKey: queryKeys.paymentStatus(paymentId),
    queryFn: () => fetchPaymentStatus(paymentId),
    enabled: Boolean(paymentId) && !timedOut,
    refetchInterval: (query) => {
      const status = query.state.data?.status;

      if (timedOut || isFinalStatus(status)) {
        return false;
      }

      if (Date.now() - startedAt >= WAIT_TIMEOUT_MS) {
        return false;
      }

      return POLL_INTERVAL_MS;
    },
    staleTime: 0,
  });

  const status = statusQuery.data?.status;
  const succeeded = isSuccessStatus(status);

  useEffect(() => {
    if (!paymentId || timedOut || isFinalStatus(status)) {
      return undefined;
    }

    const remaining = Math.max(0, startedAt + WAIT_TIMEOUT_MS - Date.now());
    const timer = window.setTimeout(() => setTimedOut(true), remaining);

    return () => window.clearTimeout(timer);
  }, [paymentId, startedAt, status, timedOut]);

  useEffect(() => {
    if (!succeeded) {
      return;
    }

    queryClient.invalidateQueries({ queryKey: queryKeys.me });
    queryClient.invalidateQueries({ queryKey: queryKeys.stats });
    queryClient.invalidateQueries({ queryKey: queryKeys.feedPrefix });
    queryClient.invalidateQueries({ queryKey: queryKeys.leaderboardPrefix });
    queryClient.invalidateQueries({ queryKey: queryKeys.myDonations });
    queryClient.invalidateQueries({ queryKey: queryKeys.myGifts });
    toast({
      title: "Спасибо! Подарок отправлен",
      description: "Оплата подтверждена — подарок уже участвует в жеребьёвке.",
      tone: "success",
    });
  }, [succeeded, queryClient]);

  const retry = () => {
    setTimedOut(false);
    setStartedAt(Date.now());
    void statusQuery.refetch();
  };

  if (!paymentId) {
    return (
      <div className="space-y-3">
        <p role="alert" className="rounded-2xl border border-danger/30 bg-danger/10 px-4 py-3 text-sm text-danger">
          Не указан номер платежа. Вернитесь на главную и попробуйте оформить донат ещё раз.
        </p>
        <Button asChild>
          <Link href="/">На главную</Link>
        </Button>
      </div>
    );
  }

  if (succeeded) {
    return (
      <div className="space-y-4">
        <p role="status" className="rounded-2xl border border-gold/30 bg-gold/10 px-4 py-3 text-sm leading-relaxed text-ink">
          <span className="block font-bold text-gold">Оплата прошла успешно</span>
          Спасибо! Подарок уже участвует в жеребьёвке, а история обновится в личном кабинете.
        </p>
        <div className="flex flex-wrap gap-2">
          <Button asChild>
            <Link href="/me">Личный кабинет</Link>
          </Button>
          <Button variant="secondary" asChild>
            <Link href="/">На главную</Link>
          </Button>
        </div>
      </div>
    );
  }

  if (status === "failed" || status === "expired") {
    return (
      <div className="space-y-4">
        <p role="alert" className="rounded-2xl border border-danger/30 bg-danger/10 px-4 py-3 text-sm leading-relaxed text-danger">
          <span className="block font-bold">Оплата не прошла</span>
          {status === "expired"
            ? "Срок оплаты истёк. Вернитесь на главную и попробуйте ещё раз."
            : "Платёж отклонён. Вернитесь на главную и попробуйте ещё раз."}
        </p>
        <Button asChild>
          <Link href="/">На главную</Link>
        </Button>
      </div>
    );
  }

  if (statusQuery.isError) {
    return (
      <div className="space-y-4">
        <p role="alert" className="rounded-2xl border border-danger/30 bg-danger/10 px-4 py-3 text-sm leading-relaxed text-danger">
          <span className="block font-bold">Не удалось проверить статус платежа</span>
          {getErrorMessage(statusQuery.error, "Сервер не ответил. Проверьте подключение и попробуйте ещё раз.")}
        </p>
        <div className="flex flex-wrap gap-2">
          <Button onClick={retry}>Проверить ещё раз</Button>
          <Button variant="secondary" asChild>
            <Link href="/">На главную</Link>
          </Button>
        </div>
      </div>
    );
  }

  if (timedOut) {
    return (
      <div className="space-y-4">
        <p role="status" className="rounded-2xl border border-line-strong bg-white/5 px-4 py-3 text-sm leading-relaxed text-muted">
          <span className="block font-bold text-ink">Не дождались подтверждения оплаты</span>
          Проверим позже: если платёж уже прошёл, донат появится в личном кабинете после подтверждения.
        </p>
        <div className="flex flex-wrap gap-2">
          <Button onClick={retry}>Проверить ещё раз</Button>
          <Button variant="secondary" asChild>
            <Link href="/">На главную</Link>
          </Button>
        </div>
      </div>
    );
  }

  if (statusQuery.isPending) {
    return (
      <div className="space-y-3" role="status">
        <p className="text-sm text-muted">Проверяем статус платежа…</p>
        <Skeleton className="h-12 rounded-2xl" />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <p role="status" className="rounded-2xl border border-line-strong bg-white/5 px-4 py-3 text-sm leading-relaxed text-muted">
        <span className="block font-bold text-ink">Ожидаем подтверждение оплаты…</span>
        Обычно это занимает несколько секунд. Страницу можно закрыть — платёж подтвердится сам.
      </p>
      <Button variant="secondary" asChild>
        <Link href="/">На главную</Link>
      </Button>
    </div>
  );
}
