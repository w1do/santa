"use client";

import { useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { blockUser, fetchAdminUsers, unblockUser, type AdminUser } from "@/features/admin/api/admin";
import { getErrorMessage } from "@/shared/api/client";
import { queryKeys } from "@/shared/api/query-keys";
import { formatPublicId } from "@/shared/lib/format";
import { toast } from "@/shared/lib/notify";
import { Avatar } from "@/entities/user/ui/avatar";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { EmptyState } from "@/shared/ui/empty-state";
import { ErrorState } from "@/shared/ui/error-state";
import { UsersIcon } from "@/shared/ui/icons";
import { Input } from "@/shared/ui/input";
import { Label } from "@/shared/ui/label";
import { Skeleton } from "@/shared/ui/skeleton";
import { Textarea } from "@/shared/ui/textarea";

import { ActionDialog } from "./action-dialog";

export function UsersPanel() {
  const queryClient = useQueryClient();
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [blockTarget, setBlockTarget] = useState<AdminUser | null>(null);
  const [unblockTarget, setUnblockTarget] = useState<AdminUser | null>(null);
  const [reason, setReason] = useState("");

  const users = useInfiniteQuery({
    queryKey: queryKeys.adminUsers(search),
    queryFn: ({ pageParam }) => fetchAdminUsers(search, pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined,
  });
  const items = users.data?.pages.flatMap((page) => page.items) ?? [];

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
    queryClient.invalidateQueries({ queryKey: queryKeys.stats });
  };

  const block = useMutation({
    mutationFn: ({ user, text }: { user: AdminUser; text: string }) => blockUser(user.id, text),
    onSuccess: (_, variables) => {
      toast({ title: `${variables.user.nickname ?? "Участник"} заблокирован`, tone: "success" });
      setBlockTarget(null);
      setReason("");
      refresh();
    },
    onError: (error) => {
      toast({ title: "Не удалось заблокировать", description: getErrorMessage(error), tone: "error" });
    },
  });

  const unblock = useMutation({
    mutationFn: (user: AdminUser) => unblockUser(user.id),
    onSuccess: (_, user) => {
      toast({ title: `${user.nickname ?? "Участник"} разблокирован`, tone: "success" });
      setUnblockTarget(null);
      refresh();
    },
    onError: (error) => {
      toast({ title: "Не удалось разблокировать", description: getErrorMessage(error), tone: "error" });
    },
  });

  const handleSearch = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSearch(searchInput.trim());
  };

  return (
    <section className="glass rounded-3xl p-4 md:p-6" aria-labelledby="admin-users-title">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="admin-users-title" className="text-base font-bold text-ink">
            Пользователи
          </h2>
          <p className="mt-0.5 text-xs text-faint">Поиск по нику, почте или телефону, блокировка нарушителей.</p>
        </div>
        <form onSubmit={handleSearch} role="search" className="flex w-full max-w-sm items-center gap-2">
          <label htmlFor="admin-user-search" className="sr-only">
            Поиск пользователей
          </label>
          <Input
            id="admin-user-search"
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
            placeholder="Ник, email или телефон"
            className="h-10 min-w-0 flex-1"
          />
          <Button type="submit" variant="secondary" className="h-10 shrink-0 px-4">
            Найти
          </Button>
        </form>
      </div>

      <div className="mt-4">
        {users.isPending ? (
          <div className="space-y-2" aria-hidden="true">
            <Skeleton className="h-12 rounded-2xl" />
            <Skeleton className="h-12 rounded-2xl" />
            <Skeleton className="h-12 rounded-2xl" />
          </div>
        ) : users.isError ? (
          <ErrorState
            title="Не удалось загрузить пользователей"
            message={getErrorMessage(users.error)}
            action={
              <button
                type="button"
                onClick={() => users.refetch()}
                className="rounded-full border border-gold/50 px-4 py-1.5 text-xs font-semibold text-gold transition hover:bg-gold/10"
              >
                Повторить
              </button>
            }
          />
        ) : items.length === 0 ? (
          <EmptyState icon={<UsersIcon />} title="Участники не найдены" description="Попробуйте изменить поисковый запрос." />
        ) : (
          <>
            <div className="scroll-thin overflow-x-auto">
              <table className="w-full min-w-[620px] border-collapse text-left text-[13px]">
                <caption className="sr-only">Пользователи игры</caption>
                <thead>
                  <tr className="text-[11px] font-semibold text-faint">
                    <th scope="col" className="py-2 pr-4 font-semibold">
                      Участник
                    </th>
                    <th scope="col" className="py-2 pr-4 font-semibold">
                      Контакт
                    </th>
                    <th scope="col" className="py-2 pr-4 font-semibold">
                      Статус
                    </th>
                    <th scope="col" className="py-2 text-right font-semibold">
                      Действия
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((user) => (
                    <tr key={user.id} className="border-t border-white/6">
                      <td className="py-2.5 pr-4">
                        <div className="flex items-center gap-2.5">
                          <Avatar seed={user.avatar_seed ?? String(user.id)} size={34} />
                          <div className="min-w-0">
                            <p className="truncate text-sm font-semibold text-ink">{user.nickname ?? "Без ника"}</p>
                            <p className="truncate text-[11px] text-faint">
                              {user.public_id ? formatPublicId(user.public_id) : `ID ${user.id}`}
                              {user.is_admin ? " · администратор" : ""}
                            </p>
                            {user.is_blocked && user.block_reason ? (
                              <p className="truncate text-[11px] text-danger">Причина: {user.block_reason}</p>
                            ) : null}
                          </div>
                        </div>
                      </td>
                      <td className="py-2.5 pr-4 text-muted">{user.email ?? user.phone ?? "—"}</td>
                      <td className="py-2.5 pr-4">
                        <Badge tone={user.is_blocked ? "red" : "green"}>{user.is_blocked ? "Заблокирован" : "Активен"}</Badge>
                      </td>
                      <td className="py-2.5 text-right">
                        {user.is_blocked ? (
                          <Button variant="outline" size="sm" onClick={() => setUnblockTarget(user)}>
                            Разблокировать
                          </Button>
                        ) : (
                          <Button variant="secondary" size="sm" onClick={() => setBlockTarget(user)}>
                            Заблокировать
                          </Button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {users.hasNextPage ? (
              <div className="mt-3 flex justify-center">
                <button
                  type="button"
                  onClick={() => users.fetchNextPage()}
                  disabled={users.isFetchingNextPage}
                  className="inline-flex h-10 cursor-pointer items-center rounded-full border border-line-strong px-5 text-xs font-semibold text-ink transition hover:bg-white/5 disabled:cursor-progress disabled:opacity-50"
                >
                  {users.isFetchingNextPage ? "Загружаем…" : "Показать ещё"}
                </button>
              </div>
            ) : null}
          </>
        )}
      </div>

      <ActionDialog
        open={Boolean(blockTarget)}
        onOpenChange={(open) => {
          if (!open) {
            setBlockTarget(null);
            setReason("");
            block.reset();
          }
        }}
        title={`Заблокировать ${blockTarget?.nickname ?? "участника"}?`}
        description="Заблокированный участник не сможет делать донаты и получать подарки. Действие попадёт в журнал."
        confirmLabel="Заблокировать"
        tone="danger"
        pending={block.isPending}
        disabled={reason.trim().length < 3}
        onConfirm={() => {
          if (blockTarget) {
            block.mutate({ user: blockTarget, text: reason.trim() });
          }
        }}
      >
        <div className="mt-4 space-y-1.5">
          <Label htmlFor="block-reason">Причина блокировки</Label>
          <Textarea
            id="block-reason"
            rows={3}
            maxLength={300}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            placeholder="Например, дубликат аккаунта"
          />
          {reason.trim().length > 0 && reason.trim().length < 3 ? (
            <p className="text-xs text-danger">Опишите причину хотя бы в трёх символах</p>
          ) : null}
          {block.isError ? (
            <p role="alert" className="text-xs text-danger">
              {getErrorMessage(block.error)}
            </p>
          ) : null}
        </div>
      </ActionDialog>

      <ActionDialog
        open={Boolean(unblockTarget)}
        onOpenChange={(open) => {
          if (!open) {
            setUnblockTarget(null);
            unblock.reset();
          }
        }}
        title={`Разблокировать ${unblockTarget?.nickname ?? "участника"}?`}
        description="Участник снова сможет участвовать в игре и получать подарки."
        confirmLabel="Разблокировать"
        pending={unblock.isPending}
        onConfirm={() => {
          if (unblockTarget) {
            unblock.mutate(unblockTarget);
          }
        }}
      >
        {unblock.isError ? (
          <p role="alert" className="mt-3 text-xs text-danger">
            {getErrorMessage(unblock.error)}
          </p>
        ) : null}
      </ActionDialog>
    </section>
  );
}
