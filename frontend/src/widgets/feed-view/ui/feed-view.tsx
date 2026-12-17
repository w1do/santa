"use client";

import { useFeedInfinite } from "@/entities/feed/model/use-feed";
import type { FeedPage } from "@/entities/feed/model/types";
import { FeedItemCard } from "@/entities/feed/ui/feed-item-card";
import { getErrorMessage } from "@/shared/api/client";
import { EmptyState } from "@/shared/ui/empty-state";
import { ErrorState } from "@/shared/ui/error-state";
import { GiftIcon } from "@/shared/ui/icons";
import { Skeleton } from "@/shared/ui/skeleton";

const FEED_LIMIT = 20;

function FeedSkeleton() {
  return (
    <div className="space-y-3" aria-hidden="true">
      <Skeleton className="h-28 rounded-3xl" />
      <Skeleton className="h-28 rounded-3xl" />
      <Skeleton className="h-28 rounded-3xl" />
    </div>
  );
}

export function FeedView({ initialPage }: { initialPage: FeedPage | null }) {
  const query = useFeedInfinite(FEED_LIMIT, initialPage);
  const items = query.data?.pages.flatMap((page) => page.items) ?? [];
  const loadMoreError = query.error;
  const loadNextPage = () => query.fetchNextPage();

  return (
    <div className="space-y-4">
      <p className="max-w-2xl text-sm leading-relaxed text-muted">
        Каждый подарок — повод для улыбки. Здесь видно, кто и сколько дарит, но получатель остаётся тайной до розыгрыша.
      </p>

      {query.isPending ? (
        <FeedSkeleton />
      ) : query.isError ? (
        <ErrorState
          title="Не удалось загрузить ленту"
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
          icon={<GiftIcon />}
          title="Подарков пока нет"
          description="Сделайте первый подарок — и он сразу появится в ленте."
          className="py-14"
        />
      ) : (
        <>
          <ul className="space-y-3">
            {items.map((item) => (
              <li key={item.id}>
                <FeedItemCard item={item} />
              </li>
            ))}
          </ul>
          {query.isFetchNextPageError ? (
            <ErrorState
              title="Не удалось загрузить ещё подарки"
              message={getErrorMessage(loadMoreError)}
              action={
                <button
                  type="button"
                  onClick={loadNextPage}
                  className="rounded-full border border-gold/50 px-4 py-1.5 text-xs font-semibold text-gold transition hover:bg-gold/10"
                >
                  Повторить
                </button>
              }
            />
          ) : null}
          {query.hasNextPage ? (
            <div className="flex justify-center">
              <button
                type="button"
                onClick={() => query.fetchNextPage()}
                disabled={query.isFetchingNextPage}
                className="inline-flex h-11 cursor-pointer items-center rounded-full border border-line-strong px-6 text-sm font-semibold text-ink transition hover:bg-white/5 disabled:cursor-progress disabled:opacity-50"
              >
                {query.isFetchingNextPage ? "Загружаем…" : "Загрузить ещё"}
              </button>
            </div>
          ) : (
            <p className="text-center text-xs text-faint">Это все подарки</p>
          )}
        </>
      )}
    </div>
  );
}
