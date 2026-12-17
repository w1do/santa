import type { ReactNode } from "react";

import type { Me } from "@/entities/user/model/types";
import { formatChance, formatInteger, formatMoney, plural } from "@/shared/lib/format";
import { Card } from "@/shared/ui/card";
import { CoinsIcon, GiftIcon, HeartIcon, StarIcon, TargetIcon } from "@/shared/ui/icons";

function StatRow({ icon, label, value }: { icon: ReactNode; label: string; value: string }) {
  return (
    <li className="flex items-center gap-3">
      <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-white/5 text-gold [&_svg]:size-[18px]">{icon}</span>
      <span className="flex-1 text-xs text-muted">{label}</span>
      <span className="text-sm font-bold text-ink tabular-nums">{value}</span>
    </li>
  );
}

export function StatsCard({ user }: { user: Me }) {
  return (
    <Card aria-labelledby="stats-title">
      <p className="text-[10px] font-semibold tracking-[0.18em] text-faint uppercase">Статистика</p>
      <h2 id="stats-title" className="sr-only">
        Статистика участника
      </h2>
      <ul className="mt-3 space-y-2.5">
        <StatRow
          icon={<GiftIcon />}
          label="Подарено"
          value={`${formatInteger(user.totals.gifts_sent)} ${plural(user.totals.gifts_sent, ["подарок", "подарка", "подарков"])}`}
        />
        <StatRow
          icon={<HeartIcon />}
          label="Получено"
          value={`${formatInteger(user.totals.gifts_received)} ${plural(user.totals.gifts_received, ["подарок", "подарка", "подарков"])}`}
        />
        <StatRow icon={<CoinsIcon />} label="Сумма донатов" value={formatMoney(user.totals.donated_minor)} />
        <StatRow icon={<StarIcon />} label="Очки атмосферы" value={formatInteger(user.points)} />
        <StatRow icon={<TargetIcon />} label="Шанс на подарок" value={formatChance(user.chance)} />
      </ul>
    </Card>
  );
}
