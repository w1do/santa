import { Skeleton } from "@/shared/ui/skeleton";

export default function InnerLoading() {
  return (
    <div className="space-y-4" role="status" aria-live="polite">
      <p className="sr-only">Загружаем раздел…</p>
      <div className="grid gap-4 lg:grid-cols-3">
        <Skeleton className="h-44" />
        <Skeleton className="h-44" />
        <Skeleton className="h-44" />
      </div>
      <Skeleton className="h-64" />
    </div>
  );
}
