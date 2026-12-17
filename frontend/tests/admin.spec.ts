import { expect, test } from "@playwright/test";

import { mockApi } from "./support/api";

test.describe("Админка", () => {
  test("блокировка участника требует причину и подтверждение", async ({ page }) => {
    const api = await mockApi(page, { me: "admin" });
    await page.goto("/admin");

    await expect(page.getByRole("heading", { level: 1, name: "Админка" })).toBeVisible();
    const row = page.getByRole("row", { name: /SnowFox/ });
    await expect(row.getByText("Активен")).toBeVisible();

    await row.getByRole("button", { name: "Заблокировать" }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog.getByRole("heading", { name: "Заблокировать SnowFox?" })).toBeVisible();

    const confirm = dialog.getByRole("button", { name: "Заблокировать" });
    await expect(confirm).toBeDisabled();
    await dialog.getByLabel("Причина блокировки").fill("Дубликат аккаунта");
    await expect(confirm).toBeEnabled();
    await confirm.click();

    await expect(page.getByText("SnowFox заблокирован")).toBeVisible();
    const request = api.requests.find((entry) => entry.method === "POST" && entry.path === "/admin/users/482/block");
    expect(request?.body).toEqual({ reason: "Дубликат аккаунта" });
    await expect(page.getByRole("row", { name: /SnowFox/ }).getByText("Заблокирован")).toBeVisible();
  });

  test("поиск пользователей отправляет запрос с параметром", async ({ page }) => {
    const api = await mockApi(page, { me: "admin" });
    await page.goto("/admin");

    await page.getByLabel("Поиск пользователей").fill("Mistake");
    await page.getByRole("button", { name: "Найти" }).click();

    await expect(page.getByRole("row", { name: /MistakeMaker/ })).toBeVisible();
    await expect(page.getByRole("row", { name: /SnowFox/ })).toHaveCount(0);
    expect(api.requests.some((entry) => entry.path === "/admin/users" && entry.search.includes("search=Mistake"))).toBe(true);
  });

  test("разблокировка проходит через диалог подтверждения", async ({ page }) => {
    const api = await mockApi(page, { me: "admin" });
    await page.goto("/admin");

    const row = page.getByRole("row", { name: /MistakeMaker/ });
    await row.getByRole("button", { name: "Разблокировать" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByRole("button", { name: "Разблокировать" }).click();

    await expect(page.getByText("MistakeMaker разблокирован")).toBeVisible();
    expect(api.requests.some((entry) => entry.method === "POST" && entry.path === "/admin/users/483/unblock")).toBe(true);
    await expect(page.getByRole("row", { name: /MistakeMaker/ }).getByText("Активен")).toBeVisible();
  });

  test("конфиг: кнопка «Сейчас» и сохранение дат в UTC", async ({ page }) => {
    const api = await mockApi(page, { me: "admin" });
    await page.goto("/admin");

    await page.getByRole("tab", { name: "Конфиг" }).click();
    await expect(page.locator("#config-deadline")).toHaveValue("2027-01-12T02:59");
    await expect(page.locator("#config-donations_start")).toHaveValue("2026-12-01T03:00");
    await expect(page.locator("#config-goal")).toHaveValue("1000000");

    await page.getByRole("button", { name: "Сейчас" }).first().click();
    const startValue = await page.locator("#config-donations_start").inputValue();
    expect(startValue.startsWith(String(new Date().getFullYear()))).toBe(true);

    await page.getByRole("button", { name: "Сохранить конфигурацию" }).click();
    await expect(page.getByText("Конфигурация сохранена")).toBeVisible();

    const put = api.requests.find((entry) => entry.method === "PUT" && entry.path === "/admin/config");
    expect(put?.body).toMatchObject({
      deadline: "2027-01-11T23:59:00.000Z",
      reveal_at: "2027-01-12T00:00:00.000Z",
      draw_at: "2027-01-12T00:10:00.000Z",
      prize_fund_share: 0.3,
      goal_minor: 100000000,
      min_donation_minor: 10000,
    });
    expect(Math.abs(Date.parse(String(put?.body?.donations_start)) - Date.now())).toBeLessThan(120_000);
  });

  test("фиксация и розыгрыш идут через подтверждение, повторный розыгрыш запрещён", async ({ page }) => {
    const api = await mockApi(page, { me: "admin" });
    await page.goto("/admin");

    await page.getByRole("tab", { name: "Розыгрыш и выплаты" }).click();
    await expect(page.getByText("Моковая выплата").first()).toBeVisible();

    await page.getByRole("button", { name: "Зафиксировать результаты" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Зафиксировать" }).click();
    await expect(page.getByText("Результаты зафиксированы")).toBeVisible();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(api.countRequests("POST", "/admin/results/freeze")).toBe(1);

    await page.getByRole("button", { name: "Провести розыгрыш" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Провести розыгрыш" }).click();
    await expect(page.getByText("Розыгрыш проведён")).toBeVisible();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(api.countRequests("POST", "/admin/draw")).toBe(1);

    await page.getByRole("button", { name: "Провести розыгрыш" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Провести розыгрыш" }).click();
    await expect(page.getByRole("alert").filter({ hasText: "Розыгрыш уже проведён" }).first()).toBeVisible();
  });

  test("вкладка «Аудит» показывает журнал действий", async ({ page }) => {
    await mockApi(page, { me: "admin" });
    await page.goto("/admin");

    await page.getByRole("tab", { name: "Аудит" }).click();
    await expect(page.getByText("config_updated")).toBeVisible();
    await expect(page.getByText("user_blocked")).toBeVisible();
    await expect(page.getByText("Дубликат аккаунта")).toBeVisible();
  });

  test("обычный участник не видит админку и админских запросов", async ({ page }) => {
    const api = await mockApi(page, { me: "user" });
    await page.goto("/admin");

    await expect(page.getByRole("heading", { name: "Нет доступа" })).toBeVisible();
    expect(api.countRequests("GET", "/admin")).toBe(0);
    expect(api.countRequests("POST", "/admin")).toBe(0);
  });
});
