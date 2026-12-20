# Тайный Санта 2027 — frontend

Next.js 16 (App Router), React 19, TypeScript strict, TanStack Query, Tailwind CSS 4. Серверные компоненты отдают данные `/stats`, `/leaderboard`, `/feed`, `/me`. Главная приходит готовым SSR-лендингом; TanStack Query, WebSocket и диалог доната подгружаются одним ленивым чанком после `load` (idle или первое взаимодействие), внутренние экраны получают провайдеры из `(app)/layout` и `/enter`.

## Команды

```bash
pnpm install --frozen-lockfile
pnpm dev            # http://localhost:3000, backend на http://localhost:8300
pnpm lint
pnpm typecheck
pnpm build
pnpm start          # http://localhost:3300
pnpm test:ui        # Playwright на 3400 с моками API, нужен build
pnpm test:e2e       # @e2e против живого стека http://localhost:3300
pnpm lighthouse     # Lighthouse CI по lighthouserc.json, приложение на 3300
pnpm assets         # пересобрать фон из PNG-референса в корне репозитория
```

## Окружение

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `BACKEND_URL` | `http://localhost:8300` | Куда проксирует `/api/v1/*` Route Handler и куда ходят серверные компоненты; в compose — `http://backend:8000` |
| `NEXT_PUBLIC_WS_URL` | `ws://localhost:8300/api/v1/ws` | WebSocket лидерборда, ленты и онлайна (собирается в бандл) |
| `NEXT_PUBLIC_SITE_URL` | `http://localhost:3300` | canonical, Open Graph, sitemap |

## Страницы

`/` — лендинг; `/enter` — вход и регистрация по email и паролю; `/me` — кабинет; `/feed` — лента; `/leaders` — три борда; `/admin` — админка (для не-админа экран «Нет доступа»).

## Тесты и скриншоты

- UI-тесты поднимают prod-сборку на 3400 с `BACKEND_URL=http://127.0.0.1:1` и полностью подменяют API через `page.route`; WebSocket в них отключён, отдельный тест подменяет его фейковым сокетом.
- `e2e.spec.ts` помечен `@e2e`, проверяет регистрацию и разделы на живом стеке и пропускается, если backend на 8300 недоступен.
- Скриншоты главной 1672×941, 1440×900, 768×1024 и 390×844 (и внутренних страниц 1440×900) сохраняются в `tests/screenshots/` и не коммитятся.
- `scripts/mock-api.mjs` — лёгкий мок backend для ручной проверки (`pnpm mock:api`), не для порта 8300 при поднятом живом стеке.
