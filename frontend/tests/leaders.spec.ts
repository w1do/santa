import { expect, test } from "@playwright/test";

import { mockApi } from "./support/api";

test.describe("Лидерборд", () => {
  test("переключает три борда и показывает фиксацию", async ({ page }) => {
    const api = await mockApi(page, { me: "user" });
    await page.goto("/leaders");

    await expect(page.getByRole("heading", { level: 1, name: "Лидеры" })).toBeVisible();
    await expect(page.getByRole("table", { name: "Лидерборд: По сумме" })).toBeVisible();
    await expect(page.getByText("Приём донатов идёт")).toBeVisible();

    await page.getByRole("tab", { name: "По количеству" }).click();
    await expect(page.getByRole("table", { name: "Лидерборд: По количеству" })).toBeVisible();
    expect(api.requests.some((entry) => entry.path === "/leaderboard" && entry.search.includes("board=count"))).toBe(true);

    await page.getByRole("tab", { name: "Santa-индекс" }).click();
    await expect(page.getByRole("table", { name: "Лидерборд: Santa-индекс" })).toBeVisible();
    await expect(page.getByText("Зафиксировано")).toBeVisible();
    expect(api.requests.some((entry) => entry.path === "/leaderboard" && entry.search.includes("board=santa_index"))).toBe(true);
  });

  test("ошибка загрузки борда предлагает повтор", async ({ page }) => {
    await mockApi(page, { me: "user" });
    await page.route("**/api/v1/leaderboard**", (route) =>
      route.fulfill({
        status: 503,
        contentType: "application/json",
        body: JSON.stringify({ error: { code: "internal", message: "Сервис недоступен", details: null } }),
      }),
    );
    await page.goto("/leaders");

    await expect(page.getByText("Не удалось загрузить лидерборд")).toBeVisible();
    await expect(page.getByRole("button", { name: "Повторить" })).toBeVisible();
  });
});
