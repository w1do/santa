import { createServer } from "node:http";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const fixtures = join(dirname(fileURLToPath(import.meta.url)), "..", "tests", "fixtures");
const port = Number(process.env.MOCK_API_PORT ?? 8300);
const frontendUrl = (process.env.MOCK_FRONTEND_URL ?? "http://localhost:3000").replace(/\/+$/, "");
const readJson = (name) => JSON.parse(readFileSync(join(fixtures, name), "utf8"));

const state = {
  me: readJson(process.env.MOCK_ME ?? "me.json"),
  accounts: new Map([["snowfox@example.com", { password: "snowfox-pass", user: readJson("me.json") }]]),
  payments: new Map(),
  nextPayment: 1,
};

function json(response, status, payload) {
  response.writeHead(status, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" });
  response.end(JSON.stringify(payload));
}

function error(response, status, code, message) {
  json(response, status, { error: { code, message, details: null } });
}

async function readBody(request) {
  const chunks = [];

  for await (const chunk of request) {
    chunks.push(chunk);
  }

  return chunks.length ? JSON.parse(Buffer.concat(chunks).toString("utf8")) : {};
}

const server = createServer(async (request, response) => {
  const url = new URL(request.url ?? "/", `http://localhost:${port}`);
  const path = url.pathname.replace(/^\/api\/v1/, "");
  const method = request.method ?? "GET";

  if (method === "GET") {
    if (path === "/stats") return json(response, 200, readJson("stats.json"));
    if (path === "/me") return state.me ? json(response, 200, state.me) : error(response, 401, "unauthorized", "Не авторизован");
    if (path === "/feed") return json(response, 200, readJson(url.searchParams.get("cursor") === "c2" ? "feed-page-2.json" : url.searchParams.get("limit") === "3" ? "feed.json" : "feed-page-1.json"));
    if (path === "/leaderboard") {
      const board = url.searchParams.get("board") ?? "amount";
      return json(response, 200, readJson(`leaderboard-${board}.json`));
    }
    if (path === "/me/donations") return json(response, 200, readJson(url.searchParams.get("cursor") === "d2" ? "me-donations-page-2.json" : "me-donations.json"));
    if (path === "/me/gifts/received") return json(response, 200, readJson("me-gifts.json"));
    if (path === "/admin/users") return json(response, 200, readJson("admin-users.json"));
    if (path === "/admin/donations") return json(response, 200, readJson("admin-donations.json"));
    if (path === "/admin/config") return json(response, 200, readJson("admin-config.json"));
    if (path === "/admin/payouts") return json(response, 200, readJson("admin-payouts.json"));
    if (path === "/admin/audit") return json(response, 200, readJson("admin-audit.json"));

    const statusMatch = path.match(/^\/payments\/([^/]+)\/status$/);

    if (statusMatch) {
      const payment = state.payments.get(decodeURIComponent(statusMatch[1]));

      if (!payment) return error(response, 404, "not_found", "Платёж не найден");

      return json(response, 200, {
        payment_id: payment.public_id,
        status: payment.status,
        amount_minor: payment.amount_minor,
      });
    }
  }

  if (method === "POST" && path === "/auth/register") {
    const body = await readBody(request);
    const nickname = String(body.nickname ?? "").trim();
    const email = String(body.email ?? "").trim().toLowerCase();
    const password = String(body.password ?? "");

    if (!nickname || !email || password.length < 8) {
      return error(response, 422, "validation_failed", "Проверьте заполненные поля");
    }

    if (state.accounts.has(email)) {
      return error(response, 409, "email_taken", "Этот email уже участвует в игре");
    }

    const user = { ...readJson("me.json"), id: 900, public_id: "900", nickname };
    state.accounts.set(email, { password, user });
    state.me = user;
    return json(response, 201, { user });
  }

  if (method === "POST" && path === "/auth/login") {
    const body = await readBody(request);
    const email = String(body.email ?? "").trim().toLowerCase();
    const password = String(body.password ?? "");
    const account = state.accounts.get(email);

    if (!account || account.password !== password) {
      return error(response, 401, "invalid_credentials", "Неверный email или пароль");
    }

    state.me = account.user;
    return json(response, 200, { user: state.me });
  }

  if (method === "POST" && path === "/auth/logout") {
    state.me = null;
    response.writeHead(204);
    return response.end();
  }

  if (method === "POST" && path === "/donations") {
    const idempotencyKey = request.headers["idempotency-key"];

    if (!idempotencyKey) return error(response, 422, "validation_failed", "Нужен заголовок Idempotency-Key");

    const body = await readBody(request);

    if ("outcome" in body) return error(response, 422, "validation_failed", "Некорректные данные запроса");

    const id = `pay_${state.nextPayment++}`;
    const payment = { public_id: id, status: "pending", amount_minor: Number(body.amount_minor ?? 0), message: String(body.message ?? "") };
    state.payments.set(id, payment);

    setTimeout(() => {
      if (payment.status !== "pending") return;

      payment.status = "succeeded";

      if (state.me) {
        state.me.totals.donated_minor += payment.amount_minor;
        state.me.totals.gifts_sent += 1;
      }
    }, 2_000).unref();

    return json(response, 201, {
      payment_id: id,
      status: "pending",
      amount_minor: payment.amount_minor,
      redirect_url: `${frontendUrl}/me?payment=${encodeURIComponent(id)}`,
    });
  }

  if (method === "PUT" && path === "/admin/config") {
    return json(response, 200, { ...readJson("admin-config.json"), ...(await readBody(request)) });
  }

  if (method === "POST" && (path === "/admin/results/freeze" || path === "/admin/draw" || path.startsWith("/admin/users/") || path === "/admin/users")) {
    return json(response, 200, { ok: true });
  }

  return error(response, 404, "not_found", "Маршрут не найден");
});

server.listen(port, () => {
  console.log(`mocked backend on http://localhost:${port}`);
});
