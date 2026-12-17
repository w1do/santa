"use client";

import Link from "next/link";

import { useMyDonations } from "@/entities/donation/model/use-my-history";
import { getErrorMessage } from "@/shared/api/client";
import { formatGiftStatus, formatInteger, formatMoney } from "@/shared/lib/format";
import { buttonVariants } from "@/shared/ui/button";
import { Badge } from "@/shared/ui/badge";
import { EmptyState } from "@/shared/ui/empty-state";
import { ErrorState } from "@/shared/ui/error-state";
import { CoinsIcon } from "@/shared/ui/icons";
import { LocalDateTime } from "@/shared/ui/local-date-time";
import { Skeleton } from "@/shared/ui/skeleton";
import { cn } from "@/shared/lib/utils";

function LoadMoreButton({ pending, onClick }: { pending: boolean; onClick: () => void }) {
  return (
    <div className="mt-3 flex justify-center">
      <button
        type="button"
        onClick={onClick}
        disabled={pending}
        className="inline-flex h-10 cursor-pointer items-center rounded-full border border-line-strong px-5 text-xs font-semibold text-ink transition hover:bg-white/5 disabled:cursor-progress disabled:opacity-50"
      >
        {pending ? "Загружаем…" : "Показать ещё"}
      </button>
    </div>
  );
}

export function DonationsTable() {
  const query = useMyDonations();
  const items = query.data?.pages.flatMap((page) => page.items) ?? [];
  const loadMoreError = query.error;

  return (
    <section className="glass rounded-3xl p-5 md:p-6" aria-labelledby="my-donations-title">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="my-donations-title" className="text-base font-bold text-ink">
          Мои донаты
        </h2>
        <Link href="/" className={cn(buttonVariants({ variant: "outline", size: "sm" }), "h-9")}>
          Внести донат
        </Link>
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
          title="Не удалось загрузить донаты"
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
          icon={<CoinsIcon />}
          title="Донатов пока нет"
          description="Первый подарок появится здесь сразу после оплаты."
        />
      ) : (
        <>
          <div className="scroll-thin mt-3 overflow-x-auto">
            <table className="w-full min-w-[540px] border-collapse text-left text-[13px]">
              <caption className="sr-only">История моих донатов</caption>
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
                  <th scope="col" className="py-2 pr-4 font-semibold">
                    Очки
                  </th>
                  <th scope="col" className="py-2 font-semibold">
                    Подарок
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
                    <td className="max-w-[200px] py-2.5 pr-4 text-muted">
                      <span className="line-clamp-2 break-words" title={item.message ?? undefined}>
                        {item.message || "—"}
                      </span>
                    </td>
                    <td className="py-2.5 pr-4 text-muted tabular-nums">{formatInteger(item.points)}</td>
                    <td className="py-2.5">
                      {item.gift ? (
                        <Badge tone={item.gift.status === "assigned" || item.gift.status === "delivered" ? "green" : "neutral"}>
                          {formatGiftStatus(item.gift.status)}
                        </Badge>
                      ) : (
                        <span className="text-muted">—</span>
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
          {query.hasNextPage ? <LoadMoreButton pending={query.isFetchingNextPage} onClick={() => query.fetchNextPage()} /> : null}
        </>
      )}
    </section>
  );
}
