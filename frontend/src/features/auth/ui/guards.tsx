"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { useMe } from "@/entities/user/model/use-me";
import { ErrorState } from "@/shared/ui/error-state";
import { ShieldIcon } from "@/shared/ui/icons";
import { Skeleton } from "@/shared/ui/skeleton";

function CabinetSkeleton({ label }: { label: string }) {
  return (
    <div className="space-y-4" role="status" aria-live="polite">
      <p className="sr-only">{label}</p>
      <div className="grid gap-4 lg:grid-cols-3">
        <Skeleton className="h-44" />
        <Skeleton className="h-44" />
        <Skeleton className="h-44" />
      </div>
      <Skeleton className="h-64" />
    </div>
  );
}

function AccessDenied() {
  return (
    <div className="glass flex flex-col items-center gap-3 rounded-3xl px-6 py-12 text-center">
      <span className="grid size-14 place-items-center rounded-full bg-gold/12 text-gold">
        <ShieldIcon className="size-7" />
      </span>
      <h2 className="text-xl font-extrabold text-ink">Нет доступа</h2>
      <p className="max-w-md text-sm leading-relaxed text-muted">
        Этот раздел доступен только администраторам игры. Если вам нужен доступ, обратитесь к организатору.
      </p>
      <Link
        href="/"
        className="mt-2 inline-flex h-11 items-center rounded-full border border-line-strong px-5 text-sm font-semibold text-ink transition hover:bg-white/5"
      >
        На главную
      </Link>
    </div>
  );
}

export function RequireAuth({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const { data: user, isPending, isError, refetch } = useMe();

  useEffect(() => {
    if (!isPending && user === null) {
      const nextPath = `${pathname}${window.location.search}`;
      router.replace(`/enter?next=${encodeURIComponent(nextPath)}`);
    }
  }, [user, isPending, router, pathname]);

  if (isError) {
    return (
      <ErrorState
        title="Не удалось проверить вход"
        message="Сервер не ответил. Проверьте подключение и попробуйте ещё раз."
        action={
          <button
            type="button"
            onClick={() => refetch()}
            className="rounded-full border border-gold/50 px-4 py-1.5 text-xs font-semibold text-gold transition hover:bg-gold/10"
          >
            Повторить
          </button>
        }
      />
    );
  }

  if (isPending || user === null) {
    return <CabinetSkeleton label="Проверяем вход…" />;
  }

  return <>{children}</>;
}

export function RequireAdmin({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const { data: user, isPending, isError, refetch } = useMe();

  useEffect(() => {
    if (!isPending && user === null) {
      const nextPath = `${pathname}${window.location.search}`;
      router.replace(`/enter?next=${encodeURIComponent(nextPath)}`);
    }
  }, [user, isPending, router, pathname]);

  if (isError) {
    return (
      <ErrorState
        title="Не удалось проверить доступ"
        message="Сервер не ответил. Проверьте подключение и попробуйте ещё раз."
        action={
          <button
            type="button"
            onClick={() => refetch()}
            className="rounded-full border border-gold/50 px-4 py-1.5 text-xs font-semibold text-gold transition hover:bg-gold/10"
          >
            Повторить
          </button>
        }
      />
    );
  }

  if (isPending || user === null) {
    return <CabinetSkeleton label="Проверяем доступ…" />;
  }

  if (!user.is_admin) {
    return <AccessDenied />;
  }

  return <>{children}</>;
}
