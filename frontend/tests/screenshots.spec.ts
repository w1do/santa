import { expect, test } from "@playwright/test";

import { mockApi } from "./support/api";

test.describe("Снимки экранов", () => {
  test("главная на контрольных размерах", async ({ page, browser }) => {
    await mockApi(page, { me: "user" });

    for (const [width, height] of [
      [1672, 941],
      [1440, 900],
      [1920, 1080],
      [1280, 1024],
      [2560, 1080],
      [768, 1024],
    ] as const) {
      await page.setViewportSize({ width, height });
      await page.goto("/");
      await expect(page.getByRole("region", { name: "Лидеры" }).getByText("DmitryFX")).toBeVisible();
      await expect(page.getByRole("link", { name: /Личный кабинет/ })).toBeVisible();
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({ path: `tests/screenshots/home-${width}x${height}.png` });
    }

    const mobile = await browser.newPage({
      viewport: { width: 390, height: 844 },
      locale: "ru-RU",
      timezoneId: "Europe/Moscow",
    });
    await mockApi(mobile, { me: "user" });
    await mobile.goto("/");
    await expect(mobile.getByRole("region", { name: "Лидеры" }).getByText("DmitryFX")).toBeVisible();
    await expect(mobile.getByRole("link", { name: /Личный кабинет/ })).toBeVisible();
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
