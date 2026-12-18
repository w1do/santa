function splitList(value: string | null) {
  return (value ?? "")
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

export function forwardedClientHeaders(source: Headers, url: URL) {
  const headers = new Headers();
  const chain = splitList(source.get("x-forwarded-for"));
  const realIp = source.get("x-real-ip")?.trim();

  if (realIp && chain.at(-1) !== realIp) {
    chain.push(realIp);
  }

  if (chain.length > 0) {
    headers.set("x-forwarded-for", chain.join(", "));
  }

  const proto = source.get("x-forwarded-proto")?.trim() || url.protocol.replace(/:$/, "");

  if (proto) {
    headers.set("x-forwarded-proto", proto);
  }

  const host = source.get("x-forwarded-host")?.trim() || source.get("host")?.trim() || url.host;

  if (host) {
    headers.set("x-forwarded-host", host);
  }

  return headers;
}
