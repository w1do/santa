import type { Me } from "@/entities/user/model/types";
import { Avatar } from "@/entities/user/ui/avatar";
import { formatPublicId } from "@/shared/lib/format";
import { Badge } from "@/shared/ui/badge";
import { Card } from "@/shared/ui/card";

export function ProfileCard({ user }: { user: Me }) {
  return (
    <Card aria-labelledby="profile-title" className="flex flex-col">
      <p className="text-[10px] font-semibold tracking-[0.18em] text-faint uppercase">Профиль</p>
      <div className="mt-3 flex items-center gap-4">
        <Avatar seed={user.avatar_seed} size={84} label={`Аватар ${user.nickname}`} className="ring-2 ring-gold/35" />
        <div className="min-w-0">
          <h2 id="profile-title" className="truncate text-xl font-extrabold text-ink">
            {user.nickname}
          </h2>
          <p className="mt-0.5 text-xs text-muted">{formatPublicId(user.public_id)}</p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            <Badge tone="gold">Уровень {user.level.number}</Badge>
            <Badge>{user.level.name}</Badge>
          </div>
        </div>
      </div>
      <p className="mt-4 text-xs leading-relaxed text-faint">
        Публичный ID виден другим участникам. Ник и аватар — в ленте и лидерборде.
      </p>
    </Card>
  );
}

