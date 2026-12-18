import { createHmac } from "node:crypto";
import { createServer } from "node:http";
import { expect, test } from "@playwright/test";

import { sendPaymentWebhook } from "./support/api";

test("вебхук подписывается HMAC-SHA256 и уходит на backend", async ({ request }) => {
  const received = { url: "", signature: "", body: "" };
  const server = createServer((request, response) => {
    const chunks: Buffer[] = [];

    request.on("data", (chunk: Buffer) => chunks.push(chunk));
    request.on("end", () => {
      received.url = request.url ?? "";
      received.signature = String(request.headers["x-santa-signature"] ?? "");
      received.body = Buffer.concat(chunks).toString("utf8");
      response.writeHead(200, { "Content-Type": "application/json" });
      response.end(JSON.stringify({ payment_id: "pay_1", status: "paid" }));
    });
  });

  await new Promise<void>((resolve) => {
    server.listen(0, "127.0.0.1", resolve);
  });

  const address = server.address();

  if (!address || typeof address === "string") {
    throw new Error("Не удалось определить порт тестового backend");
  }

  const secret = "test-webhook-secret";

  try {
    const response = await sendPaymentWebhook(request, "pay_1", "succeeded", {
      backendUrl: `http://127.0.0.1:${address.port}`,
      secret,
    });

    expect(response.status()).toBe(200);
    expect(received.url).toBe("/api/v1/payments/webhook");
    expect(JSON.parse(received.body)).toEqual({ payment_id: "pay_1", status: "succeeded" });
    expect(received.signature).toBe(createHmac("sha256", secret).update(received.body).digest("hex"));
  } finally {
    await new Promise<void>((resolve, reject) => {
      server.close((error) => (error ? reject(error) : resolve()));
    });
  }
});
