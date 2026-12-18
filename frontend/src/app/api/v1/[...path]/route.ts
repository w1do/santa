import type { NextRequest } from "next/server";

import { forwardedClientHeaders } from "@/shared/api/forwarded";

const backendUrl = (process.env.BACKEND_URL ?? "http://localhost:8300").replace(/\/+$/, "");

const forwardedRequestHeaders = [
  "accept",
  "content-type",
  "cookie",
  "authorization",
  "x-csrf-token",
  "idempotency-key",
];

function backendUnavailable() {
  return Response.json(
    { error: { code: "backend_unavailable", message: "Сервер недоступен. Попробуйте ещё раз через минуту", details: null } },
    { status: 502 },
  );
}

async function proxyToBackend(request: NextRequest) {
  const source = new URL(request.url);
  const headers = new Headers();

  for (const name of forwardedRequestHeaders) {
    const value = request.headers.get(name);

    if (value) {
      headers.set(name, value);
    }
  }

  for (const [name, value] of forwardedClientHeaders(request.headers, source)) {
    headers.set(name, value);
  }

  const init: RequestInit = {
    method: request.method,
    headers,
    cache: "no-store",
    redirect: "manual",
  };

  if (request.method !== "GET" && request.method !== "HEAD") {
    init.body = await request.arrayBuffer();
  }

  let response: Response;

  try {
    response = await fetch(`${backendUrl}${source.pathname}${source.search}`, init);
  } catch (error) {
    if (error instanceof TypeError) {
      return backendUnavailable();
    }

    throw error;
  }

  const responseHeaders = new Headers();
  const contentType = response.headers.get("content-type");
  const cacheControl = response.headers.get("cache-control");

  if (contentType) {
    responseHeaders.set("content-type", contentType);
  }

  if (cacheControl) {
    responseHeaders.set("cache-control", cacheControl);
  }

  for (const cookie of response.headers.getSetCookie()) {
    responseHeaders.append("set-cookie", cookie);
  }

  return new Response(response.body, { status: response.status, headers: responseHeaders });
}

export const GET = proxyToBackend;
export const POST = proxyToBackend;
export const PUT = proxyToBackend;
export const PATCH = proxyToBackend;
export const DELETE = proxyToBackend;
export const HEAD = proxyToBackend;
