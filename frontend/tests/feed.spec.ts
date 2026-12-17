import { expect, test } from "@playwright/test";

import { mockApi } from "./support/api";

test.describe("Публичная лента", () => {
  test("показывает подарки и догружает следующую страницу", async ({ page }) => {
    const api = await mockApi(page, { me: "user" });
    await page.goto("/feed");

    await expect(page.getByRole("heading", { level: 1, name: "Лента подарков" })).toBeVisible();
    await expect(page.getByText("С наступающим!")).toBeVisible();
    await expect(page.getByText("Тайный получатель").first()).toBeVisible();

    await page.getByRole("button", { name: "Загрузить ещё" }).click();
    await expect(page.getByText("MaxPower")).toBeVisible();
    await expect(page.getByText("Это все подарки")).toBeVisible();
    expect(api.requests.some((entry) => entry.path === "/feed" && entry.search.includes("cursor=c2"))).toBe(true);
  });

  test("пустая лента показывает пустое состояние", async ({ page }) => {
    await mockApi(page, { me: "user" });
    await page.route("**/api/v1/feed**", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ items: [], next_cursor: null }) }),
    );
    await page.goto("/feed");

    await expect(page.getByText("Подарков пока нет")).toBeVisible();
  });

  test("ошибка сети показывается пользователю", async ({ page }) => {
    await mockApi(page, { me: "user" });
    await page.route("**/api/v1/feed**", (route) =>
      route.fulfill({
        status: 500,
        contentType: "application/json",
        body: JSON.stringify({ error: { code: "internal", message: "Сервер недоступен", details: null } }),
      }),
    );
    await page.goto("/feed");

    await expect(page.getByText("Не удалось загрузить ленту")).toBeVisible();
    await expect(page.getByRole("button", { name: "Повторить" })).toBeVisible();
  });
});
