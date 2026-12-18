import { expect, test } from "@playwright/test";

import { mockApi } from "./support/api";

test.describe("Личный кабинет", () => {
  test("показывает профиль, уровень, статистику и историю", async ({ page }) => {
    await mockApi(page, { me: "user" });
    await page.goto("/me");

    await expect(page.getByRole("heading", { name: "Привет, SnowFox" })).toBeVisible();
    await expect(page.getByText("Santa #482")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Уровень 3 — Тёплый друг" })).toBeVisible();
    await expect(page.getByRole("progressbar", { name: "Прогресс до следующего личного уровня" })).toHaveAttribute("aria-valuenow", "60");
    await expect(page.getByText("До следующего уровня: 80")).toBeVisible();
    await expect(page.getByText("1 500 ₽")).toBeVisible();

    await expect(page.getByText("4,2", { exact: false }).first()).toBeVisible();

    const donations = page.getByRole("region", { name: "Мои донаты" });
    await expect(donations.getByText("С праздником!")).toBeVisible();
    await expect(donations.getByText("Получатель назначен")).toBeVisible();

    await donations.getByRole("button", { name: "Показать ещё" }).click();
    await expect(donations.getByText("С Новым годом!")).toBeVisible();
    await expect(donations.getByRole("button", { name: "Показать ещё" })).toHaveCount(0);

    const gifts = page.getByRole("region", { name: "Мои подарки" });
    await expect(gifts.getByText("Тёплых праздников!")).toBeVisible();
    await expect(gifts.getByText("Тайный Санта")).toBeVisible();
  });

  test("анонимный вход в кабинет перенаправляет на страницу входа", async ({ page }) => {
    await mockApi(page, { me: "anonymous" });
    await page.goto("/me");

    await expect(page).toHaveURL(/\/enter\?next=%2Fme$/);
    await expect(page.getByRole("heading", { name: "Один шаг до подарка" })).toBeVisible();
  });

  test("выход из аккаунта возвращает на главную и снимает сессию", async ({ page }) => {
    const api = await mockApi(page, { me: "user" });
    await page.goto("/me");
    await expect(page.getByRole("heading", { name: "Привет, SnowFox" })).toBeVisible();

    await page.getByRole("button", { name: "Выйти из аккаунта" }).click();

    await expect(page).toHaveURL(/\/$/);
    expect(api.countRequests("POST", "/auth/logout")).toBe(1);
    expect(api.currentMe()).toBeNull();
    await expect(page.getByRole("link", { name: "Войти" })).toBeVisible();
  });

  test("ошибка загрузки истории показывается с кнопкой повтора", async ({ page }) => {
    await mockApi(page, { me: "user" });
    await page.route("**/api/v1/me/donations**", (route) =>
      route.fulfill({
        status: 500,
        contentType: "application/json",
        body: JSON.stringify({ error: { code: "internal", message: "Сервер недоступен", details: null } }),
      }),
    );
    await page.goto("/me");

    const donations = page.getByRole("region", { name: "Мои донаты" });
    await expect(donations.getByText("Не удалось загрузить донаты")).toBeVisible();
    await expect(donations.getByRole("button", { name: "Повторить" })).toBeVisible();
  });

  test("возврат с оплатой /me?payment показывает статус платежа", async ({ page }) => {
    const api = await mockApi(page, { me: "user" });
    const paymentId = api.addPendingPayment(50000);

    await page.goto(`/me?payment=${paymentId}`);

    await expect(page.getByRole("heading", { level: 2, name: "Подтверждение оплаты" })).toBeVisible();
    await expect(page.getByText("Ожидаем подтверждение оплаты…")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Привет, SnowFox" })).toBeVisible();

    api.confirmPayment(paymentId);

    await expect(page.getByText("Оплата прошла успешно")).toBeVisible({ timeout: 15_000 });
  });
});
