import { expect, test } from "@playwright/test";

import { mockApi } from "./support/api";

test.describe("Донат через мок-оплату", () => {
  test("оплата создаёт донат, ждёт вебхук и показывает успех", async ({ page }) => {
    const api = await mockApi(page, { me: "user" });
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

    await expect(page.getByRole("dialog", { name: "Ожидаем подтверждение оплаты" })).toBeVisible();
    await expect(page.getByRole("status").filter({ hasText: "Ожидаем подтверждение оплаты" })).toBeVisible();

    const donation = api.requests.find((entry) => entry.method === "POST" && entry.path === "/donations");
    expect(donation?.body).toEqual({ amount_minor: 50000, message: "С наступающим!" });
    expect(api.requests.some((entry) => entry.path.startsWith("/payments/"))).toBe(false);

    api.confirmPayment("pay_1");

    await expect(page.getByText("Спасибо! Подарок отправлен")).toBeVisible();
    await expect(page.getByRole("dialog")).toHaveCount(0);
  });

  test("таймаут ожидания показывает понятное сообщение", async ({ page }) => {
    await mockApi(page, { me: "user" });
    await page.goto("/");
    const donate = page.getByRole("region", { name: "Внести донат" });

    await donate.getByLabel("Сумма доната, рублей").fill("300");
    await donate.getByRole("button", { name: "Поддержать" }).click();
    const dialog = page.getByRole("dialog", { name: "Внести донат" });
    await expect(dialog).toBeVisible();
    await page.clock.install();
    await dialog.getByRole("button", { name: "Продолжить" }).click();

    await expect(page.getByRole("dialog", { name: "Ожидаем подтверждение оплаты" })).toBeVisible();
    await page.clock.fastForward(121_000);

    await expect(page.getByText("Оплата пока не подтверждена")).toBeVisible();
    await expect(page.getByRole("button", { name: "Проверить ещё раз" })).toBeVisible();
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
