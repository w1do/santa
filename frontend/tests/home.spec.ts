import { expect, test } from "@playwright/test";

import { mockApi } from "./support/api";

test.describe("Главная страница", () => {
  test("показывает сцену, карточки и данные с сервера", async ({ page }) => {
    await mockApi(page, { me: "user" });
    await page.goto("/");

    await expect(page.getByRole("heading", { level: 1, name: /Тайный\s+Санта/ })).toBeVisible();
    await expect(page.getByText("Подарки делают")).toBeVisible();

    const donate = page.getByRole("region", { name: "Внести донат" });
    await expect(donate.getByLabel("Сумма доната, рублей")).toHaveAttribute("placeholder", /От\s?100\s?₽/);
    await expect(donate.getByRole("button", { name: "Поддержать" })).toBeEnabled();

    await expect(page.getByText("Онлайн: 842")).toBeVisible();

    const leaders = page.getByRole("region", { name: "Лидеры" });
    await expect(leaders.getByText("DmitryFX")).toBeVisible();
    await expect(leaders.getByText("50 000 ₽")).toBeVisible();
    await expect(leaders.getByRole("link", { name: "Все участники" })).toHaveAttribute("href", "/leaders");

    const feed = page.getByRole("region", { name: "Кто кому подарил?" });
    await expect(feed.getByText("AlexGame")).toBeVisible();
    await expect(feed.getByText("Тайный получатель").first()).toBeVisible();
    await expect(feed.getByRole("link", { name: "Все подарки" })).toHaveAttribute("href", "/feed");

    const collected = page.getByRole("region", { name: "Собрано уже:" });
    await expect(collected.getByText(/248\s?750\s?₽/)).toBeVisible();
    await expect(collected.getByText("До цели: 1 000 000 ₽")).toBeVisible();
    await expect(collected.getByText(/Атмосфера · Уровень 3 «Тёплый вечер»/)).toBeVisible();

    await expect(page.getByText("До окончания игры:")).toBeVisible();
    await expect(page.getByRole("timer")).toBeVisible();

    const backdrop = page.locator('img[fetchpriority="high"]');
    await expect(backdrop).toHaveCount(1);
    await expect(backdrop).toHaveAttribute("alt", "");

    const jsonLd = await page.locator('script[type="application/ld+json"]').first().textContent();
    expect(jsonLd).toContain("WebSite");
  });

  test("аноним при донате уходит на вход", async ({ page }) => {
    await mockApi(page, { me: "anonymous" });
    await page.goto("/");

    await expect(page.getByRole("link", { name: "Войти" })).toBeVisible();
    await page.getByLabel("Сумма доната, рублей").fill("500");
    await page.getByRole("button", { name: "Поддержать" }).click();

    await expect(page).toHaveURL(/\/enter\?next=\/$/);
    await expect(page.getByRole("heading", { name: "Один шаг до подарка" })).toBeVisible();
  });

  test("кнопка «Подарить сюрприз» анонима ведёт на вход", async ({ page }) => {
    await mockApi(page, { me: "anonymous" });
    await page.goto("/");

    await expect(page.getByRole("link", { name: "Войти" })).toBeVisible();
    await page.getByRole("button", { name: "Подарить сюрприз" }).click();

    await expect(page).toHaveURL(/\/enter\?next=\/$/);
  });

  test("обновления по WebSocket меняют лидерборд, онлайн, сбор и показывают баннер уровня", async ({ page }) => {
    await mockApi(page, { me: "user" });
    await page.addInitScript(() => {
      type Listener = ((event: Event) => void) | null;

      class FakeWebSocket {
        static OPEN = 1;
        static CONNECTING = 0;
        static CLOSING = 2;
        static CLOSED = 3;
        readyState = 0;
        onopen: Listener = null;
        onmessage: Listener = null;
        onclose: Listener = null;
        onerror: Listener = null;
        url: string;

        constructor(url: string) {
          this.url = url;
          const store = window as unknown as { __fakeSockets?: FakeWebSocket[] };
          store.__fakeSockets = store.__fakeSockets ?? [];
          store.__fakeSockets.push(this);
          window.setTimeout(() => {
            this.readyState = 1;
            this.onopen?.(new Event("open"));
          }, 30);
        }

        send() {
          return undefined;
        }

        close() {
          this.readyState = 3;
        }
      }

      Object.defineProperty(window, "WebSocket", { value: FakeWebSocket, configurable: true });
    });
    await page.goto("/");
    await expect(page.getByRole("region", { name: "Лидеры" }).getByText("DmitryFX")).toBeVisible();
    await page.waitForFunction(() => {
      const store = window as unknown as { __fakeSockets?: unknown[] };

      return (store.__fakeSockets?.length ?? 0) > 0;
    });

    const push = (message: unknown) =>
      page.evaluate((payload) => {
        const store = window as unknown as {
          __fakeSockets?: { onmessage: ((event: MessageEvent) => void) | null }[];
        };
        const socket = store.__fakeSockets?.[store.__fakeSockets.length - 1];
        socket?.onmessage?.(new MessageEvent("message", { data: JSON.stringify(payload) }));
      }, message);

    await push({ type: "hello", online: 901 });
    await expect(page.getByText("Онлайн: 901")).toBeVisible();

    await push({
      type: "leaderboard",
      board: "amount",
      items: [
        {
          rank: 1,
          user: { nickname: "WebSocketSanta", public_id: "777", avatar_seed: "ws-santa", badge: "Маг подарков", level: 5 },
          total_minor: 9900000,
          gifts_count: 20,
          unique_recipients: 15,
          santa_index: 99000000,
        },
      ],
    });
    const leaders = page.getByRole("region", { name: "Лидеры" });
    await expect(leaders.getByText("WebSocketSanta")).toBeVisible();
    await expect(leaders.getByText(/99\s?000\s?₽/)).toBeVisible();

    await push({
      type: "feed",
      item: {
        id: 999,
        donor: { nickname: "FeedHero", public_id: "888", avatar_seed: "feed-hero", level: 4, badge: "Тёплый друг" },
        recipient: null,
        amount_minor: 250000,
        message: "Свежий подарок из сокета",
        created_at: "2026-12-17T21:00:00Z",
      },
    });
    const feed = page.getByRole("region", { name: "Кто кому подарил?" });
    await expect(feed.getByText("FeedHero")).toBeVisible();
    await expect(feed.getByText("Свежий подарок из сокета")).toBeVisible();

    await push({ type: "stats", data: { collected_minor: 30000000, goal_minor: 100000000, min_donation_minor: 10000, donors_count: 400, gifts_count: 500, online: 901, atmosphere: { points: 2000, level: 3, level_name: "Тёплый вечер", global_bonus: 0.15, current_threshold: 1500, next_threshold: 2600, progress: 0.5 }, phase: "active", dates: { donations_start: "2026-12-01T00:00:00Z", deadline: "2027-01-11T23:59:00Z", reveal_at: "2027-01-12T00:00:00Z", draw_at: "2027-01-12T00:10:00Z" }, server_time: "2026-12-17T21:00:00Z" } });
    const collected = page.getByRole("region", { name: "Собрано уже:" });
    await expect(collected.getByText(/300\s?000\s?₽/)).toBeVisible();

    await push({ type: "atmosphere_level", level: 4, name: "Сияние", global_bonus: 0.25 });
    await expect(page.getByText("Новый уровень атмосферы — 4")).toBeVisible();
    await expect(page.getByText(/«Сияние» · бонус к тикетам \+25%/)).toBeVisible();
  });
});

test.describe("Главная страница на мобильном", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("карточки складываются в колонку без горизонтальной прокрутки", async ({ page }) => {
    await mockApi(page, { me: "user" });
    await page.goto("/");

    const donate = page.getByRole("region", { name: "Внести донат" });
    const leaders = page.getByRole("region", { name: "Лидеры" });
    await expect(donate).toBeVisible();
    await expect(leaders).toBeVisible();

    const donateBox = await donate.boundingBox();
    const leadersBox = await leaders.boundingBox();
    expect(donateBox).not.toBeNull();
    expect(leadersBox).not.toBeNull();
    expect(leadersBox?.y ?? 0).toBeGreaterThan((donateBox?.y ?? 0) + (donateBox?.height ?? 0) - 1);

    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow).toBeLessThanOrEqual(1);

    const backdrop = page.locator('img[fetchpriority="high"]');
    const currentSrc = await backdrop.evaluate((element) => (element as HTMLImageElement).currentSrc);
    expect(currentSrc).toContain("scene-mobile");
  });
});
