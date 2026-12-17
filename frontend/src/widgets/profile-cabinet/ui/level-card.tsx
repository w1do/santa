import type { Me } from "@/entities/user/model/types";
import { formatInteger, formatMultiplier } from "@/shared/lib/format";
import { Badge } from "@/shared/ui/badge";
import { Card } from "@/shared/ui/card";
import { SparklesIcon } from "@/shared/ui/icons";

export function LevelCard({ user }: { user: Me }) {
  const target = user.next_level_points > 0 ? user.next_level_points : 0;
  const progress = target > 0 ? Math.min(100, Math.max(0, (user.points / target) * 100)) : 100;
  const remaining = Math.max(0, user.next_level_points - user.points);

  return (
    <Card aria-labelledby="level-title">
      <p className="text-[10px] font-semibold tracking-[0.18em] text-faint uppercase">Личный уровень</p>
      <div className="mt-3 flex items-center justify-between gap-3">
        <div className="min-w-0">
          <h2 id="level-title" className="text-lg font-extrabold text-ink">
            Уровень {user.level.number} — {user.level.name}
          </h2>
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            <Badge tone="gold">{user.level.badge}</Badge>
            <span className="text-xs text-muted">Множитель тикетов {formatMultiplier(user.level.personal_mult)}</span>
          </div>
        </div>
        <span className="grid size-14 shrink-0 place-items-center rounded-full border border-gold/50 bg-gold/10 text-lg font-extrabold text-gold">
          {user.level.number}
        </span>
      </div>
      <div
        className="mt-4 h-2.5 overflow-hidden rounded-full bg-white/10"
        role="progressbar"
        aria-label="Прогресс до следующего личного уровня"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(progress)}
      >
        <div
          className="h-full rounded-full bg-gradient-to-r from-[#ffd866] to-[#f0a830] transition-[width] duration-500"
          style={{ width: `${progress}%` }}
        />
      </div>
      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="text-muted tabular-nums">
          {formatInteger(user.points)} из {formatInteger(user.next_level_points)} очков
        </span>
        <span className="inline-flex items-center gap-1 font-semibold text-gold">
          <SparklesIcon className="size-3.5" />
          До следующего уровня: {formatInteger(remaining)}
        </span>
      </div>
    </Card>
  );
}
