"use client";

import { useIsClient } from "@/shared/lib/use-is-client";
import { formatDateTime, formatDateTimeUtc } from "@/shared/lib/format";

interface LocalDateTimeProps {
  iso: string | null | undefined;
  className?: string;
}

export function LocalDateTime({ iso, className }: LocalDateTimeProps) {
  const isClient = useIsClient();
  const label = isClient ? formatDateTime(iso) : formatDateTimeUtc(iso);

  return (
    <time dateTime={iso ?? undefined} className={className}>
      {label}
    </time>
  );
}
