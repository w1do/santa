import { createServer } from "node:http";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const fixtures = join(dirname(fileURLToPath(import.meta.url)), "..", "tests", "fixtures");
const port = Number(process.env.MOCK_API_PORT ?? 8300);
const readJson = (name) => JSON.parse(readFileSync(join(fixtures, name), "utf8"));

const state = {
  me: readJson(process.env.MOCK_ME ?? "me.json"),
  payments: new Map(),
  nextPayment: 1,
  pendingContact: null,
  pendingUser: null,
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
  }

  if (method === "POST" && path === "/donations") {
    const body = await readBody(request);

    if ("outcome" in body) return error(response, 422, "validation_failed", "Некорректные данные запроса");

    const id = `pay_${state.nextPayment++}`;
    state.payments.set(id, { ...body, status: "pending" });
    return json(response, 201, { payment_id: id, status: "pending", amount_minor: body.amount_minor });
  }

  if (method === "POST" && path === "/payments/webhook") {
    const body = await readBody(request);
    const payment = state.payments.get(body.payment_id);

    if (!payment) return error(response, 404, "not_found", "Платёж не найден");

    if (payment.status !== "pending") return json(response, 200, { payment_id: body.payment_id, status: payment.status === "succeeded" ? "paid" : "failed" });

    if (body.status === "succeeded") {
      payment.status = "succeeded";
      state.me.totals.donated_minor += payment.amount_minor;
      state.me.totals.gifts_sent += 1;
      return json(response, 200, { payment_id: body.payment_id, status: "paid" });
    }

    payment.status = "failed";
    return json(response, 200, { payment_id: body.payment_id, status: "failed" });
  }

  if (method === "POST" && path === "/auth/logout") {
    state.me = null;
    response.writeHead(204);
    return response.end();
  }

  if (method === "POST" && path === "/auth/register") {
    const body = await readBody(request);
    const user = { ...readJson("me.json"), nickname: body.nickname || "SnowFox", id: 482 };
    state.pendingContact = body.email ?? body.phone ?? null;
    state.pendingUser = user;
    return json(response, 201, { status: "code_sent" });
  }

  if (method === "POST" && path === "/auth/login") {
    const body = await readBody(request);
    state.pendingContact = body.email ?? body.phone ?? null;
    state.pendingUser = readJson("me.json");
    return json(response, 200, { status: "code_sent" });
  }

  if (method === "POST" && path === "/auth/verify") {
    const body = await readBody(request);

    if (!state.pendingContact || body.contact !== state.pendingContact || body.code !== "123456") {
      return error(response, 400, "invalid_code", "Неверный или просроченный код");
    }

    state.me = state.pendingUser;
    state.pendingContact = null;
    state.pendingUser = null;
    response.writeHead(200, {
      "Content-Type": "application/json; charset=utf-8",
      "Set-Cookie": ["santa_session=mock; Path=/; HttpOnly; SameSite=Lax", "santa_csrf=mock-csrf; Path=/; SameSite=Lax"],
    });
    return response.end(JSON.stringify({ user: state.me }));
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
