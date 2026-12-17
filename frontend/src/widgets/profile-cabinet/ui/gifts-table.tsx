"use client";

import { useMyGifts } from "@/entities/donation/model/use-my-history";
import { getErrorMessage } from "@/shared/api/client";
import { formatMoney } from "@/shared/lib/format";
import { Badge } from "@/shared/ui/badge";
import { EmptyState } from "@/shared/ui/empty-state";
import { ErrorState } from "@/shared/ui/error-state";
import { HeartIcon } from "@/shared/ui/icons";
import { LocalDateTime } from "@/shared/ui/local-date-time";
import { Skeleton } from "@/shared/ui/skeleton";

export function GiftsTable() {
  const query = useMyGifts();
  const items = query.data?.pages.flatMap((page) => page.items) ?? [];
  const loadMoreError = query.error;

  return (
    <section className="glass rounded-3xl p-5 md:p-6" aria-labelledby="my-gifts-title">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="my-gifts-title" className="text-base font-bold text-ink">
          Мои подарки
        </h2>
        <span className="text-[11px] text-faint">Имена дарителей откроются после розыгрыша</span>
      </div>

      {query.isPending ? (
        <div className="mt-4 space-y-2.5" aria-hidden="true">
          <Skeleton className="h-8" />
          <Skeleton className="h-8" />
          <Skeleton className="h-8" />
        </div>
      ) : query.isError ? (
        <ErrorState
          className="mt-4"
          title="Не удалось загрузить подарки"
          message={getErrorMessage(query.error)}
          action={
            <button
              type="button"
              onClick={() => query.refetch()}
              className="rounded-full border border-gold/50 px-4 py-1.5 text-xs font-semibold text-gold transition hover:bg-gold/10"
            >
              Повторить
            </button>
          }
        />
      ) : items.length === 0 ? (
        <EmptyState
          className="mt-4"
          icon={<HeartIcon />}
          title="Подарков пока нет"
          description="Когда кто-то из участников отправит вам подарок, он появится здесь."
        />
      ) : (
        <>
          <div className="scroll-thin mt-3 overflow-x-auto">
            <table className="w-full min-w-[520px] border-collapse text-left text-[13px]">
              <caption className="sr-only">Подарки, полученные мной</caption>
              <thead>
                <tr className="text-[11px] font-semibold text-faint">
                  <th scope="col" className="py-2 pr-4 font-semibold">
                    Дата
                  </th>
                  <th scope="col" className="py-2 pr-4 font-semibold">
                    Сумма
                  </th>
                  <th scope="col" className="py-2 pr-4 font-semibold">
                    Сообщение
                  </th>
                  <th scope="col" className="py-2 font-semibold">
                    От кого
                  </th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.id} className="border-t border-white/6 align-top">
                    <td className="py-2.5 pr-4 whitespace-nowrap text-muted">
                      <LocalDateTime iso={item.created_at} />
                    </td>
                    <td className="py-2.5 pr-4 font-semibold text-ink whitespace-nowrap tabular-nums">
                      {formatMoney(item.amount_minor)}
                    </td>
                    <td className="max-w-[220px] py-2.5 pr-4 text-muted">
                      <span className="line-clamp-2 break-words" title={item.message ?? undefined}>
                        {item.message || "—"}
                      </span>
                    </td>
                    <td className="py-2.5">
                      {item.donor ? (
                        <span className="font-semibold text-ink">{item.donor.nickname}</span>
                      ) : (
                        <Badge>Тайный Санта</Badge>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {query.isFetchNextPageError ? (
            <p role="alert" className="mt-3 text-xs text-danger">
              {getErrorMessage(loadMoreError, "Не удалось загрузить следующую страницу")}
            </p>
          ) : null}
          {query.hasNextPage ? (
            <div className="mt-3 flex justify-center">
              <button
                type="button"
                onClick={() => query.fetchNextPage()}
                disabled={query.isFetchingNextPage}
                className="inline-flex h-10 cursor-pointer items-center rounded-full border border-line-strong px-5 text-xs font-semibold text-ink transition hover:bg-white/5 disabled:cursor-progress disabled:opacity-50"
              >
                {query.isFetchingNextPage ? "Загружаем…" : "Показать ещё"}
              </button>
            </div>
          ) : null}
        </>
      )}
    </section>
  );
}
