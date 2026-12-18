# Secret Santa 2027

Коллективный новогодний подарок: участники вносят донат деньгами, система случайно назначает получателя, топ-10 дарителей получает призы. Глобальная мета-игра «Атмосфера» даёт бонусы к тикетам и шансу получить подарок.

Монорепо: `backend/` — FastAPI + SQLAlchemy async + PostgreSQL + Redis + MCP, `frontend/` — Next.js. Вход и регистрация — по одноразовому коду на email или телефон, донат, подарок и очки начисляются только после подписанного вебхука платёжного провайдера. ТЗ лежит в `docs/TZ.md` и `openspec/`.

## Быстрый старт

```bash
make up
```

`make up` при отсутствии `.env` создаёт его из `.env.example` со случайными `SANTA_MCP_TOKEN`, `SANTA_PAYMENT_WEBHOOK_SECRET` и `POSTGRES_PASSWORD`, собирает образы, поднимает `postgres` и `redis`, применяет миграции (`migrate`), загружает сид-демо (`seed`), запускает `backend` и `frontend` и ждёт `/ready`. Секреты (`SANTA_MCP_TOKEN`, `POSTGRES_PASSWORD`, `SANTA_DATABASE_URL`, `SANTA_PAYMENT_WEBHOOK_SECRET`) задаются только в `.env`, в `docker-compose.yml` их нет. Если `frontend/Dockerfile` ещё нет, поднимается только backend-стек. Порты dev-стека привязаны к `127.0.0.1`, сервис `seed` включён только профилем `dev`. Контакт демо-админа задаётся явно: `SANTA_DEMO_ADMIN_CONTACT` или `SANTA_ADMIN_CONTACTS` (Makefile подставляет `demo-admin@santa.example` для dev-демо).

Адреса:

- Backend REST: `http://localhost:8300/api/v1`
- Backend health: `http://localhost:8300/health`, `http://localhost:8300/ready`
- MCP (Streamable HTTP): `http://localhost:8300/mcp`
- WebSocket: `ws://localhost:8300/api/v1/ws`
- Frontend: `http://localhost:3300`
- PostgreSQL: `localhost:5440`, база `santa`, логин/пароль `santa` из `.env`

## Прод-стек

`docker-compose.prod.yml` — отдельный контур для сервера: Caddy публикует только 80/443 и терминирует TLS, а `postgres`, `redis`, `backend` и `frontend` доступны только во внутренней сети (`expose`); сервиса `seed` нет. Перед запуском задайте сильные значения из `.env.example`: `POSTGRES_PASSWORD`, `SANTA_DATABASE_URL`, `SANTA_MCP_TOKEN`, `SANTA_CORS_ORIGINS`, `SANTA_TRUSTED_PROXIES`, `SANTA_MCP_ALLOWED_HOSTS`, `SANTA_MCP_SCOPES`, `SANTA_PAYMENT_WEBHOOK_SECRET`, `SANTA_PAYMENT_PROVIDER=http`, `SANTA_CONTACT_SENDER_URL`, `NEXT_PUBLIC_SITE_URL`, `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_WS_URL`. Compose сам выставляет `SANTA_ENV=prod`, `SANTA_COOKIE_SECURE=true`, `SANTA_HSTS=true` и `SANTA_DOCS_ENABLED=false`; небезопасные значения `Settings` останавливают старт backend.

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

Проверка конфигурации без запуска: `docker compose config --quiet` и `docker compose -f docker-compose.prod.yml config --quiet` с переданными переменными окружения.

## Команды

| Команда | Что делает |
|---|---|
| `make env` | Создать `.env` из `.env.example` с правами 600 и случайными `SANTA_MCP_TOKEN`, `SANTA_PAYMENT_WEBHOOK_SECRET`, `POSTGRES_PASSWORD` |
| `make up` | Сборка, запуск стека и ожидание `/ready` |
| `make down` | Остановить стек |
| `make logs` | Логи сервисов |
| `make test` | Поднять postgres, создать `santa_test`, прогнать pytest и проверить пороги покрытия (общий 85%, `modules/payments` и `modules/accounts` по 90%) |
| `make lint` | ruff, ruff format --check, mypy --strict; плюс lint/typecheck frontend, если есть `frontend/package.json` |
| `make seed` | Повторно запустить идемпотентный сид |
| `make demo` | Прогон сценария: регистрация с кодом → донат → dev-мок вебхука → жеребьёвка → атмосфера → лента → лидерборд → фиксация → розыгрыш → выплаты |
| `make smoke` | Чистый запуск: `down -v`, `make up`, проверка `/ready` 200, сид-данных в `/api/v1/stats` и `:3300` 200; стек остаётся поднятым |
| `make smoke-prod` | Проверка запущенного прод-стека через прокси (`SMOKE_PROD_URL`): `/docs`, `/redoc`, `/openapi.json` отвечают 404, на `/` есть HSTS и CSP |

Проверки бэкенда напрямую:

