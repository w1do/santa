import type { FeedItem } from "@/entities/feed/model/types";
import { Avatar } from "@/entities/user/ui/avatar";
import { formatMoney, formatPublicId } from "@/shared/lib/format";
import { Badge } from "@/shared/ui/badge";
import { ArrowRightIcon, GiftIcon } from "@/shared/ui/icons";
import { LocalDateTime } from "@/shared/ui/local-date-time";

export function FeedItemCard({ item }: { item: FeedItem }) {
  return (
    <article className="glass rounded-3xl p-4 md:p-5">
      <div className="flex items-start gap-3">
        <Avatar seed={item.donor.avatar_seed} size={48} className="ring-1 ring-white/10" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="text-sm font-bold text-ink">{item.donor.nickname}</span>
            <Badge tone="gold">{item.donor.badge}</Badge>
            <span className="text-[11px] text-faint">{formatPublicId(item.donor.public_id)}</span>
            <LocalDateTime iso={item.created_at} className="ml-auto text-[11px] whitespace-nowrap text-faint" />
          </div>
          <p className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[13px] text-muted">
            <span>Дарит</span>
            <GiftIcon className="size-4 text-gold" />
            <span className="font-semibold text-ink">{formatMoney(item.amount_minor)}</span>
            <ArrowRightIcon className="size-3.5 text-faint" />
            {item.recipient ? (
              <span className="font-semibold text-ink">{item.recipient.nickname}</span>
            ) : (
              <span className="rounded-full border border-line px-2 py-0.5 text-[11px]">Тайный получатель</span>
            )}
          </p>
          {item.message ? <p className="mt-2 text-sm leading-relaxed break-words text-ink/90">{item.message}</p> : null}
        </div>
      </div>
    </article>
  );
}
