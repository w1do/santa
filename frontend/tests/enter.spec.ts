import { expect, test } from "@playwright/test";

import { mockApi, TEST_EMAIL, TEST_PASSWORD } from "./support/api";

test.describe("Вход и регистрация по email и паролю", () => {
  test("регистрация ведёт в личный кабинет и не требует кода", async ({ page }) => {
    const api = await mockApi(page, { me: "anonymous" });
    await page.goto("/enter");

    await page.getByLabel("Ник").fill("TestSanta");
    await page.getByLabel("Email").fill("test@example.com");
    await page.getByLabel("Пароль").fill("secret123");
    await page.getByRole("button", { name: "Участвовать" }).click();

    await expect(page).toHaveURL(/\/me$/);
    await expect(page.getByRole("heading", { name: "Привет, TestSanta" })).toBeVisible();
    await expect(page.getByText("Santa #900")).toBeVisible();

    const register = api.requests.find((entry) => entry.path === "/auth/register");
    expect(register?.body).toEqual({ nickname: "TestSanta", email: "test@example.com", password: "secret123" });
    expect(api.countRequests("POST", "/auth/verify")).toBe(0);
    expect(api.currentMe()?.nickname).toBe("TestSanta");
  });

  test("вход по email и паролю переключает режим", async ({ page }) => {
    const api = await mockApi(page, { me: "anonymous" });
    await page.goto("/enter");

    await page.getByRole("button", { name: "Уже участвую" }).click();
    await expect(page.getByLabel("Ник")).toHaveCount(0);
    await page.getByLabel("Email").fill(TEST_EMAIL);
    await page.getByLabel("Пароль").fill(TEST_PASSWORD);
    await page.getByRole("button", { name: "Войти" }).click();

    await expect(page).toHaveURL(/\/me$/);
    await expect(page.getByRole("heading", { name: "Привет, SnowFox" })).toBeVisible();

    const login = api.requests.find((entry) => entry.path === "/auth/login");
    expect(login?.body).toEqual({ email: TEST_EMAIL, password: TEST_PASSWORD });
    expect(api.countRequests("POST", "/auth/verify")).toBe(0);
  });

  test("неверные данные показывают общую ошибку без подсказки о существовании аккаунта", async ({ page }) => {
    const api = await mockApi(page, { me: "anonymous" });
    await page.goto("/enter");

    await page.getByRole("button", { name: "Уже участвую" }).click();
    await page.getByLabel("Email").fill(TEST_EMAIL);
    await page.getByLabel("Пароль").fill("wrong-password");
    await page.getByRole("button", { name: "Войти" }).click();

    await expect(page.getByText("Неверный email или пароль")).toBeVisible();
    await expect(page).toHaveURL(/\/enter$/);

    await page.getByLabel("Email").fill("unknown@example.com");
    await page.getByLabel("Пароль").fill("another-password");
    await page.getByRole("button", { name: "Войти" }).click();

    await expect(page.getByText("Неверный email или пароль")).toBeVisible();
    await expect(page).toHaveURL(/\/enter$/);
    expect(api.countRequests("POST", "/auth/login")).toBe(2);
    expect(api.currentMe()).toBeNull();
  });

  test("занятый email показывается у поля", async ({ page }) => {
    const api = await mockApi(page, { me: "anonymous" });
    await page.goto("/enter");

    await page.getByLabel("Ник").fill("TestSanta");
    await page.getByLabel("Email").fill("taken@example.com");
    await page.getByLabel("Пароль").fill("secret123");
    await page.getByRole("button", { name: "Участвовать" }).click();

    await expect(page.getByText("Этот email уже участвует в игре — войдите в аккаунт")).toBeVisible();
    await expect(page.getByLabel("Email")).toHaveAttribute("aria-invalid", "true");
    expect(api.countRequests("POST", "/auth/register")).toBe(1);
    await expect(page).toHaveURL(/\/enter$/);
  });

  test("занятый ник показывается у поля", async ({ page }) => {
    const api = await mockApi(page, { me: "anonymous" });
    await page.goto("/enter");

    await page.getByLabel("Ник").fill("TakenNick");
    await page.getByLabel("Email").fill("new@example.com");
    await page.getByLabel("Пароль").fill("secret123");
    await page.getByRole("button", { name: "Участвовать" }).click();

    await expect(page.getByText("Этот ник уже занят, выберите другой")).toBeVisible();
    await expect(page.getByLabel("Ник")).toHaveAttribute("aria-invalid", "true");
    expect(api.countRequests("POST", "/auth/register")).toBe(1);
  });

  test("заблокированный аккаунт показывает понятную ошибку", async ({ page }) => {
    await mockApi(page, { me: "anonymous" });
    await page.goto("/enter");

    await page.getByRole("button", { name: "Уже участвую" }).click();
    await page.getByLabel("Email").fill("blocked@example.com");
    await page.getByLabel("Пароль").fill("any-password");
    await page.getByRole("button", { name: "Войти" }).click();

    await expect(page.getByText(/Аккаунт заблокирован/)).toBeVisible();
    await expect(page).toHaveURL(/\/enter$/);
  });

  test("слишком много попыток показывает 429-ошибку", async ({ page }) => {
    await mockApi(page, { me: "anonymous" });
    await page.goto("/enter");

    await page.getByRole("button", { name: "Уже участвую" }).click();
    await page.getByLabel("Email").fill("throttled@example.com");
    await page.getByLabel("Пароль").fill("any-password");
    await page.getByRole("button", { name: "Войти" }).click();

    await expect(page.getByText("Слишком много попыток — попробуйте позже")).toBeVisible();
  });

  test("недоступность CMS показывает 503-ошибку", async ({ page }) => {
    await mockApi(page, { me: "anonymous" });
    await page.goto("/enter");

    await page.getByRole("button", { name: "Уже участвую" }).click();
    await page.getByLabel("Email").fill("cms@example.com");
    await page.getByLabel("Пароль").fill("any-password");
    await page.getByRole("button", { name: "Войти" }).click();

    await expect(page.getByText("Сервис временно недоступен — попробуйте позже")).toBeVisible();
  });

  test("пустая форма не отправляется и показывает подсказки", async ({ page }) => {
    const api = await mockApi(page, { me: "anonymous" });
    await page.goto("/enter");

    await page.getByRole("button", { name: "Участвовать" }).click();

    await expect(page.getByText("Ник — от 2 до 32 символов")).toBeVisible();
    await expect(page.getByText("Укажите email")).toBeVisible();
    await expect(page.getByText("Введите пароль")).toBeVisible();
    expect(api.countRequests("POST", "/auth/")).toBe(0);
  });

  test("короткий пароль при регистрации не отправляется", async ({ page }) => {
    const api = await mockApi(page, { me: "anonymous" });
    await page.goto("/enter");

    await page.getByLabel("Ник").fill("TestSanta");
    await page.getByLabel("Email").fill("test@example.com");
    await page.getByLabel("Пароль").fill("short");
    await page.getByRole("button", { name: "Участвовать" }).click();

    await expect(page.getByText("Пароль — минимум 8 символов")).toBeVisible();
    expect(api.countRequests("POST", "/auth/")).toBe(0);
  });

  test("после входа возвращает на next-адрес", async ({ page }) => {
    await mockApi(page, { me: "anonymous" });
    await page.goto("/enter?next=%2Fadmin");

    await page.getByRole("button", { name: "Уже участвую" }).click();
    await page.getByLabel("Email").fill(TEST_EMAIL);
    await page.getByLabel("Пароль").fill(TEST_PASSWORD);
    await page.getByRole("button", { name: "Войти" }).click();

    await expect(page).toHaveURL(/\/admin$/);
    await expect(page.getByRole("heading", { name: "Нет доступа" })).toBeVisible();
  });
});
