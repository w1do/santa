"use client";

import { useInfiniteQuery } from "@tanstack/react-query";

import { describeAdminActor, describeAuditDetails, fetchAdminAudit } from "@/features/admin/api/admin";
import { getErrorMessage } from "@/shared/api/client";
import { queryKeys } from "@/shared/api/query-keys";
import { EmptyState } from "@/shared/ui/empty-state";
import { ErrorState } from "@/shared/ui/error-state";
import { FeedIcon } from "@/shared/ui/icons";
import { LocalDateTime } from "@/shared/ui/local-date-time";
import { Skeleton } from "@/shared/ui/skeleton";

export function AuditPanel() {
  const audit = useInfiniteQuery({
    queryKey: queryKeys.adminAudit,
    queryFn: ({ pageParam }) => fetchAdminAudit(pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined,
  });
  const items = audit.data?.pages.flatMap((page) => page.items) ?? [];

  return (
    <section className="glass rounded-3xl p-4 md:p-6" aria-labelledby="admin-audit-title">
      <h2 id="admin-audit-title" className="text-base font-bold text-ink">
        Аудит
      </h2>
      <p className="mt-0.5 text-xs text-faint">Журнал действий администраторов и агентов: новые записи сверху.</p>

      <div className="mt-4">
        {audit.isPending ? (
          <div className="space-y-2" aria-hidden="true">
            <Skeleton className="h-12 rounded-2xl" />
            <Skeleton className="h-12 rounded-2xl" />
            <Skeleton className="h-12 rounded-2xl" />
          </div>
        ) : audit.isError ? (
          <ErrorState
            title="Не удалось загрузить журнал"
            message={getErrorMessage(audit.error)}
            action={
              <button
                type="button"
                onClick={() => audit.refetch()}
                className="rounded-full border border-gold/50 px-4 py-1.5 text-xs font-semibold text-gold transition hover:bg-gold/10"
              >
                Повторить
              </button>
            }
          />
        ) : items.length === 0 ? (
          <EmptyState icon={<FeedIcon />} title="Журнал пуст" description="Действия администраторов появятся здесь." />
        ) : (
          <>
            <div className="scroll-thin overflow-x-auto">
              <table className="w-full min-w-[600px] border-collapse text-left text-[13px]">
                <caption className="sr-only">Журнал действий</caption>
                <thead>
                  <tr className="text-[11px] font-semibold text-faint">
                    <th scope="col" className="py-2 pr-4 font-semibold">
                      Время
                    </th>
                    <th scope="col" className="py-2 pr-4 font-semibold">
                      Кто
                    </th>
                    <th scope="col" className="py-2 pr-4 font-semibold">
                      Действие
                    </th>
                    <th scope="col" className="py-2 font-semibold">
                      Детали
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((entry) => {
                    const details = describeAuditDetails(entry.details, entry.payload);

                    return (
                      <tr key={entry.id} className="border-t border-white/6 align-top">
                        <td className="py-2.5 pr-4 whitespace-nowrap text-muted">
                          <LocalDateTime iso={entry.created_at} />
                        </td>
                        <td className="py-2.5 pr-4 font-semibold text-ink">{describeAdminActor(entry)}</td>
                        <td className="py-2.5 pr-4 text-ink">{entry.action ?? entry.event ?? "—"}</td>
                        <td className="max-w-[320px] py-2.5 text-muted">
                          <span className="line-clamp-2 break-all" title={details}>
                            {details}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {audit.hasNextPage ? (
              <div className="mt-3 flex justify-center">
                <button
                  type="button"
                  onClick={() => audit.fetchNextPage()}
                  disabled={audit.isFetchingNextPage}
                  className="inline-flex h-10 cursor-pointer items-center rounded-full border border-line-strong px-5 text-xs font-semibold text-ink transition hover:bg-white/5 disabled:cursor-progress disabled:opacity-50"
                >
                  {audit.isFetchingNextPage ? "Загружаем…" : "Показать ещё"}
                </button>
              </div>
            ) : null}
          </>
        )}
      </div>
    </section>
  );
}
