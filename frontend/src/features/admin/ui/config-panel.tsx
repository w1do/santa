"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";

import { fetchAdminConfig, updateAdminConfig } from "@/features/admin/api/admin";
import { getErrorMessage } from "@/shared/api/client";
import { queryKeys } from "@/shared/api/query-keys";
import { dateTimeLocalToIso, isoToDateTimeLocalValue, toDateTimeLocalValue } from "@/shared/lib/dates";
import { minorToRubles } from "@/shared/lib/format";
import { toast } from "@/shared/lib/notify";
import { Button } from "@/shared/ui/button";
import { ErrorState } from "@/shared/ui/error-state";
import { Input } from "@/shared/ui/input";
import { Label } from "@/shared/ui/label";
import { Skeleton } from "@/shared/ui/skeleton";

type DateField = "donations_start" | "deadline" | "reveal_at" | "draw_at";

const dateFields: { name: DateField; label: string; hint: string }[] = [
  { name: "donations_start", label: "Старт приёма донатов", hint: "Когда открывается приём подарков." },
  { name: "deadline", label: "Дедлайн", hint: "Последний момент приёма донатов и фиксации топ-10." },
  { name: "reveal_at", label: "Раскрытие имён", hint: "Имена дарителей становятся видимыми." },
  { name: "draw_at", label: "Розыгрыш", hint: "Распределение призового фонда." },
];

