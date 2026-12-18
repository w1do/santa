import type { NextConfig } from "next";

const isProduction = process.env.NODE_ENV === "production";

function websocketOrigin() {
  const url = process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:8300/api/v1/ws";

  try {
    return new URL(url).origin;
  } catch {
    return null;
  }
}

function contentSecurityPolicy() {
  const scriptSources = ["'self'", "'unsafe-inline'"];
  const connectSources = ["'self'", "wss:"];

  if (!isProduction) {
    scriptSources.push("'unsafe-eval'");
    connectSources.push("ws:");

    const wsOrigin = websocketOrigin();

    if (wsOrigin && !connectSources.includes(wsOrigin)) {
      connectSources.push(wsOrigin);
    }
  }

  return [
    "default-src 'self'",
    `script-src ${scriptSources.join(" ")}`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data:",
    "font-src 'self'",
    `connect-src ${connectSources.join(" ")}`,
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "object-src 'none'",
  ].join("; ");
}

const nextConfig: NextConfig = {
  output: "standalone",
  reactStrictMode: true,
  poweredByHeader: false,
  agentRules: false,
  images: { unoptimized: true },
  async headers() {
    const headers = [
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
      { key: "X-Frame-Options", value: "SAMEORIGIN" },
      { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
      { key: "Content-Security-Policy", value: contentSecurityPolicy() },
    ];

    if (isProduction) {
      headers.push({ key: "Strict-Transport-Security", value: "max-age=31536000; includeSubDomains" });
    }

    return [
      {
        source: "/:path*",
        headers,
      },
    ];
  },
  ...(!isProduction
    ? { experimental: { agentUpgrade: false as const } }
    : {}),
};

export default nextConfig;
