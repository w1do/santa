const integerFormatter = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });

const chanceFormatter = new Intl.NumberFormat("ru-RU", {
  style: "percent",
  minimumFractionDigits: 0,
  maximumFractionDigits: 1,
});

const preciseChanceFormatter = new Intl.NumberFormat("ru-RU", {
  style: "percent",
  minimumFractionDigits: 1,
  maximumFractionDigits: 2,
});

const dateTimeFormatter = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
});

const dateTimeUtcFormatter = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "UTC",
});

const dateFormatter = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "long",
  year: "numeric",
});

const dateUtcFormatter = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "long",
  year: "numeric",
  timeZone: "UTC",
});

export function formatMoney(minor: number) {
  return `${integerFormatter.format(Math.round(minor / 100)).replace(/\u00a0/g, "\u202f")} ₽`;
}

export function formatAmount(minor: number) {
  return integerFormatter.format(Math.round(minor / 100)).replace(/\u00a0/g, "\u202f");
}

export function formatInteger(value: number) {
  return integerFormatter.format(value).replace(/\u00a0/g, "\u202f");
}

export function formatPercent(share: number) {
  return chanceFormatter.format(share).replace(/\u00a0/g, "\u202f");
}

export function formatChance(chance: number) {
  const formatter = chance < 0.01 && chance > 0 ? preciseChanceFormatter : chanceFormatter;
  return formatter.format(chance).replace(/\u00a0/g, "\u202f");
}

export function formatMultiplier(mult: number) {
  return `×${mult.toLocaleString("ru-RU", { maximumFractionDigits: 2 })}`;
}

export function formatDateTime(iso: string | null | undefined) {
  if (!iso) {
    return "—";
  }

  const parsed = new Date(iso);

  return Number.isNaN(parsed.getTime()) ? "—" : dateTimeFormatter.format(parsed);
}

export function formatDateTimeUtc(iso: string | null | undefined) {
  if (!iso) {
    return "—";
  }

  const parsed = new Date(iso);

  return Number.isNaN(parsed.getTime()) ? "—" : dateTimeUtcFormatter.format(parsed);
}

export function formatDate(iso: string | null | undefined) {
  if (!iso) {
    return "—";
  }

  const parsed = new Date(iso);

  return Number.isNaN(parsed.getTime()) ? "—" : dateFormatter.format(parsed);
}

export function formatDateUtc(iso: string | null | undefined) {
  if (!iso) {
    return "—";
  }

  const parsed = new Date(iso);

  return Number.isNaN(parsed.getTime()) ? "—" : dateUtcFormatter.format(parsed);
}

export function formatPublicId(publicId: string | number) {
  const value = String(publicId);

  return value.startsWith("Santa") ? value : `Santa #${value}`;
}

export function parseRublesToMinor(raw: string) {
  const digits = raw.replace(/[\s\u00a0\u202f]/g, "").replace(",", ".");

  if (!/^\d+(\.\d{1,2})?$/.test(digits)) {
    return null;
  }

  return Math.round(Number(digits) * 100);
}

export function minorToRubles(minor: number) {
  return minor / 100;
}

export function formatGiftStatus(status: string) {
  const labels: Record<string, string> = {
    pending: "Ожидает получателя",
    unassigned: "Ожидает получателя",
    pending_recipient: "Ожидает получателя",
    assigned: "Получатель назначен",
    delivered: "Подарок доставлен",
    sent: "Подарок отправлен",
    completed: "Подарок доставлен",
  };

  return labels[status] ?? status;
}

export function plural(count: number, forms: [string, string, string]) {
  const mod10 = count % 10;
  const mod100 = count % 100;

  if (mod10 === 1 && mod100 !== 11) {
    return forms[0];
  }

  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) {
    return forms[1];
  }

  return forms[2];
}
