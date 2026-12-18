import { createHmac } from "node:crypto";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { APIRequestContext, Page, Route } from "@playwright/test";

type Json = Record<string, unknown>;

export interface RecordedRequest {
  method: string;
  path: string;
  search: string;
  body: Json | null;
}

export interface MockApi {
  requests: RecordedRequest[];
  currentMe: () => Json | null;
  countRequests: (method: string, pathPrefix: string) => number;
  confirmPayment: (paymentId: string, status?: "succeeded" | "failed") => void;
}

export type MeMode = "anonymous" | "user" | "admin";

export interface MockOptions {
  me?: MeMode;
}

const fixtureDir = join(__dirname, "..", "fixtures");
const knownContacts = new Set(["snowfox@example.com", "+79001234567"]);

export const TEST_OTP = "123456";

export function webhookPayload(paymentId: string, status: "succeeded" | "failed" = "succeeded") {
  return JSON.stringify({ payment_id: paymentId, status });
}

export function signWebhook(body: string, secret = process.env.SANTA_PAYMENT_WEBHOOK_SECRET ?? "") {
  if (!secret) {
    throw new Error("SANTA_PAYMENT_WEBHOOK_SECRET не задан");
  }

  return createHmac("sha256", secret).update(body).digest("hex");
}

export function sendPaymentWebhook(
  request: APIRequestContext,
  paymentId: string,
  status: "succeeded" | "failed" = "succeeded",
  options: { backendUrl?: string; secret?: string } = {},
) {
  const backendUrl = (options.backendUrl ?? process.env.BACKEND_URL ?? "http://localhost:8300").replace(/\/+$/, "");
  const body = webhookPayload(paymentId, status);
  const signature = signWebhook(body, options.secret);

  return request.post(`${backendUrl}/api/v1/payments/webhook`, {
    headers: { "content-type": "application/json", "X-Santa-Signature": signature },
    data: body,
  });
}

function fixture<T>(name: string): T {
  return JSON.parse(readFileSync(join(fixtureDir, name), "utf8")) as T;
}

function json(route: Route, status: number, payload: unknown) {
  return route.fulfill({ status, contentType: "application/json", body: JSON.stringify(payload) });
}

function fail(route: Route, status: number, code: string, message: string) {
  return json(route, status, { error: { code, message, details: null } });
}

function readJsonBody(raw: string | null): Json | null {
  if (!raw) {
    return null;
  }

  try {
    return JSON.parse(raw) as Json;
  } catch (error) {
    if (error instanceof SyntaxError) {
      return null;
    }

    throw error;
  }
}

