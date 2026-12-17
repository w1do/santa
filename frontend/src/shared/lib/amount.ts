export function parseRublesToMinor(raw: string) {
  const digits = raw.replace(/[\s\u00a0\u202f]/g, "").replace(",", ".");

  if (!/^\d+(\.\d{1,2})?$/.test(digits)) {
    return null;
  }

  return Math.round(Number(digits) * 100);
}
