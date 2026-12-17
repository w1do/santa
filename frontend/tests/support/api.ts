import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { Page, Route } from "@playwright/test";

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
}

export type MeMode = "anonymous" | "user" | "admin";

export interface MockOptions {
  me?: MeMode;
}

const fixtureDir = join(__dirname, "..", "fixtures");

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
  const payments = new Map<string, { outcome: string; amount_minor: number; message: string }>();
  const adminUsers = fixture<{ items: Json[]; next_cursor: string | null }>("admin-users.json");
  let config = fixture<Json>("admin-config.json");
  let nextPayment = 1;
  let drawCount = 0;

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
      const id = `pay_${nextPayment}`;
      nextPayment += 1;
      const amount = Number(body?.amount_minor ?? 0);
      payments.set(id, {
        outcome: String(body?.outcome ?? "success"),
        amount_minor: amount,
        message: String(body?.message ?? ""),
      });
      return json(route, 201, { payment_id: id, status: "pending", amount_minor: amount });
    }

    if (method === "POST" && path.startsWith("/payments/") && path.endsWith("/confirm")) {
      const paymentId = path.split("/")[2] ?? "";
      const payment = payments.get(paymentId);

      if (!payment) {
        return fail(route, 404, "not_found", "Платёж не найден");
      }

      if (payment.outcome === "fail") {
        return fail(route, 402, "payment_failed", "Платёж отклонён");
      }

      return json(route, 200, {
        donation: {
          id: 1000,
          amount_minor: payment.amount_minor,
          message: payment.message,
          points: 9,
          created_at: "2026-12-17T20:00:00Z",
          gift: { id: 2000, status: "assigned" },
        },
        gift: { id: 2000, status: "assigned" },
        atmosphere: { points_added: 9, level: 3, level_up: false },
      });
    }

    if (method === "POST" && path === "/auth/register") {
      const nickname = String(body?.nickname ?? "");
      const email = body?.email ? String(body.email) : undefined;

      if (email === "taken@example.com") {
        return fail(route, 409, "contact_taken", "Контакт уже занят");
      }

      if (nickname === "TakenNick") {
        return fail(route, 409, "nickname_taken", "Ник уже занят");
      }

      me = {
        ...fixture<Json>("me.json"),
        id: 900,
        public_id: "900",
        nickname,
        email: email ?? null,
        phone: body?.phone ?? null,
      };

      await grantSession();

      return json(route, 201, { user: me, session_token: "test-session" });
    }

    if (method === "POST" && path === "/auth/login") {
      const email = body?.email ? String(body.email) : undefined;
      const phone = body?.phone ? String(body.phone) : undefined;

      if (email === "unknown@example.com" || phone === "+79990000000") {
        return fail(route, 404, "not_found", "Участник не найден");
      }

      me = fixture<Json>("me.json");
      await grantSession();

      return json(route, 200, { user: me, session_token: "test-session" });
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
  };
}
