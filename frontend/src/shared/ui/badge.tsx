import type { ComponentProps } from "react";

import { cn } from "@/shared/lib/utils";

type BadgeTone = "neutral" | "gold" | "green" | "red";

const tones: Record<BadgeTone, string> = {
  neutral: "border-white/12 bg-white/5 text-muted",
  gold: "border-gold/30 bg-gold/12 text-gold",
  green: "border-online/30 bg-online/10 text-online",
  red: "border-danger/30 bg-danger/10 text-danger",
};

export function Badge({ className, tone = "neutral", ...props }: ComponentProps<"span"> & { tone?: BadgeTone }) {
  return (
    <span
      className={cn(
        "inline-flex max-w-full items-center gap-1 truncate rounded-full border px-2.5 py-0.5 text-[11px] font-semibold whitespace-nowrap",
        tones[tone],
        className,
      )}
      {...props}
    />
  );
}