```bash
cd backend
uv sync
uv run ruff check . && uv run ruff format --check . && uv run mypy --strict src
SANTA_TEST_DATABASE_URL=postgresql+asyncpg://santa:santa@localhost:5440/santa_test uv run pytest -q
```

## Демо-доступы

- Демо-админ: контакт из `SANTA_DEMO_ADMIN_CONTACT` или `SANTA_ADMIN_CONTACTS` (явно, Makefile подставляет `demo-admin@santa.example`)
- Демо-участники: `demo1@santa.local` … `demo15@santa.local` с никами DmitryFX, AlexGame, Katyusha, DenisAI, DevMax, Den4ik, MaxPower и др.
- Вход и регистрация по коду: `POST /api/v1/auth/register` или `/auth/login` отвечают 202 `{"status": "code_sent"}`, сессия выдаётся только `POST /auth/verify` с кодом; в `dev` код пишет в лог backend `LogContactSender` и доступен через `GET /api/v1/auth/dev/code`, в `prod` — отправитель по `SANTA_CONTACT_SENDER_URL`.
- Платёж: `POST /api/v1/donations` создаёт платёж `pending`, донат, подарок и очки появляются только после подписанного вебхука `POST /api/v1/payments/webhook` (заголовок `X-Santa-Signature`, HMAC-SHA256 от `SANTA_PAYMENT_WEBHOOK_SECRET`).
- MCP: заголовок `Authorization: Bearer <SANTA_MCP_TOKEN из .env>`.

## CI

`.github/workflows/ci.yml` (проверка синтаксиса: `uvx --from actionlint-py actionlint .github/workflows/ci.yml`):

- `backend` — `uv sync --frozen`, `ruff check`, `ruff format --check`, `mypy --strict src`, `pytest -q` и `scripts/check_coverage.py` на сервисе `postgres:16` (база `santa_test`);
- `frontend` — `pnpm install --frozen-lockfile`, `lint`, `typecheck`, `build`, установка Chromium Playwright, `test:ui`;
- `lighthouse` — `make env`, `docker compose up -d --build`, ожидание `/ready` и `:3300`, затем `@lhci/cli autorun` с `frontend/lighthouserc.json`;
- `e2e` — `bash scripts/smoke.sh` (чистый запуск стека), установка Playwright и `pnpm test:e2e` против `http://localhost:3300`.

Локально те же шаги: `make lint`, `make test`, `make smoke`, `pnpm --dir frontend build && pnpm --dir frontend test:ui`, `pnpm --dir frontend exec lhci autorun`, `pnpm --dir frontend test:e2e`.

## Документация

- [ARCHITECTURE.md](ARCHITECTURE.md) — модули, реестр, события, сервисы, БД, переменные окружения
- [STRUCTURE.md](STRUCTURE.md) — дерево каталогов
- [MAP.md](MAP.md) — где лежит каждая функция
- [MCP.md](MCP.md) — инструменты MCP-сервера
- `docs/TZ.md` — техническое задание

## Frontend: запуск и проверки

```bash
pnpm --dir frontend install --frozen-lockfile
pnpm --dir frontend lint && pnpm --dir frontend typecheck
pnpm --dir frontend build
pnpm --dir frontend test:ui
pnpm --dir frontend test:e2e
```

- Страницы: `/` (лендинг), `/enter` (вход по коду подтверждения), `/me` (личный кабинет), `/feed` (публичная лента), `/leaders` (три борда), `/admin` (админка; 403 — экран «Нет доступа»).
- Для локальной разработки нужен backend на `http://localhost:8300`: `pnpm --dir frontend dev` поднимает фронт на 3000.
- `test:ui` запускает Playwright против prod-сборки на порту 3400 с моками API через `page.route` (перед запуском нужен `build`). `test:e2e` идёт на живой стек `http://localhost:3300` и пропускает спек, если backend недоступен.
- Вход в демо: админ с явным контактом из `SANTA_DEMO_ADMIN_CONTACT`/`SANTA_ADMIN_CONTACTS`, участники `demo1@santa.local` … `demo15@santa.local` (по коду подтверждения, вкладка «Уже участвую»; в dev код пишется в лог backend и доступен в `GET /api/v1/auth/dev/code`).
- Переменные: `BACKEND_URL` (по умолчанию `http://localhost:8300`, в docker — `http://backend:8000`), `NEXT_PUBLIC_WS_URL`, `NEXT_PUBLIC_SITE_URL`.
- `frontend/next.config.ts` в production отдаёт CSP и `Strict-Transport-Security` (в dev HSTS не выставляется); прокси `/api/v1` добавляет реальный адрес клиента в `X-Forwarded-For`.
- Lighthouse: поднять прод на 3300 и выполнить `CHROME_PATH=<chrome> pnpm --dir frontend lighthouse`; бюджеты и ассерты — `frontend/lighthouserc.json`. Скриншоты экранов Playwright кладёт в `frontend/tests/screenshots/` (не коммитятся).
- Ассеты фона пересобираются из референса скриптом `pnpm --dir frontend assets` (нужен PNG-референс в корне репозитория).
