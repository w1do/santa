"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useState, type FormEvent } from "react";

import { submitDonation } from "@/features/donate/api/donations";
import {
  OPEN_DONATE_EVENT,
  takePendingDonate,
  type DonateDialogDetail,
} from "@/features/donate/model/donate-dialog-event";
import { useStats } from "@/entities/stats/model/use-stats";
import { fetchMe } from "@/entities/user/api/me";
import { getErrorMessage } from "@/shared/api/client";
import { queryKeys } from "@/shared/api/query-keys";
import { parseRublesToMinor } from "@/shared/lib/amount";
import { formatMoney } from "@/shared/lib/format";
import { toast } from "@/shared/lib/notify";
import { Button } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";
import { Label } from "@/shared/ui/label";
import { Modal } from "@/shared/ui/modal";
import { Textarea } from "@/shared/ui/textarea";

const MESSAGE_LIMIT = 500;
const PAYMENT_POLL_INTERVAL_MS = 2_000;
const PAYMENT_WAIT_TIMEOUT_MS = 120_000;
const PAYMENT_TIMEOUT_MESSAGE =
  "Оплата пока не подтверждена. Если деньги списаны, донат появится в личном кабинете после подтверждения платежа.";

interface DonationVariables {
  amountMinor: number;
  message: string;
}

interface StartedPayment {
  paymentId: string;
  amountMinor: number;
  baselineMinor: number;
}

