"use client";

import { useInfiniteQuery } from "@tanstack/react-query";

import { fetchAdminDonations } from "@/features/admin/api/admin";
import { getErrorMessage } from "@/shared/api/client";
import { queryKeys } from "@/shared/api/query-keys";
import { formatGiftStatus, formatInteger, formatMoney } from "@/shared/lib/format";
import { Badge } from "@/shared/ui/badge";
import { EmptyState } from "@/shared/ui/empty-state";
import { ErrorState } from "@/shared/ui/error-state";
import { CoinsIcon } from "@/shared/ui/icons";
import { LocalDateTime } from "@/shared/ui/local-date-time";
import { Skeleton } from "@/shared/ui/skeleton";

export function DonationsPanel() {
  const donations = useInfiniteQuery({
    queryKey: queryKeys.adminDonations,
    queryFn: ({ pageParam }) => fetchAdminDonations(pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined,
  });
  const items = donations.data?.pages.flatMap((page) => page.items) ?? [];

  return (
    <section className="glass rounded-3xl p-4 md:p-6" aria-labelledby="admin-donations-title">
      <h2 id="admin-donations-title" className="text-base font-bold text-ink">
        Донаты
      </h2>
      <p className="mt-0.5 text-xs text-faint">Все поступления по порядку: сумма, сообщение, статус подарка.</p>

      <div className="mt-4">
        {donations.isPending ? (
          <div className="space-y-2" aria-hidden="true">
            <Skeleton className="h-12 rounded-2xl" />
            <Skeleton className="h-12 rounded-2xl" />
            <Skeleton className="h-12 rounded-2xl" />
          </div>
        ) : donations.isError ? (
          <ErrorState
            title="Не удалось загрузить донаты"
            message={getErrorMessage(donations.error)}
            action={
              <button
                type="button"
                onClick={() => donations.refetch()}
                className="rounded-full border border-gold/50 px-4 py-1.5 text-xs font-semibold text-gold transition hover:bg-gold/10"
              >
                Повторить
              </button>
            }
          />
        ) : items.length === 0 ? (
          <EmptyState icon={<CoinsIcon />} title="Донатов пока нет" description="Здесь появятся все поступления." />
        ) : (
          <>
            <div className="scroll-thin overflow-x-auto">
              <table className="w-full min-w-[680px] border-collapse text-left text-[13px]">
                <caption className="sr-only">Донаты участников</caption>
                <thead>
                  <tr className="text-[11px] font-semibold text-faint">
                    <th scope="col" className="py-2 pr-4 font-semibold">
                      Дата
                    </th>
                    <th scope="col" className="py-2 pr-4 font-semibold">
                      Участник
                    </th>
                    <th scope="col" className="py-2 pr-4 font-semibold">
                      Сумма
                    </th>
                    <th scope="col" className="py-2 pr-4 font-semibold">
                      Сообщение
                    </th>
                    <th scope="col" className="py-2 pr-4 font-semibold">
                      Очки
                    </th>
                    <th scope="col" className="py-2 font-semibold">
                      Подарок
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((item) => {
                    const donorName = item.user?.nickname ?? item.donor?.nickname ?? item.nickname ?? "—";
                    const giftStatus = item.gift?.status ?? item.status;

                    return (
                      <tr key={item.id} className="border-t border-white/6 align-top">
                        <td className="py-2.5 pr-4 whitespace-nowrap text-muted">
                          <LocalDateTime iso={item.created_at} />
                        </td>
                        <td className="py-2.5 pr-4 font-semibold text-ink">{donorName}</td>
                        <td className="py-2.5 pr-4 font-semibold whitespace-nowrap text-ink tabular-nums">
                          {formatMoney(item.amount_minor)}
                        </td>
                        <td className="max-w-[220px] py-2.5 pr-4 text-muted">
                          <span className="line-clamp-2 break-words" title={item.message ?? undefined}>
                            {item.message || "—"}
                          </span>
                        </td>
                        <td className="py-2.5 pr-4 text-muted tabular-nums">{item.points === undefined ? "—" : formatInteger(item.points)}</td>
                        <td className="py-2.5">
                          {giftStatus ? <Badge>{formatGiftStatus(giftStatus)}</Badge> : <span className="text-muted">—</span>}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {donations.hasNextPage ? (
              <div className="mt-3 flex justify-center">
                <button
                  type="button"
                  onClick={() => donations.fetchNextPage()}
                  disabled={donations.isFetchingNextPage}
                  className="inline-flex h-10 cursor-pointer items-center rounded-full border border-line-strong px-5 text-xs font-semibold text-ink transition hover:bg-white/5 disabled:cursor-progress disabled:opacity-50"
                >
                  {donations.isFetchingNextPage ? "Загружаем…" : "Показать ещё"}
                </button>
              </div>
            ) : null}
          </>
        )}
      </div>
    </section>
  );
}
