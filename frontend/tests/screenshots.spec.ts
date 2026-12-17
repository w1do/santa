import { expect, test } from "@playwright/test";

import { mockApi } from "./support/api";

test.describe("Снимки экранов", () => {
  test("главная 1672×941 и 390×844", async ({ page, browser }) => {
    await mockApi(page, { me: "user" });
    await page.setViewportSize({ width: 1672, height: 941 });
    await page.goto("/");
    await expect(page.getByRole("region", { name: "Лидеры" }).getByText("DmitryFX")).toBeVisible();
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({ path: "tests/screenshots/home-1672x941.png" });

    const mobile = await browser.newPage({
      viewport: { width: 390, height: 844 },
      locale: "ru-RU",
      timezoneId: "Europe/Moscow",
    });
    await mockApi(mobile, { me: "user" });
    await mobile.goto("/");
    await expect(mobile.getByRole("region", { name: "Лидеры" }).getByText("DmitryFX")).toBeVisible();
    await mobile.evaluate(() => document.fonts.ready);
    await mobile.screenshot({ path: "tests/screenshots/home-390x844.png" });
    await mobile.screenshot({ path: "tests/screenshots/home-390x844-full.png", fullPage: true });
    await mobile.close();
  });

  test("внутренние страницы 1440×900", async ({ page }) => {
    await mockApi(page, { me: "admin" });
    await page.setViewportSize({ width: 1440, height: 900 });

    await page.goto("/me");
    await expect(page.getByRole("heading", { name: "Привет, AdminSanta" })).toBeVisible();
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({ path: "tests/screenshots/me-1440x900.png" });

    await page.goto("/leaders");
    await expect(page.getByRole("table", { name: "Лидерборд: По сумме" })).toBeVisible();
    await page.screenshot({ path: "tests/screenshots/leaders-1440x900.png" });

    await page.goto("/admin");
    await expect(page.getByRole("row", { name: /SnowFox/ })).toBeVisible();
    await page.screenshot({ path: "tests/screenshots/admin-1440x900.png" });
  });
});
