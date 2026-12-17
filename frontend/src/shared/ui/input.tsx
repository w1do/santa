import type { ComponentProps } from "react";

import { cn } from "@/shared/lib/utils";

export function Input({ className, ...props }: ComponentProps<"input">) {
  return (
    <input
      className={cn(
        "field h-11 px-4 text-sm placeholder:text-faint focus-visible:border-gold/60 focus-visible:outline-none",
        className,
      )}
      {...props}
    />
  );
}