export async function mockApi(page: Page, options: MockOptions = {}): Promise<MockApi> {
  const requests: RecordedRequest[] = [];
  const mode = options.me ?? "user";
  let me: Json | null = mode === "anonymous" ? null : fixture<Json>(mode === "admin" ? "me-admin.json" : "me.json");
  const payments = new Map<string, { status: "pending" | "succeeded" | "failed"; amount_minor: number; message: string }>();
  const adminUsers = fixture<{ items: Json[]; next_cursor: string | null }>("admin-users.json");
  let config = fixture<Json>("admin-config.json");
  let nextPayment = 1;
  let drawCount = 0;
  let pendingContact: string | null = null;
  let pendingUser: Json | null = null;

  const confirmPayment = (paymentId: string, status: "succeeded" | "failed" = "succeeded") => {
    const payment = payments.get(paymentId);

    if (!payment) {
      throw new Error(`Неизвестный платёж: ${paymentId}`);
    }

    payment.status = status;

    if (status === "succeeded" && me) {
      const totals = (me.totals ?? {}) as Json;

      me = {
        ...me,
        totals: {
          ...totals,
          donated_minor: Number(totals.donated_minor ?? 0) + payment.amount_minor,
          gifts_sent: Number(totals.gifts_sent ?? 0) + 1,
        },
      };
    }
  };

  const grantSession = () =>
    page.context().addCookies([
      { name: "santa_session", value: "test-session", domain: "localhost", path: "/" },
      { name: "santa_csrf", value: "test-csrf", domain: "localhost", path: "/" },
    ]);

  if (mode === "anonymous") {
    await page.context().clearCookies();
  } else {
    await grantSession();
  }

  await page.addInitScript(() => {
    class OfflineWebSocket {
      static OPEN = 1;
      static CONNECTING = 0;
      static CLOSING = 2;
      static CLOSED = 3;
      readyState = 0;
      onopen: ((event: Event) => void) | null = null;
      onmessage: ((event: MessageEvent) => void) | null = null;
      onclose: ((event: CloseEvent) => void) | null = null;
      onerror: ((event: Event) => void) | null = null;

      send() {
        return undefined;
      }

      close() {
        this.readyState = 3;
      }
    }

    Object.defineProperty(window, "WebSocket", { value: OfflineWebSocket, configurable: true, writable: true });
  });

  await page.addInitScript(() => {
    window.addEventListener("load", () => {
      if (!document.querySelector("[data-live-slot]")) {
        return;
      }

      const timer = window.setInterval(() => {
        window.dispatchEvent(new KeyboardEvent("keydown", { key: "Shift" }));
      }, 250);

      window.setTimeout(() => window.clearInterval(timer), 10_000);
    });
  });

  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const method = request.method();
    const url = new URL(request.url());
    const path = url.pathname.replace(/^\/api\/v1/, "");
    const body = readJsonBody(request.postData());

    requests.push({ method, path, search: url.search, body });

    if (method === "GET" && path === "/me") {
      return me ? json(route, 200, me) : fail(route, 401, "unauthorized", "Не авторизован");
    }

    if (method === "GET" && path === "/stats") {
      return json(route, 200, fixture("stats.json"));
    }

    if (method === "GET" && path === "/leaderboard") {
      const board = url.searchParams.get("board") ?? "amount";
      return json(route, 200, fixture(`leaderboard-${board}.json`));
    }

    if (method === "GET" && path === "/feed") {
      const cursor = url.searchParams.get("cursor");
      const limit = url.searchParams.get("limit");
      return json(route, 200, fixture(cursor === "c2" ? "feed-page-2.json" : limit === "3" ? "feed.json" : "feed-page-1.json"));
    }

    if (method === "GET" && path === "/me/donations") {
      return json(route, 200, fixture(url.searchParams.get("cursor") === "d2" ? "me-donations-page-2.json" : "me-donations.json"));
    }

    if (method === "GET" && path === "/me/gifts/received") {
      return json(route, 200, fixture("me-gifts.json"));
    }

    if (method === "POST" && path === "/donations") {
      if (body && "outcome" in body) {
        return fail(route, 422, "validation_failed", "Некорректные данные запроса");
      }

      const id = `pay_${nextPayment}`;
      nextPayment += 1;
      const amount = Number(body?.amount_minor ?? 0);
      payments.set(id, {
        status: "pending",
        amount_minor: amount,
        message: String(body?.message ?? ""),
      });
      return json(route, 201, { payment_id: id, status: "pending", amount_minor: amount });
    }

    if (method === "POST" && path === "/auth/register") {
      const nickname = String(body?.nickname ?? "");
      const email = body?.email ? String(body.email) : undefined;
      const phone = body?.phone ? String(body.phone) : undefined;

      if (email === "taken@example.com") {
        return fail(route, 409, "contact_taken", "Контакт уже занят");
      }

      if (nickname === "TakenNick") {
        return fail(route, 409, "nickname_taken", "Ник уже занят");
      }

      pendingContact = email ?? phone ?? null;
      pendingUser = {
        ...fixture<Json>("me.json"),
        id: 900,
        public_id: "900",
        nickname,
        email: email ?? null,
        phone: phone ?? null,
      };

      return json(route, 201, { status: "code_sent" });
    }

    if (method === "POST" && path === "/auth/login") {
      const email = body?.email ? String(body.email) : undefined;
      const phone = body?.phone ? String(body.phone) : undefined;
      const contact = email ?? phone ?? null;

      pendingContact = contact;
      pendingUser = contact && knownContacts.has(contact) ? fixture<Json>("me.json") : null;

      return json(route, 200, { status: "code_sent" });
    }

    if (method === "POST" && path === "/auth/verify") {
      const contact = String(body?.contact ?? "");
      const code = String(body?.code ?? "");

      if (!pendingContact || contact !== pendingContact || code !== TEST_OTP) {
        return fail(route, 400, "invalid_code", "Неверный или просроченный код");
      }

      if (!pendingUser) {
        pendingContact = null;
        return fail(route, 404, "not_found", "Пользователь с таким контактом не найден");
      }

      me = pendingUser;
      pendingContact = null;
      pendingUser = null;
      await grantSession();

      return json(route, 200, { user: me });
    }

    if (method === "POST" && path === "/auth/logout") {
      me = null;
      await page.context().clearCookies();

      return route.fulfill({ status: 204, body: "" });
    }

    if (path.startsWith("/admin")) {
      if (!me || me.is_admin !== true) {
        return fail(route, 403, "forbidden", "Недостаточно прав");
      }

      if (method === "GET" && path === "/admin/users") {
        const search = (url.searchParams.get("search") ?? "").toLowerCase();
        const items = adminUsers.items.filter((user) => {
          if (!search) {
            return true;
          }

          return [user.nickname, user.email, user.phone]
            .filter((value): value is string => typeof value === "string")
            .some((value) => value.toLowerCase().includes(search));
        });

        return json(route, 200, { items, next_cursor: null });
      }

      const userAction = path.match(/^\/admin\/users\/([^/]+)\/(block|unblock)$/);

      if (method === "POST" && userAction) {
        const userId = Number(userAction[1]);
        const user = adminUsers.items.find((entry) => Number(entry.id) === userId);

        if (!user) {
          return fail(route, 404, "not_found", "Участник не найден");
        }

        user.is_blocked = userAction[2] === "block";

        return json(route, 200, user);
      }

      if (method === "GET" && path === "/admin/donations") {
        return json(route, 200, fixture("admin-donations.json"));
      }

      if (method === "GET" && path === "/admin/config") {
        return json(route, 200, config);
      }

      if (method === "PUT" && path === "/admin/config") {
        config = { ...config, ...body };
        return json(route, 200, config);
      }

      if (method === "GET" && path === "/admin/payouts") {
        return json(route, 200, fixture("admin-payouts.json"));
      }

      if (method === "POST" && path === "/admin/results/freeze") {
        return json(route, 200, { ok: true });
      }

      if (method === "POST" && path === "/admin/draw") {
        drawCount += 1;

        if (drawCount > 1) {
          return fail(route, 409, "already_drawn", "Розыгрыш уже проведён");
        }

        return json(route, 200, { ok: true });
      }

      if (method === "GET" && path === "/admin/audit") {
        return json(route, 200, fixture("admin-audit.json"));
      }
    }

    return fail(route, 404, "not_found", "Маршрут не найден");
  });

  return {
    requests,
    currentMe: () => me,
    countRequests: (method, pathPrefix) => requests.filter((entry) => entry.method === method && entry.path.startsWith(pathPrefix)).length,
    confirmPayment,
  };
}
