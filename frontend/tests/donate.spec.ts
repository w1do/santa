import { expect, test, type Page } from "@playwright/test";

import { mockApi } from "./support/api";

const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

async function mockPayPage(page: Page) {
  await page.route("https://pay.example/**", (route) =>
    route.fulfill({
      status: 200,
      contentType: "text/html; charset=utf-8",
      body: "<!doctype html><html lang=\"ru\"><body><h1>Оплата</h1></body></html>",
    }),
  );
}

test.describe("Донат через оплату CMS", () => {
  test("создаёт платёж с Idempotency-Key и уводит на redirect_url", async ({ page }) => {
    const api = await mockApi(page, { me: "user" });
    await mockPayPage(page);
    await page.goto("/");
    const donate = page.getByRole("region", { name: "Внести донат" });

    await donate.getByLabel("Сумма доната, рублей").fill("500");
    await donate.getByRole("button", { name: "Поддержать" }).click();

    const dialog = page.getByRole("dialog", { name: "Внести донат" });
    await expect(dialog).toBeVisible();
    await expect(dialog.getByLabel("Сумма, ₽")).toHaveValue("500");
    await expect(dialog.getByLabel("Сообщение получателю")).toHaveAttribute("maxlength", "500");
    await dialog.getByLabel("Сообщение получателю").fill("С наступающим!");
    await dialog.getByRole("button", { name: "Продолжить" }).click();

    await expect(page).toHaveURL("https://pay.example/checkout/pay_1");
    await expect(page.getByRole("heading", { name: "Оплата" })).toBeVisible();

    const donation = api.requests.find((entry) => entry.method === "POST" && entry.path === "/donations");

    expect(donation?.body).toEqual({ amount_minor: 50000, message: "С наступающим!" });
    expect(donation?.headers["idempotency-key"]).toMatch(UUID_PATTERN);
    expect(donation?.body).not.toHaveProperty("outcome");
    expect(api.requests.some((entry) => entry.path.includes("webhook") || entry.path.includes("confirm"))).toBe(false);
  });

  test("каждая попытка получает новый Idempotency-Key", async ({ page }) => {
    const api = await mockApi(page, { me: "user" });
    await mockPayPage(page);

    await page.goto("/");
    await page.getByLabel("Сумма доната, рублей").fill("300");
    await page.getByRole("button", { name: "Поддержать" }).click();
    await page.getByRole("dialog", { name: "Внести донат" }).getByRole("button", { name: "Продолжить" }).click();
    await expect(page).toHaveURL("https://pay.example/checkout/pay_1");

    await page.goto("/");
    await page.getByLabel("Сумма доната, рублей").fill("400");
    await page.getByRole("button", { name: "Поддержать" }).click();
    await page.getByRole("dialog", { name: "Внести донат" }).getByRole("button", { name: "Продолжить" }).click();
    await expect(page).toHaveURL("https://pay.example/checkout/pay_2");

    const keys = api.requests
      .filter((entry) => entry.method === "POST" && entry.path === "/donations")
      .map((entry) => entry.headers["idempotency-key"]);

    expect(keys).toHaveLength(2);
    expect(keys[0]).toMatch(UUID_PATTERN);
    expect(keys[1]).toMatch(UUID_PATTERN);
    expect(keys[0]).not.toBe(keys[1]);
  });

  test("ошибка создания платежа показывается в форме", async ({ page }) => {
    await mockApi(page, { me: "user" });
    await page.route("**/api/v1/donations", (route) =>
      route.fulfill({
        status: 409,
        contentType: "application/json",
        body: JSON.stringify({ error: { code: "donations_closed", message: "Приём донатов закрыт", details: null } }),
      }),
    );
    await page.goto("/");
    const donate = page.getByRole("region", { name: "Внести донат" });

    await donate.getByLabel("Сумма доната, рублей").fill("500");
    await donate.getByRole("button", { name: "Поддержать" }).click();
    const dialog = page.getByRole("dialog", { name: "Внести донат" });
    await dialog.getByRole("button", { name: "Продолжить" }).click();

    await expect(dialog.getByText("Приём донатов сейчас закрыт — попробуйте позже")).toBeVisible();
    await expect(dialog.getByRole("button", { name: "Продолжить" })).toBeEnabled();
    await expect(page).toHaveURL(/\/$/);
  });

  test("номиналы 100, 500 и 1000 ₽ подставляют сумму", async ({ page }) => {
    await mockApi(page, { me: "user" });
    await page.goto("/");
    await page.getByRole("button", { name: "Подарить сюрприз" }).click();
    const dialog = page.getByRole("dialog", { name: "Внести донат" });
    const nominals = dialog.getByRole("group", { name: "Номиналы доната" });

    await expect(nominals.getByRole("button", { name: /500\s?₽/ })).toHaveAttribute("aria-pressed", "false");
    await nominals.getByRole("button", { name: /500\s?₽/ }).click();
    await expect(dialog.getByLabel("Сумма, ₽")).toHaveValue("500");
    await expect(nominals.getByRole("button", { name: /500\s?₽/ })).toHaveAttribute("aria-pressed", "true");

    await nominals.getByRole("button", { name: /1\s?000\s?₽/ }).click();
    await expect(dialog.getByLabel("Сумма, ₽")).toHaveValue("1000");
  });

  test("повтор после временной ошибки использует тот же Idempotency-Key", async ({ page }) => {
    const api = await mockApi(page, { me: "user" });
    await mockPayPage(page);
    let attempts = 0;
    let firstKey: string | undefined;

    await page.route("**/api/v1/donations", (route) => {
      if (attempts === 0) {
        attempts += 1;
        firstKey = route.request().headers()["idempotency-key"];

        return route.fulfill({
          status: 503,
          contentType: "application/json",
          body: JSON.stringify({ error: { code: "cms_unavailable", message: "CMS недоступна", details: null } }),
        });
      }

      return route.fallback();
    });

    await page.goto("/");
    const donate = page.getByRole("region", { name: "Внести донат" });
    await donate.getByLabel("Сумма доната, рублей").fill("500");
    await donate.getByRole("button", { name: "Поддержать" }).click();
    const dialog = page.getByRole("dialog", { name: "Внести донат" });
    await dialog.getByRole("button", { name: "Продолжить" }).click();

    await expect(dialog.getByText("Сервис временно недоступен — попробуйте позже")).toBeVisible();
    await dialog.getByRole("button", { name: "Продолжить" }).click();
    await expect(page).toHaveURL("https://pay.example/checkout/pay_1");

    const accepted = api.requests.find((entry) => entry.method === "POST" && entry.path === "/donations");

    expect(firstKey).toMatch(UUID_PATTERN);
    expect(accepted?.headers["idempotency-key"]).toBe(firstKey);
  });

  test("после терминальной ошибки новая попытка получает новый Idempotency-Key", async ({ page }) => {
    const api = await mockApi(page, { me: "user" });
    await mockPayPage(page);
    let attempts = 0;
    let firstKey: string | undefined;

    await page.route("**/api/v1/donations", (route) => {
      if (attempts === 0) {
        attempts += 1;
        firstKey = route.request().headers()["idempotency-key"];

        return route.fulfill({
          status: 422,
          contentType: "application/json",
          body: JSON.stringify({ error: { code: "validation_failed", message: "Проверьте поля", details: null } }),
        });
      }

      return route.fallback();
    });

    await page.goto("/");
    const donate = page.getByRole("region", { name: "Внести донат" });
    await donate.getByLabel("Сумма доната, рублей").fill("500");
    await donate.getByRole("button", { name: "Поддержать" }).click();
    const dialog = page.getByRole("dialog", { name: "Внести донат" });
    await dialog.getByRole("button", { name: "Продолжить" }).click();

    await expect(dialog.getByText("Проверьте заполненные поля")).toBeVisible();
    await dialog.getByRole("button", { name: "Продолжить" }).click();
    await expect(page).toHaveURL("https://pay.example/checkout/pay_1");

    const accepted = api.requests.find((entry) => entry.method === "POST" && entry.path === "/donations");

    expect(firstKey).toMatch(UUID_PATTERN);
    expect(accepted?.headers["idempotency-key"]).toMatch(UUID_PATTERN);
    expect(accepted?.headers["idempotency-key"]).not.toBe(firstKey);
  });

  test("отсутствие redirect_url показывает ошибку и не уводит со страницы", async ({ page }) => {
    await mockApi(page, { me: "user" });
    await page.route("**/api/v1/donations", (route) =>
      route.fulfill({
        status: 201,
        contentType: "application/json",
        body: JSON.stringify({
          payment_id: "pay_1",
          status: "pending",
          amount_minor: 50000,
          redirect_url: null,
        }),
      }),
    );
    await page.goto("/");
    const donate = page.getByRole("region", { name: "Внести донат" });
    await donate.getByLabel("Сумма доната, рублей").fill("500");
    await donate.getByRole("button", { name: "Поддержать" }).click();
    const dialog = page.getByRole("dialog", { name: "Внести донат" });
    await dialog.getByRole("button", { name: "Продолжить" }).click();

    await expect(dialog.getByText("Платёжный сервис не вернул ссылку на оплату — попробуйте позже")).toBeVisible();
    await expect(page).toHaveURL(/\/$/);
  });

  test("сумма меньше минимальной не создаёт платёж", async ({ page }) => {
    const api = await mockApi(page, { me: "user" });
    await page.goto("/");
    const donate = page.getByRole("region", { name: "Внести донат" });

    await donate.getByLabel("Сумма доната, рублей").fill("50");
    await donate.getByRole("button", { name: "Поддержать" }).click();

    await expect(donate.getByText(/Минимальный донат — 100\s?₽/)).toBeVisible();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(api.countRequests("POST", "/donations")).toBe(0);
  });

  test("кнопка «Подарить сюрприз» открывает форму доната", async ({ page }) => {
    await mockApi(page, { me: "user" });
    await page.goto("/");

    await page.getByRole("button", { name: "Подарить сюрприз" }).click();

    const dialog = page.getByRole("dialog", { name: "Внести донат" });
    await expect(dialog).toBeVisible();
    await expect(dialog.getByLabel("Сумма, ₽")).toHaveValue("");
  });
});
