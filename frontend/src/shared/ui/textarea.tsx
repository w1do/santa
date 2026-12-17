import type { ComponentProps } from "react";

import { cn } from "@/shared/lib/utils";

export function Textarea({ className, ...props }: ComponentProps<"textarea">) {
  return (
    <textarea
      className={cn(
        "field min-h-24 resize-y px-4 py-3 text-sm placeholder:text-faint focus-visible:border-gold/60 focus-visible:outline-none",
        className,
      )}
      {...props}
    />
  );
}
