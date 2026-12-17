import { expect, type APIResponse, test } from "@playwright/test";

test("регистрация и личный кабинет на живом стеке @e2e", async ({ page, request }) => {
  let stats: APIResponse | null = null;

  try {
    stats = await request.get("http://localhost:8300/api/v1/stats");
  } catch (error) {
    if (!(error instanceof Error)) {
      throw error;
    }
  }

  test.skip(!stats || !stats.ok(), "Живой стек не запущен: backend на localhost:8300 недоступен");

  const nickname = `E2E${Date.now().toString().slice(-7)}`;
  const email = `${nickname.toLowerCase()}@example.com`;

  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: /Тайный\s+Санта/ })).toBeVisible();
  await expect(page.getByText("Собрано уже:")).toBeVisible();

  await page.goto("/enter");
  await page.getByLabel("Ник").fill(nickname);
  await page.getByLabel("Email или телефон").fill(email);
  await page.getByRole("button", { name: "Участвовать" }).click();

  await expect(page).toHaveURL(/\/me$/);
  await expect(page.getByRole("heading", { name: `Привет, ${nickname}` })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Мои донаты" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Мои подарки" })).toBeVisible();

  await page.goto("/leaders");
  await expect(page.getByRole("heading", { level: 1, name: "Лидеры" })).toBeVisible();

  await page.goto("/feed");
  await expect(page.getByRole("heading", { level: 1, name: "Лента подарков" })).toBeVisible();
});
