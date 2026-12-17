import type { ReactNode } from "react";

import { AlertIcon } from "@/shared/ui/icons";
import { cn } from "@/shared/lib/utils";

interface ErrorStateProps {
  title?: string;
  message: string;
  action?: ReactNode;
  className?: string;
}

export function ErrorState({ title = "Что-то пошло не так", message, action, className }: ErrorStateProps) {
  return (
    <div role="alert" className={cn("flex items-start gap-3 rounded-2xl border border-danger/25 bg-danger/8 px-4 py-3", className)}>
      <AlertIcon className="mt-0.5 size-4 shrink-0 text-danger" />
      <div className="min-w-0 flex-1">
        <p className="text-sm font-semibold text-ink">{title}</p>
        <p className="mt-0.5 text-xs leading-relaxed text-muted">{message}</p>
        {action ? <div className="mt-2">{action}</div> : null}
      </div>
    </div>
  );
}
