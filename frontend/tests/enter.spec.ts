import { expect, test, type Page } from "@playwright/test";

import { mockApi, TEST_OTP } from "./support/api";

async function submitCode(page: Page, code = TEST_OTP) {
  await page.getByLabel("Код из сообщения").fill(code);
  await page.getByRole("button", { name: "Подтвердить" }).click();
}

test.describe("Вход в один клик", () => {
  test("регистрация по email ведёт в личный кабинет", async ({ page }) => {
    const api = await mockApi(page, { me: "anonymous" });
    await page.goto("/enter");

    await page.getByLabel("Ник").fill("TestSanta");
    await page.getByLabel("Email или телефон").fill("test@example.com");
    await page.getByRole("button", { name: "Участвовать" }).click();

    await expect(page.getByText("Код подтверждения отправлен на")).toBeVisible();
    await expect(page.getByText("test@example.com")).toBeVisible();
    await submitCode(page);

    await expect(page).toHaveURL(/\/me$/);
    await expect(page.getByRole("heading", { name: "Привет, TestSanta" })).toBeVisible();
    await expect(page.getByText("Santa #900")).toBeVisible();

    const register = api.requests.find((entry) => entry.path === "/auth/register");
    expect(register?.body).toMatchObject({ nickname: "TestSanta", email: "test@example.com" });
    expect(register?.body?.phone).toBeUndefined();
    const verify = api.requests.find((entry) => entry.path === "/auth/verify");
    expect(verify?.body).toEqual({ contact: "test@example.com", code: TEST_OTP });
  });

  test("вход по телефону переключает режим и отправляет phone", async ({ page }) => {
    const api = await mockApi(page, { me: "anonymous" });
    await page.goto("/enter");

    await page.getByRole("button", { name: "Уже участвую" }).click();
    await expect(page.getByLabel("Ник")).toHaveCount(0);
    await page.getByLabel("Email или телефон").fill("+7 900 123-45-67");
    await page.getByRole("button", { name: "Войти" }).click();

    await expect(page.getByText("Код подтверждения отправлен на")).toBeVisible();
    await submitCode(page);

    await expect(page).toHaveURL(/\/me$/);
    const login = api.requests.find((entry) => entry.path === "/auth/login");
    expect(login?.body).toEqual({ phone: "+79001234567" });
    const verify = api.requests.find((entry) => entry.path === "/auth/verify");
    expect(verify?.body).toEqual({ contact: "+79001234567", code: TEST_OTP });
  });

  test("занятый контакт показывается у поля", async ({ page }) => {
    const api = await mockApi(page, { me: "anonymous" });
    await page.goto("/enter");

    await page.getByLabel("Ник").fill("TestSanta");
    await page.getByLabel("Email или телефон").fill("taken@example.com");
    await page.getByRole("button", { name: "Участвовать" }).click();

    await expect(page.getByText(/уже участвует в игре/)).toBeVisible();
    expect(api.countRequests("POST", "/auth/register")).toBe(1);
    await expect(page).toHaveURL(/\/enter$/);
    await expect(page.getByLabel("Код из сообщения")).toHaveCount(0);
  });

  test("занятый ник показывается у поля", async ({ page }) => {
    await mockApi(page, { me: "anonymous" });
    await page.goto("/enter");

    await page.getByLabel("Ник").fill("TakenNick");
    await page.getByLabel("Email или телефон").fill("new@example.com");
    await page.getByRole("button", { name: "Участвовать" }).click();

    await expect(page.getByText(/ник уже занят/)).toBeVisible();
  });

  test("неизвестный контакт при входе даёт понятную ошибку", async ({ page }) => {
    await mockApi(page, { me: "anonymous" });
    await page.goto("/enter");

    await page.getByRole("button", { name: "Уже участвую" }).click();
    await page.getByLabel("Email или телефон").fill("unknown@example.com");
    await page.getByRole("button", { name: "Войти" }).click();

    await expect(page.getByText("Код подтверждения отправлен на")).toBeVisible();
    await submitCode(page);

    await expect(page.getByText(/Участник с таким контактом не найден/)).toBeVisible();
    await expect(page).toHaveURL(/\/enter$/);
  });

  test("неверный код показывается у поля и не пускает в кабинет", async ({ page }) => {
    const api = await mockApi(page, { me: "anonymous" });
    await page.goto("/enter");

    await page.getByLabel("Ник").fill("TestSanta");
    await page.getByLabel("Email или телефон").fill("test@example.com");
    await page.getByRole("button", { name: "Участвовать" }).click();
    await expect(page.getByText("Код подтверждения отправлен на")).toBeVisible();

    await submitCode(page, "000000");

    await expect(page.getByText("Неверный или истёкший код")).toBeVisible();
    await expect(page).toHaveURL(/\/enter$/);
    expect(api.countRequests("POST", "/auth/verify")).toBe(1);
  });

  test("пустая форма не отправляется и показывает подсказки", async ({ page }) => {
    const api = await mockApi(page, { me: "anonymous" });
    await page.goto("/enter");

    await page.getByRole("button", { name: "Участвовать" }).click();

    await expect(page.getByText("Ник — от 2 до 32 символов")).toBeVisible();
    await expect(page.getByText("Укажите email или телефон")).toBeVisible();
    expect(api.countRequests("POST", "/auth/")).toBe(0);
  });

  test("после входа возвращает на next-адрес", async ({ page }) => {
    await mockApi(page, { me: "anonymous" });
    await page.goto("/enter?next=%2Fadmin");

    await page.getByRole("button", { name: "Уже участвую" }).click();
    await page.getByLabel("Email или телефон").fill("snowfox@example.com");
    await page.getByRole("button", { name: "Войти" }).click();

    await expect(page.getByText("Код подтверждения отправлен на")).toBeVisible();
    await submitCode(page);

    await expect(page).toHaveURL(/\/admin$/);
    await expect(page.getByRole("heading", { name: "Нет доступа" })).toBeVisible();
  });
});
