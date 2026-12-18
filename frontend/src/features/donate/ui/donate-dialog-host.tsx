"use client";

import { useMutation } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState, type FormEvent } from "react";

import {
  createIdempotencyKey,
  submitDonation,
  type DonationStart,
} from "@/features/donate/api/donations";
import {
  OPEN_DONATE_EVENT,
  takePendingDonate,
  type DonateDialogDetail,
} from "@/features/donate/model/donate-dialog-event";
import { useStats } from "@/entities/stats/model/use-stats";
import { ApiError, getErrorMessage } from "@/shared/api/client";
import { parseRublesToMinor } from "@/shared/lib/amount";
import { formatMoney } from "@/shared/lib/format";
import { cn } from "@/shared/lib/utils";
import { Button } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";
import { Label } from "@/shared/ui/label";
import { Modal } from "@/shared/ui/modal";
import { Textarea } from "@/shared/ui/textarea";

const MESSAGE_LIMIT = 500;
const DONATION_NOMINALS_MINOR = [10_000, 50_000, 100_000] as const;

interface DonationVariables {
  amountMinor: number;
  message: string;
}

export function DonateDialogHost() {
  const { data: stats } = useStats();
  const minMinor = stats?.min_donation_minor ?? 10_000;
  const [open, setOpen] = useState(false);
  const [amountInput, setAmountInput] = useState("");
  const [message, setMessage] = useState("");
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [redirecting, setRedirecting] = useState(false);
  const attemptRef = useRef<{ key: string; amountMinor: number; message: string } | null>(null);
  const amountErrorId = useId();
  const messageHintId = useId();

  const payment = useMutation<DonationStart, Error, DonationVariables>({
    mutationFn: (variables) => {
      let attempt = attemptRef.current;

      if (
        !attempt ||
        attempt.amountMinor !== variables.amountMinor ||
        attempt.message !== variables.message
      ) {
        attempt = {
          key: createIdempotencyKey(),
          amountMinor: variables.amountMinor,
          message: variables.message,
        };
        attemptRef.current = attempt;
      }

      return submitDonation(variables, attempt.key);
    },
    onSuccess: ({ redirectUrl }) => {
      attemptRef.current = null;
      setRedirecting(true);
      window.location.assign(redirectUrl);
    },
    onError: (error) => {
      if (
        error instanceof ApiError &&
        error.status >= 400 &&
        error.status < 500 &&
        error.code !== "idempotency_in_progress"
      ) {
        attemptRef.current = null;
      }
    },
  });

  useEffect(() => {
    const applyDetail = (detail: DonateDialogDetail) => {
      setFieldError(null);
      setRedirecting(false);
      attemptRef.current = null;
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
    setFieldError(null);
    setRedirecting(false);
    attemptRef.current = null;
    setOpen(false);
  };

  const pending = payment.isPending || redirecting;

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
    <Modal open={open} onClose={closeDialog} title="Внести донат">
      <form onSubmit={handleSubmit} noValidate aria-label="Форма доната">
        <p className="text-sm leading-relaxed text-muted">
          Подарок отправится случайному участнику. Получатель откроется после розыгрыша.
        </p>
        <div className="mt-4 space-y-4">
          <div className="space-y-1.5">
            <span className="text-xs font-semibold text-muted">Номинал</span>
            <div className="grid grid-cols-3 gap-1 rounded-full border border-line bg-black/25 p-1" role="group" aria-label="Номиналы доната">
              {DONATION_NOMINALS_MINOR.map((minor) => {
                const active = parseRublesToMinor(amountInput) === minor;

                return (
                  <button
                    key={minor}
                    type="button"
                    aria-pressed={active}
                    onClick={() => {
                      setAmountInput(String(minor / 100));
                      setFieldError(null);
                    }}
                    className={cn(
                      "h-9 cursor-pointer rounded-full text-xs font-semibold transition",
                      active ? "bg-gold text-[#2b1b08]" : "text-muted hover:text-ink",
                    )}
                  >
                    {formatMoney(minor)}
                  </button>
                );
              })}
            </div>
          </div>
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
          <Button variant="ghost" disabled={pending} onClick={closeDialog}>
            Отмена
          </Button>
          <Button type="submit" disabled={pending}>
            {payment.isPending ? "Создаём платёж…" : redirecting ? "Перенаправляем на оплату…" : "Продолжить"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
