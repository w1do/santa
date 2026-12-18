import { expect, test } from "@playwright/test";

import { mockApi } from "./support/api";

test.describe("Страница возврата после оплаты", () => {
  test("опрашивает статус, после успеха показывает успех и обновляет профиль", async ({ page }) => {
    const api = await mockApi(page, { me: "user" });
    const paymentId = api.addPendingPayment(50000);

    await page.goto(`/donate/return?payment=${paymentId}`);

    await expect(page.getByRole("heading", { level: 1, name: "Подтверждение оплаты" })).toBeVisible();
    await expect(page.getByText("Ожидаем подтверждение оплаты…")).toBeVisible();

    api.confirmPayment(paymentId);

    await expect(page.getByText("Оплата прошла успешно")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByRole("link", { name: "Личный кабинет" })).toHaveAttribute("href", "/me");
    expect(api.countRequests("GET", `/payments/${paymentId}/status`)).toBeGreaterThanOrEqual(2);

    await page.getByRole("link", { name: "Личный кабинет" }).click();
    await expect(page.getByRole("heading", { name: "Привет, SnowFox" })).toBeVisible();
    await expect(page.getByText("2 000 ₽")).toBeVisible();
  });

  test("отклонённый платёж показывает ошибку", async ({ page }) => {
    const api = await mockApi(page, { me: "user" });
    const paymentId = api.addPendingPayment(30000);

    await page.goto(`/donate/return?payment=${paymentId}`);
    await expect(page.getByText("Ожидаем подтверждение оплаты…")).toBeVisible();

    api.confirmPayment(paymentId, "failed");

    await expect(page.getByText("Оплата не прошла")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("Платёж отклонён")).toBeVisible();
  });

  test("истёкший платёж показывает ошибку", async ({ page }) => {
    const api = await mockApi(page, { me: "user" });
    const paymentId = api.addPendingPayment(30000);

    await page.goto(`/donate/return?payment=${paymentId}`);
    await expect(page.getByText("Ожидаем подтверждение оплаты…")).toBeVisible();

    api.expirePayment(paymentId);

    await expect(page.getByText("Оплата не прошла")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("Срок оплаты истёк")).toBeVisible();
  });

  test("если не дождались подтверждения за минуту — предлагает проверить позже", async ({ page }) => {
    await page.clock.install();
    const api = await mockApi(page, { me: "user" });
    const paymentId = api.addPendingPayment(50000);

    await page.goto(`/donate/return?payment=${paymentId}`);
    await expect(page.getByText("Ожидаем подтверждение оплаты…")).toBeVisible();

    await page.clock.fastForward(61_000);

    await expect(page.getByText("Не дождались подтверждения оплаты")).toBeVisible();
    await expect(page.getByRole("button", { name: "Проверить ещё раз" })).toBeVisible();
  });

  test("без номера платежа показывает понятную ошибку", async ({ page }) => {
    const api = await mockApi(page, { me: "user" });
    await page.goto("/donate/return");

    await expect(page.getByText("Не указан номер платежа")).toBeVisible();
    expect(api.countRequests("GET", "/payments/")).toBe(0);
  });

  test("ошибка проверки статуса предлагает повторить", async ({ page }) => {
    const api = await mockApi(page, { me: "user" });
    const paymentId = api.addPendingPayment(50000);
    await page.route("**/api/v1/payments/**/status", (route) =>
      route.fulfill({
        status: 500,
        contentType: "application/json",
        body: JSON.stringify({ error: { code: "internal", message: "Сервер недоступен", details: null } }),
      }),
    );

    await page.goto(`/donate/return?payment=${paymentId}`);

    await expect(page.getByText("Не удалось проверить статус платежа")).toBeVisible();
    await expect(page.getByRole("button", { name: "Проверить ещё раз" })).toBeVisible();
  });
});