export function ConfigPanel() {
  const queryClient = useQueryClient();
  const formRef = useRef<HTMLFormElement>(null);
  const [formError, setFormError] = useState<string | null>(null);

  const config = useQuery({ queryKey: queryKeys.adminConfig, queryFn: fetchAdminConfig });

  const save = useMutation({
    mutationFn: updateAdminConfig,
    onSuccess: (saved) => {
      queryClient.setQueryData(queryKeys.adminConfig, saved);
      queryClient.invalidateQueries({ queryKey: queryKeys.stats });
      toast({ title: "Конфигурация сохранена", description: "Новые даты и лимиты уже применяются в игре.", tone: "success" });
    },
    onError: (error) => {
      toast({ title: "Не удалось сохранить конфигурацию", description: getErrorMessage(error), tone: "error" });
    },
  });

  if (config.isPending) {
    return <Skeleton className="h-[420px] rounded-3xl" />;
  }

  if (config.isError) {
    return (
      <ErrorState
        title="Не удалось загрузить конфигурацию"
        message={getErrorMessage(config.error)}
        action={
          <button
            type="button"
            onClick={() => config.refetch()}
            className="rounded-full border border-gold/50 px-4 py-1.5 text-xs font-semibold text-gold transition hover:bg-gold/10"
          >
            Повторить
          </button>
        }
      />
    );
  }

  const current = config.data;

  const setNow = (name: DateField) => {
    const element = formRef.current?.elements.namedItem(name);

    if (element instanceof HTMLInputElement) {
      element.value = toDateTimeLocalValue(new Date());
    }
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    const formData = new FormData(event.currentTarget);
    const dates: Partial<Record<DateField, string>> = {};

    for (const field of dateFields) {
      const iso = dateTimeLocalToIso(String(formData.get(field.name) ?? ""));

      if (!iso) {
        setFormError(`Заполните поле «${field.label}»`);
        return;
      }

      dates[field.name] = iso;
    }

    const share = Number(formData.get("prize_fund_share"));

    if (!Number.isFinite(share) || share < 0 || share > 1) {
      setFormError("Доля призового фонда должна быть числом от 0 до 1");
      return;
    }

    const goal = Number(formData.get("goal_minor"));

    if (!Number.isFinite(goal) || goal <= 0) {
      setFormError("Цель сбора должна быть больше нуля");
      return;
    }

    const minDonation = Number(formData.get("min_donation_minor"));

    if (!Number.isFinite(minDonation) || minDonation <= 0) {
      setFormError("Минимальный донат должен быть больше нуля");
      return;
    }

    const { donations_start, deadline, reveal_at, draw_at } = dates;

    if (!donations_start || !deadline || !reveal_at || !draw_at) {
      setFormError("Заполните все даты");
      return;
    }

    if (Date.parse(deadline) <= Date.parse(donations_start)) {
      setFormError("Дедлайн должен быть позже старта приёма донатов");
      return;
    }

    if (Date.parse(draw_at) < Date.parse(reveal_at)) {
      setFormError("Розыгрыш не может начаться раньше раскрытия имён");
      return;
    }

    setFormError(null);
    save.mutate({
      donations_start,
      deadline,
      reveal_at,
      draw_at,
      prize_fund_share: share,
      goal_minor: Math.round(goal * 100),
      min_donation_minor: Math.round(minDonation * 100),
    });
  };

  return (
    <section className="glass rounded-3xl p-4 md:p-6" aria-labelledby="admin-config-title">
      <h2 id="admin-config-title" className="text-base font-bold text-ink">
        Конфигурация игры
      </h2>
      <p className="mt-0.5 text-xs text-faint">
        Даты хранятся в UTC, в поле показываются в вашем локальном времени. Кнопка «Сейчас» подставляет текущий момент — удобно для
        демо-прогона.
      </p>

      <form ref={formRef} onSubmit={handleSubmit} noValidate className="mt-5 space-y-5">
        <div className="grid gap-4 md:grid-cols-2">
          {dateFields.map((field) => (
            <div key={field.name} className="space-y-1.5">
              <Label htmlFor={`config-${field.name}`}>{field.label}</Label>
              <div className="flex items-center gap-2">
                <Input
                  id={`config-${field.name}`}
                  name={field.name}
                  type="datetime-local"
                  step={60}
                  defaultValue={isoToDateTimeLocalValue(current[field.name])}
                  className="h-11 min-w-0 flex-1 pr-2 [color-scheme:dark]"
                />
                <button
                  type="button"
                  onClick={() => setNow(field.name)}
                  title="Подставить текущее время"
                  className="h-11 shrink-0 cursor-pointer rounded-full border border-gold/40 px-4 text-xs font-semibold text-gold transition hover:bg-gold/10"
                >
                  Сейчас
                </button>
              </div>
              <p className="text-[11px] text-faint">{field.hint}</p>
            </div>
          ))}
        </div>

        <div className="grid gap-4 md:grid-cols-3">
          <div className="space-y-1.5">
            <Label htmlFor="config-share">Доля призового фонда</Label>
            <Input
              id="config-share"
              name="prize_fund_share"
              type="number"
              min={0}
              max={1}
              step={0.01}
              defaultValue={current.prize_fund_share}
              className="h-11"
            />
            <p className="text-[11px] text-faint">От 0 до 1: 0.3 — это 30% от собранного.</p>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="config-goal">Цель сбора, ₽</Label>
            <Input
              id="config-goal"
              name="goal_minor"
              type="number"
              min={1}
              step={100}
              defaultValue={minorToRubles(current.goal_minor)}
              className="h-11"
            />
            <p className="text-[11px] text-faint">Показывается на главной в шкале сбора.</p>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="config-min">Минимальный донат, ₽</Label>
            <Input
              id="config-min"
              name="min_donation_minor"
              type="number"
              min={1}
              step={1}
              defaultValue={minorToRubles(current.min_donation_minor)}
              className="h-11"
            />
            <p className="text-[11px] text-faint">Меньшую сумму форма не пропустит.</p>
          </div>
        </div>

        {formError || save.isError ? (
          <p role="alert" className="rounded-2xl border border-danger/30 bg-danger/10 px-4 py-3 text-xs text-danger">
            {formError ?? getErrorMessage(save.error)}
          </p>
        ) : null}

        <div className="flex flex-wrap items-center justify-end gap-2">
          <Button
            variant="ghost"
            onClick={() => {
              formRef.current?.reset();
              setFormError(null);
              save.reset();
            }}
            disabled={save.isPending}
          >
            Сбросить изменения
          </Button>
          <Button type="submit" disabled={save.isPending}>
            {save.isPending ? "Сохраняем…" : "Сохранить конфигурацию"}
          </Button>
        </div>
      </form>
    </section>
  );
}
