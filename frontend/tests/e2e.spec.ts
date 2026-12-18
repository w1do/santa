import { expect, test } from "@playwright/test";

test("регистрация, донат и подтверждение оплаты на живом стеке @e2e", async ({ page }) => {
  const nickname = `E2E${Date.now().toString().slice(-7)}`;
  const email = `${nickname.toLowerCase()}@example.com`;
  const password = "e2e-password";

  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: /Тайный\s+Санта/ })).toBeVisible();
  await expect(page.getByText("Собрано уже:")).toBeVisible();

  await page.goto("/enter");
  await expect(page.getByLabel("Пароль")).toBeVisible();
  await page.getByLabel("Ник").fill(nickname);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Пароль").fill(password);
  await page.getByRole("button", { name: "Участвовать" }).click();

  await expect(page).toHaveURL(/\/me$/);
  await expect(page.getByRole("heading", { name: `Привет, ${nickname}` })).toBeVisible();

  await page.goto("/");
  await page.getByLabel("Сумма доната, рублей").fill("500");
  await page.getByRole("button", { name: "Поддержать" }).click();
  await page.getByRole("dialog", { name: "Внести донат" }).getByRole("button", { name: "Продолжить" }).click();

  await expect(page).toHaveURL(/\/api\/v1\/cms\/fake\/pay\/fake-pay-\d+$/);
  await expect(page.getByRole("heading", { name: "Оплата" })).toBeVisible();
  await page.getByRole("link", { name: "Оплатить" }).click();

  await expect(page).toHaveURL(/\/donate\/return\?payment=/);
  await expect(page.getByText("Оплата прошла успешно")).toBeVisible({ timeout: 20_000 });
  const paymentId = new URL(page.url()).searchParams.get("payment");
  expect(paymentId).toBeTruthy();

  const meBefore = await (await page.request.get("/api/v1/me")).json();
  expect(meBefore.points).toBeGreaterThan(0);
  expect(meBefore.totals.donated_minor).toBe(50_000);
  expect(meBefore.totals.gifts_sent).toBe(1);

  const donations = await (await page.request.get("/api/v1/me/donations")).json();
  expect(donations.items).toHaveLength(1);
  expect(donations.items[0].amount_minor).toBe(50_000);
  expect(donations.items[0].gift).not.toBeNull();

  await page.getByRole("link", { name: "Личный кабинет" }).click();
  await expect(page.getByRole("heading", { name: `Привет, ${nickname}` })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Мои донаты" })).toBeVisible();
  await expect(page.getByText("Получатель назначен")).toBeVisible();

  await page.goto(`/donate/return?payment=${paymentId}`);
  await expect(page.getByText("Оплата прошла успешно")).toBeVisible({ timeout: 15_000 });
  const statusResponse = await page.request.get(`/api/v1/payments/${paymentId}/status`);
  expect(statusResponse.ok()).toBeTruthy();
  expect((await statusResponse.json()).status).toBe("paid");

  const meAfter = await (await page.request.get("/api/v1/me")).json();
  expect(meAfter.points).toBe(meBefore.points);
  expect(meAfter.totals.gifts_sent).toBe(1);
  const donationsAfter = await (await page.request.get("/api/v1/me/donations")).json();
  expect(donationsAfter.items).toHaveLength(1);
});
