"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { fetchAdminPayouts, freezeResults, runDraw } from "@/features/admin/api/admin";
import { getErrorMessage } from "@/shared/api/client";
import { queryKeys } from "@/shared/api/query-keys";
import { formatMoney } from "@/shared/lib/format";
import { toast } from "@/shared/lib/notify";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { EmptyState } from "@/shared/ui/empty-state";
import { ErrorState } from "@/shared/ui/error-state";
import { TrophyIcon } from "@/shared/ui/icons";
import { LocalDateTime } from "@/shared/ui/local-date-time";
import { Skeleton } from "@/shared/ui/skeleton";

import { ActionDialog } from "./action-dialog";

export function DrawPanel() {
  const queryClient = useQueryClient();
  const [freezeOpen, setFreezeOpen] = useState(false);
  const [drawOpen, setDrawOpen] = useState(false);

  const payouts = useQuery({ queryKey: queryKeys.adminPayouts, queryFn: fetchAdminPayouts });

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: queryKeys.adminPayouts });
    queryClient.invalidateQueries({ queryKey: queryKeys.leaderboardPrefix });
    queryClient.invalidateQueries({ queryKey: queryKeys.stats });
  };

  const freeze = useMutation({
    mutationFn: freezeResults,
    onSuccess: () => {
      toast({ title: "Результаты зафиксированы", description: "Топ-10 больше не изменится от новых донатов.", tone: "success" });
      setFreezeOpen(false);
      refresh();
    },
    onError: (error) => {
      toast({ title: "Не удалось зафиксировать результаты", description: getErrorMessage(error), tone: "error" });
    },
  });

  const draw = useMutation({
    mutationFn: runDraw,
    onSuccess: () => {
      toast({ title: "Розыгрыш проведён", description: "Выплаты созданы в моковом статусе.", tone: "success" });
      setDrawOpen(false);
      refresh();
    },
    onError: (error) => {
      toast({ title: "Не удалось провести розыгрыш", description: getErrorMessage(error), tone: "error" });
    },
  });

  const payoutItems = payouts.data?.items ?? [];

  return (
    <div className="space-y-4">
      <section className="glass rounded-3xl p-4 md:p-6" aria-labelledby="admin-draw-title">
        <h2 id="admin-draw-title" className="text-base font-bold text-ink">
          Фиксация и розыгрыш
        </h2>
        <div className="mt-4 grid gap-3 md:grid-cols-2">
          <div className="rounded-2xl border border-line bg-black/20 p-4">
            <h3 className="text-sm font-bold text-ink">Фиксация результатов</h3>
            <p className="mt-1 text-xs leading-relaxed text-muted">
              Состав топ-10 фиксируется в момент дедлайна. После фиксации новые донаты не меняют лидерборд, но подарки
              продолжают назначаться.
            </p>
            <Button variant="secondary" className="mt-3" onClick={() => setFreezeOpen(true)}>
              Зафиксировать результаты
            </Button>
          </div>
          <div className="rounded-2xl border border-gold/25 bg-gold/5 p-4">
            <h3 className="text-sm font-bold text-ink">Розыгрыш призов</h3>
            <p className="mt-1 text-xs leading-relaxed text-muted">
              Фонд распределяется по схеме 40% / 20% / 10%, остаток 30% делится поровну между 4–10 местами. Повторный
              розыгрыш невозможен.
            </p>
            <Button className="mt-3" onClick={() => setDrawOpen(true)}>
              Провести розыгрыш
            </Button>
          </div>
        </div>
        {draw.isError ? (
          <p role="alert" className="mt-3 rounded-2xl border border-danger/30 bg-danger/10 px-4 py-3 text-xs text-danger">
            {getErrorMessage(draw.error)}
          </p>
        ) : null}
        {freeze.isError ? (
          <p role="alert" className="mt-3 rounded-2xl border border-danger/30 bg-danger/10 px-4 py-3 text-xs text-danger">
            {getErrorMessage(freeze.error)}
          </p>
        ) : null}
      </section>

      <section className="glass rounded-3xl p-4 md:p-6" aria-labelledby="admin-payouts-title">
        <h2 id="admin-payouts-title" className="text-base font-bold text-ink">
          Выплаты
        </h2>
        <p className="mt-0.5 text-xs text-faint">Моковые выплаты победителям: реальные переводы в MVP не выполняются.</p>

        <div className="mt-4">
          {payouts.isPending ? (
            <div className="space-y-2" aria-hidden="true">
              <Skeleton className="h-12 rounded-2xl" />
              <Skeleton className="h-12 rounded-2xl" />
            </div>
          ) : payouts.isError ? (
            <ErrorState
              title="Не удалось загрузить выплаты"
              message={getErrorMessage(payouts.error)}
              action={
                <button
                  type="button"
                  onClick={() => payouts.refetch()}
                  className="rounded-full border border-gold/50 px-4 py-1.5 text-xs font-semibold text-gold transition hover:bg-gold/10"
                >
                  Повторить
                </button>
              }
            />
          ) : payoutItems.length === 0 ? (
            <EmptyState icon={<TrophyIcon />} title="Розыгрыш ещё не проводился" description="После розыгрыша здесь появятся выплаты победителям." />
          ) : (
            <div className="scroll-thin overflow-x-auto">
              <table className="w-full min-w-[520px] border-collapse text-left text-[13px]">
                <caption className="sr-only">Призовые выплаты</caption>
                <thead>
                  <tr className="text-[11px] font-semibold text-faint">
                    <th scope="col" className="py-2 pr-4 font-semibold">
                      Место
                    </th>
                    <th scope="col" className="py-2 pr-4 font-semibold">
                      Участник
                    </th>
                    <th scope="col" className="py-2 pr-4 font-semibold">
                      Сумма
                    </th>
                    <th scope="col" className="py-2 pr-4 font-semibold">
                      Статус
                    </th>
                    <th scope="col" className="py-2 font-semibold">
                      Дата
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {payoutItems.map((payout) => (
                    <tr key={payout.id} className="border-t border-white/6">
                      <td className="py-2.5 pr-4 font-bold text-ink tabular-nums">{payout.place ?? payout.rank ?? "—"}</td>
                      <td className="py-2.5 pr-4 font-semibold text-ink">
                        {payout.user?.nickname ?? payout.nickname ?? "—"}
                      </td>
                      <td className="py-2.5 pr-4 font-semibold whitespace-nowrap text-ink tabular-nums">
                        {payout.amount_minor === undefined ? "—" : formatMoney(payout.amount_minor)}
                      </td>
                      <td className="py-2.5 pr-4">
                        {payout.status ? (
                          <Badge tone={payout.status === "paid" ? "green" : "gold"}>
                            {payout.status === "mock" ? "Моковая выплата" : payout.status}
                          </Badge>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="py-2.5 text-muted whitespace-nowrap">
                        <LocalDateTime iso={payout.created_at} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>

      <ActionDialog
        open={freezeOpen}
        onOpenChange={(open) => {
          setFreezeOpen(open);
          if (!open) {
            freeze.reset();
          }
        }}
        title="Зафиксировать результаты?"
        description="Топ-10 лидерборда будет зафиксирован. Дальнейшие донаты не изменят зафиксированный результат. Действие записывается в журнал."
        confirmLabel="Зафиксировать"
        pending={freeze.isPending}
        onConfirm={() => freeze.mutate()}
      />

      <ActionDialog
        open={drawOpen}
        onOpenChange={(open) => {
          setDrawOpen(open);
          if (!open) {
            draw.reset();
          }
        }}
        title="Провести розыгрыш?"
        description="Призовой фонд будет распределён между победителями, а выплаты — созданы в моковом статусе. Отменить розыгрыш нельзя."
        confirmLabel="Провести розыгрыш"
        tone="danger"
        pending={draw.isPending}
        onConfirm={() => draw.mutate()}
      />
    </div>
  );
}
