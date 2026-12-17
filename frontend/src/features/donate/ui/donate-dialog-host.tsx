"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useState, type FormEvent } from "react";

import { confirmPayment, submitDonation, type ConfirmPaymentResult, type DonationOutcome } from "@/features/donate/api/donations";
import {
  OPEN_DONATE_EVENT,
  takePendingDonate,
  type DonateDialogDetail,
} from "@/features/donate/model/donate-dialog-event";
import { useStats } from "@/entities/stats/model/use-stats";
import { getErrorMessage } from "@/shared/api/client";
import { queryKeys } from "@/shared/api/query-keys";
import { parseRublesToMinor } from "@/shared/lib/amount";
import { formatMoney } from "@/shared/lib/format";
import { announceLevelUp } from "@/shared/lib/level-up";
import { toast } from "@/shared/lib/notify";
import { Button } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";
import { Label } from "@/shared/ui/label";
import { Modal } from "@/shared/ui/modal";
import { Textarea } from "@/shared/ui/textarea";

const MESSAGE_LIMIT = 500;

interface PaymentVariables {
  outcome: DonationOutcome;
  amountMinor: number;
  message: string;
}

export function DonateDialogHost() {
  const queryClient = useQueryClient();
  const { data: stats } = useStats();
  const minMinor = stats?.min_donation_minor ?? 10_000;
  const [open, setOpen] = useState(false);
  const [view, setView] = useState<"form" | "checkout">("form");
  const [amountInput, setAmountInput] = useState("");
  const [message, setMessage] = useState("");
  const [fieldError, setFieldError] = useState<string | null>(null);
  const amountErrorId = useId();
  const messageHintId = useId();

  const payment = useMutation({
    mutationFn: async ({ outcome, amountMinor, message: text }: PaymentVariables): Promise<ConfirmPaymentResult> => {
      const start = await submitDonation({ amountMinor, message: text, outcome });

      return confirmPayment(start.payment_id);
    },
    onSuccess: (result) => {
      if (result.atmosphere.level_up) {
        announceLevelUp({ level: result.atmosphere.level, name: `Уровень ${result.atmosphere.level}` });
      }

      queryClient.invalidateQueries({ queryKey: queryKeys.stats });
      queryClient.invalidateQueries({ queryKey: queryKeys.feedPrefix });
      queryClient.invalidateQueries({ queryKey: queryKeys.leaderboardPrefix });
      queryClient.invalidateQueries({ queryKey: queryKeys.me });
      toast({
        title: "Спасибо! Подарок отправлен",
        description:
          result.atmosphere.points_added > 0
            ? `Атмосфера получила +${result.atmosphere.points_added.toLocaleString("ru-RU", { maximumFractionDigits: 1 })} очков`
            : "Донат принят, подарок уже участвует в жеребьёвке",
        tone: "success",
      });
      setOpen(false);
      setView("form");
    },
  });

  useEffect(() => {
    const applyDetail = (detail: DonateDialogDetail) => {
      setView("form");
      setFieldError(null);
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
    payment.reset();
    setView("checkout");
  };

  const pay = (outcome: DonationOutcome) => {
    payment.mutate({ outcome, amountMinor: currentAmountMinor, message: message.trim() });
  };

  return (
    <Modal open={open} onClose={closeDialog} title={view === "checkout" ? "Тестовая оплата" : "Внести донат"}>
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
          <div className="mt-5 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <Button variant="ghost" onClick={closeDialog}>
              Отмена
            </Button>
            <Button type="submit">Продолжить</Button>
          </div>
        </form>
      ) : (
        <div>
          <p className="text-sm text-muted">К оплате</p>
          <p className="mt-1 text-3xl font-extrabold text-ink">{formatMoney(currentAmountMinor)}</p>
          {message.trim() ? (
            <p className="mt-3 rounded-2xl border border-white/10 bg-black/20 px-4 py-3 text-sm text-muted">«{message.trim()}»</p>
          ) : null}
          <p className="mt-4 text-xs leading-relaxed text-faint">
            Это тестовая оплата: деньги не списываются. «Оплатить» подтвердит подарок, «Отклонить» покажет отказ платежа.
          </p>
          {payment.error ? (
            <p role="alert" className="mt-3 rounded-2xl border border-danger/30 bg-danger/10 px-4 py-3 text-sm text-danger">
              {getErrorMessage(payment.error, "Не удалось провести платёж")}
            </p>
          ) : null}
          {payment.isPending ? (
            <p role="status" className="mt-3 text-xs text-muted">
              Проводим платёж…
            </p>
          ) : null}
          <div className="mt-5 flex flex-wrap justify-end gap-2">
            <Button
              variant="ghost"
              disabled={payment.isPending}
              onClick={() => {
                payment.reset();
                setView("form");
              }}
            >
              Назад
            </Button>
            <Button variant="secondary" disabled={payment.isPending} onClick={() => pay("fail")}>
              Отклонить
            </Button>
            <Button disabled={payment.isPending} onClick={() => pay("success")}>
              Оплатить
            </Button>
          </div>
        </div>
      )}
    </Modal>
  );
}