export function DonateDialogHost() {
  const queryClient = useQueryClient();
  const { data: stats } = useStats();
  const minMinor = stats?.min_donation_minor ?? 10_000;
  const [open, setOpen] = useState(false);
  const [view, setView] = useState<"form" | "waiting">("form");
  const [amountInput, setAmountInput] = useState("");
  const [message, setMessage] = useState("");
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [pending, setPending] = useState<StartedPayment | null>(null);
  const [waitError, setWaitError] = useState<string | null>(null);
  const [retryKey, setRetryKey] = useState(0);
  const amountErrorId = useId();
  const messageHintId = useId();

  const payment = useMutation({
    mutationFn: async ({ amountMinor, message: text }: DonationVariables): Promise<StartedPayment> => {
      const me = await fetchMe();
      const start = await submitDonation({ amountMinor, message: text });

      return {
        paymentId: String(start.payment_id),
        amountMinor,
        baselineMinor: me?.totals.donated_minor ?? 0,
      };
    },
    onSuccess: (result) => {
      setPending(result);
      setWaitError(null);
      setRetryKey(0);
      setView("waiting");
    },
  });

  useEffect(() => {
    if (!pending) {
      return undefined;
    }

    let cancelled = false;
    let timer: number | undefined;
    const deadline = Date.now() + PAYMENT_WAIT_TIMEOUT_MS;

    const check = async () => {
      const me = await fetchMe().catch(() => null);

      if (cancelled) {
        return;
      }

      if (me && me.totals.donated_minor >= pending.baselineMinor + pending.amountMinor) {
        queryClient.invalidateQueries({ queryKey: queryKeys.stats });
        queryClient.invalidateQueries({ queryKey: queryKeys.feedPrefix });
        queryClient.invalidateQueries({ queryKey: queryKeys.leaderboardPrefix });
        queryClient.invalidateQueries({ queryKey: queryKeys.me });
        queryClient.invalidateQueries({ queryKey: queryKeys.myDonations });
        queryClient.invalidateQueries({ queryKey: queryKeys.myGifts });
        toast({
          title: "Спасибо! Подарок отправлен",
          description: "Оплата подтверждена — подарок уже участвует в жеребьёвке",
          tone: "success",
        });
        setPending(null);
        setView("form");
        setOpen(false);
        setAmountInput("");
        setMessage("");
        return;
      }

      if (cancelled) {
        return;
      }

      if (Date.now() >= deadline) {
        setWaitError(PAYMENT_TIMEOUT_MESSAGE);
        return;
      }

      timer = window.setTimeout(check, PAYMENT_POLL_INTERVAL_MS);
    };

    void check();

    return () => {
      cancelled = true;

      if (timer !== undefined) {
        window.clearTimeout(timer);
      }
    };
  }, [pending, retryKey, queryClient]);

  useEffect(() => {
    const applyDetail = (detail: DonateDialogDetail) => {
      setView("form");
      setFieldError(null);
      setWaitError(null);
      setPending(null);
      setMessage("");
      setAmountInput(detail.amountMinor ? String(Math.round(detail.amountMinor / 100)) : "");
      payment.reset();
      setOpen(true);
    };

    const pendingDetail = takePendingDonate();

    if (pendingDetail) {
      applyDetail(pendingDetail);
    }

    const onOpen = (event: Event) => applyDetail((event as CustomEvent<DonateDialogDetail>).detail);

    window.addEventListener(OPEN_DONATE_EVENT, onOpen);

    return () => window.removeEventListener(OPEN_DONATE_EVENT, onOpen);
  }, [payment]);

  const closeDialog = () => {
    payment.reset();
    setPending(null);
    setWaitError(null);
    setOpen(false);
    setView("form");
  };

  const currentAmountMinor = parseRublesToMinor(amountInput) ?? 0;

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    const minor = parseRublesToMinor(amountInput);

    if (minor === null || minor <= 0) {
      setFieldError("Введите сумму числом, например 500");
      return;
    }

    if (minor < minMinor) {
      setFieldError(`Минимальный донат — ${formatMoney(minMinor)}`);
      return;
    }

    if (message.length > MESSAGE_LIMIT) {
      setFieldError(`Сообщение не длиннее ${MESSAGE_LIMIT} символов`);
      return;
    }

    setFieldError(null);
    payment.mutate({ amountMinor: minor, message: message.trim() });
  };

  return (
    <Modal open={open} onClose={closeDialog} title={view === "waiting" ? "Ожидаем подтверждение оплаты" : "Внести донат"}>
      {view === "form" ? (
        <form onSubmit={handleSubmit} noValidate aria-label="Форма доната">
          <p className="text-sm leading-relaxed text-muted">
            Подарок отправится случайному участнику. Получатель откроется после розыгрыша.
          </p>
          <div className="mt-4 space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="donate-amount">Сумма, ₽</Label>
              <div className="relative">
                <Input
                  id="donate-amount"
                  inputMode="decimal"
                  autoComplete="off"
                  value={amountInput}
                  onChange={(event) => setAmountInput(event.target.value)}
                  placeholder={`От ${formatMoney(minMinor)}`}
                  aria-invalid={Boolean(fieldError)}
                  aria-describedby={fieldError ? amountErrorId : undefined}
                  className="h-12 pr-10 text-base"
                />
                <span aria-hidden="true" className="pointer-events-none absolute top-1/2 right-4 -translate-y-1/2 text-base font-bold text-ink">
                  ₽
                </span>
              </div>
              {fieldError ? (
                <p id={amountErrorId} role="alert" className="text-xs text-danger">
                  {fieldError}
                </p>
              ) : null}
            </div>
            <div className="space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <Label htmlFor="donate-message">Сообщение получателю</Label>
                <span id={messageHintId} className="text-[11px] text-faint">
                  {message.length} / {MESSAGE_LIMIT}
                </span>
              </div>
              <Textarea
                id="donate-message"
                rows={3}
                maxLength={MESSAGE_LIMIT}
                value={message}
                onChange={(event) => setMessage(event.target.value)}
                placeholder="Тёплые слова тому, кто получит ваш подарок"
                aria-describedby={messageHintId}
              />
            </div>
          </div>
          {payment.error ? (
            <p role="alert" className="mt-4 rounded-2xl border border-danger/30 bg-danger/10 px-4 py-3 text-sm text-danger">
              {getErrorMessage(payment.error, "Не удалось создать платёж")}
            </p>
          ) : null}
          <div className="mt-5 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <Button variant="ghost" disabled={payment.isPending} onClick={closeDialog}>
              Отмена
            </Button>
            <Button type="submit" disabled={payment.isPending}>
              {payment.isPending ? "Создаём платёж…" : "Продолжить"}
            </Button>
          </div>
        </form>
      ) : (
        <div>
          <p className="text-sm text-muted">К оплате</p>
          <p className="mt-1 text-3xl font-extrabold text-ink">
            {formatMoney(pending?.amountMinor ?? currentAmountMinor)}
          </p>
          {message.trim() ? (
            <p className="mt-3 rounded-2xl border border-white/10 bg-black/20 px-4 py-3 text-sm text-muted">«{message.trim()}»</p>
          ) : null}
          <p className="mt-4 text-xs leading-relaxed text-faint">
            Платёж создан. Подтверждение приходит от платёжного сервиса — обычно это занимает несколько секунд.
          </p>
          {waitError ? (
            <p role="alert" className="mt-3 rounded-2xl border border-danger/30 bg-danger/10 px-4 py-3 text-sm text-danger">
              {waitError}
            </p>
          ) : (
            <p role="status" className="mt-3 text-xs text-muted">
              Ожидаем подтверждение оплаты…
            </p>
          )}
          <div className="mt-5 flex flex-wrap justify-end gap-2">
            <Button variant="ghost" onClick={closeDialog}>
              Закрыть
            </Button>
            {waitError ? (
              <Button
                onClick={() => {
                  setWaitError(null);
                  setRetryKey((value) => value + 1);
                }}
              >
                Проверить ещё раз
              </Button>
            ) : null}
          </div>
        </div>
      )}
    </Modal>
  );
}
