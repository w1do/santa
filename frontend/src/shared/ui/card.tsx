import type { ComponentProps } from "react";

import { cn } from "@/shared/lib/utils";

export function Card({ className, ...props }: ComponentProps<"section">) {
  return <section className={cn("glass rounded-3xl p-5 md:p-6", className)} {...props} />;
}
