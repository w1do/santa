import type { Me } from "@/entities/user/model/types";

const backendUrl = (process.env.BACKEND_URL ?? "http://localhost:8300").replace(/\/+$/, "");

export async function serverGet<T>(path: string, timeoutMs = 2500): Promise<T | null> {
  try {
    const response = await fetch(`${backendUrl}/api/v1${path}`, {
      headers: { Accept: "application/json" },
      cache: "no-store",
      signal: AbortSignal.timeout(timeoutMs),
    });

    if (!response.ok) {
      return null;
    }

    return await response.json() as T;
  } catch {
    return null;
  }
}

export async function serverGetMe(cookieHeader: string | null, timeoutMs = 2500): Promise<Me | null | undefined> {
  if (!cookieHeader) {
    return null;
  }

  try {
    const response = await fetch(`${backendUrl}/api/v1/me`, {
      headers: { Accept: "application/json", Cookie: cookieHeader },
      cache: "no-store",
      signal: AbortSignal.timeout(timeoutMs),
    });

    if (response.status === 401 || response.status === 403) {
      return null;
    }

    if (!response.ok) {
      return undefined;
    }

    return await response.json() as Me;
  } catch {
    return undefined;
  }
}

export function sessionCookieHeader(session: string | undefined) {
  return session ? `santa_session=${session}` : null;
}
