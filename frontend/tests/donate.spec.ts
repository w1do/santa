import { expect, test } from "@playwright/test";

import { mockApi } from "./support/api";

test.describe("Донат через мок-чекаут", () => {
  test("оплата создаёт донат, подтверждает платёж и показывает успех", async ({ page }) => {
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

    await expect(page.getByRole("dialog", { name: "Тестовая оплата" })).toBeVisible();
    await expect(page.getByText("Это тестовая оплата: деньги не списываются.")).toBeVisible();
    await page.getByRole("button", { name: "Оплатить" }).click();

    await expect(page.getByText("Спасибо! Подарок отправлен")).toBeVisible();
    await expect(page.getByRole("dialog")).toHaveCount(0);

    const donation = api.requests.find((entry) => entry.method === "POST" && entry.path === "/donations");
    expect(donation?.body).toMatchObject({ amount_minor: 50000, message: "С наступающим!", outcome: "success" });
    expect(api.requests.some((entry) => entry.path === "/payments/pay_1/confirm")).toBe(true);
  });

  test("отклонение платежа показывает ошибку и не закрывает чек-аут", async ({ page }) => {
    const api = await mockApi(page, { me: "user" });
    await page.goto("/");
    const donate = page.getByRole("region", { name: "Внести донат" });

    await donate.getByLabel("Сумма доната, рублей").fill("300");
    await donate.getByRole("button", { name: "Поддержать" }).click();
    await page.getByRole("dialog", { name: "Внести донат" }).getByRole("button", { name: "Продолжить" }).click();

    await expect(page.getByRole("dialog", { name: "Тестовая оплата" })).toBeVisible();
    await page.getByRole("button", { name: "Отклонить" }).click();

    await expect(page.getByRole("alert").filter({ hasText: "Платёж отклонён" })).toBeVisible();
    await expect(page.getByRole("dialog", { name: "Тестовая оплата" })).toBeVisible();

    const donation = api.requests.find((entry) => entry.method === "POST" && entry.path === "/donations");
    expect(donation?.body).toMatchObject({ amount_minor: 30000, outcome: "fail" });
  });

  test("сумма меньше минимальной не открывает чек-аут", async ({ page }) => {
    await mockApi(page, { me: "user" });
    await page.goto("/");
    const donate = page.getByRole("region", { name: "Внести донат" });

    await donate.getByLabel("Сумма доната, рублей").fill("50");
    await donate.getByRole("button", { name: "Поддержать" }).click();

    await expect(donate.getByText(/Минимальный донат — 100\s?₽/)).toBeVisible();
    await expect(page.getByRole("dialog")).toHaveCount(0);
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
