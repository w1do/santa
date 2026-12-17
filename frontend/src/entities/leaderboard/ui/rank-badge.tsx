import { cn } from "@/shared/lib/utils";

export function RankBadge({ rank }: { rank: number }) {
  return (
    <span
      className={cn(
        "grid size-8 shrink-0 place-items-center rounded-full text-xs font-extrabold tabular-nums",
        rank === 1 && "bg-gradient-to-br from-[#ffe58a] to-[#f2b12f] text-[#3a2408] shadow-[0_0_16px_rgba(246,195,67,0.4)]",
        rank === 2 && "bg-gradient-to-br from-[#f1eee8] to-[#b4b0a8] text-[#2e2a24]",
        rank === 3 && "bg-gradient-to-br from-[#f0ad78] to-[#b86a34] text-[#2e1608]",
        rank > 3 && "text-muted",
      )}
    >
      {rank}
    </span>
  );
}
