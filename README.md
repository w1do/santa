# Secret Santa 2027

Коллективный новогодний подарок: участники вносят донат деньгами, система случайно назначает получателя, топ-10 дарителей получает призы. Глобальная мета-игра «Атмосфера» даёт бонусы к тикетам и шансу получить подарок.

Монорепо: `backend/` — FastAPI + SQLAlchemy async + PostgreSQL + Redis + MCP, `frontend/` — Next.js. Вход и регистрация — через headless CMS по email и паролю, донат оформляется подпиской на план-номинал CMS; донат, подарок и очки появляются только после подтверждённого статуса CMS `succeeded`/`active`. ТЗ лежит в `docs/TZ.md` и `openspec/`.

## Быстрый старт

```bash
make up
```

`make up` при отсутствии `.env` создаёт его из `.env.example` со случайными `SANTA_MCP_TOKEN`, `SANTA_CMS_TOKEN_KEY` и `POSTGRES_PASSWORD`, собирает образы, поднимает `postgres` и `redis`, применяет миграции (`migrate`), загружает сид-демо (`seed`), запускает `backend` и `frontend` и ждёт `/ready`. Секреты (`SANTA_MCP_TOKEN`, `SANTA_CMS_TOKEN_KEY`, `CMS_API_KEY`, `POSTGRES_PASSWORD`, `SANTA_DATABASE_URL`) задаются только в `.env`, в `docker-compose.yml` их нет. Если `frontend/Dockerfile` ещё нет, поднимается только backend-стек. Порты dev-стека привязаны к `127.0.0.1`, сервис `seed` включён только профилем `dev`. Контакт демо-админа задаётся явно: `SANTA_DEMO_ADMIN_CONTACT` или `SANTA_ADMIN_CONTACTS` (Makefile подставляет `demo-admin@santa.example` для dev-демо).

Адреса:

- Backend REST: `http://localhost:8300/api/v1`
- Backend health: `http://localhost:8300/health`, `http://localhost:8300/ready`
- MCP (Streamable HTTP): `http://localhost:8300/mcp`
- WebSocket: `ws://localhost:8300/api/v1/ws`
- Frontend: `http://localhost:3300`
- PostgreSQL: `localhost:5440`, база `santa`, логин/пароль `santa` из `.env`

## Прод-стек

`docker-compose.prod.yml` — отдельный контур для сервера: Caddy публикует только 80/443 и терминирует TLS, а `postgres`, `redis`, `backend`, `backup` и `frontend` доступны только во внутренней сети (`expose`); сервиса `seed` нет. Перед запуском задайте сильные значения из `.env.example`: `POSTGRES_PASSWORD`, `SANTA_DATABASE_URL`, `SANTA_MCP_TOKEN`, `SANTA_CORS_ORIGINS`, `SANTA_TRUSTED_PROXIES`, `SANTA_MCP_ALLOWED_HOSTS`, `SANTA_MCP_SCOPES`, `CMS_API`, `CMS_ID`, `CMS_API_KEY`, `SANTA_CMS_TOKEN_KEY`, `SANTA_PAYMENT_RETURN_URL`, `NEXT_PUBLIC_SITE_URL`, `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_WS_URL`, `SANTA_BACKUP_KEY`. Compose сам выставляет `SANTA_ENV=prod`, `SANTA_COOKIE_SECURE=true`, `SANTA_HSTS=true` и `SANTA_DOCS_ENABLED=false`; небезопасные значения `Settings` останавливают старт backend. Цены планов-номиналов и их состав требуют отдельного подтверждения человека; планы заводятся оператором в CMS.

Порядок первого запуска, проверка, обновление и откат — в [docs/deploy.md](docs/deploy.md), описание переменных — в [docs/env.md](docs/env.md).

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

Для Dokploy есть `docker-compose.dokploy.yml`: без Caddy и `ports`, наружу только Traefik, Postgres отдельным сервисом Dokploy. Порядок выката, домены и пути — в [docs/deploy.md](docs/deploy.md#dokploy).

Проверка конфигурации без запуска: `docker compose config --quiet` и `docker compose -f docker-compose.prod.yml config --quiet` с переданными переменными окружения. Страницы фронтенда и их индексация — в [docs/sitemap.md](docs/sitemap.md).

## Команды

| Команда | Что делает |
|---|---|
| `make env` | Создать `.env` из `.env.example` с правами 600 и случайными `SANTA_MCP_TOKEN`, `SANTA_CMS_TOKEN_KEY`, `POSTGRES_PASSWORD` |
| `make up` | Сборка, запуск стека и ожидание `/ready` |
| `make down` | Остановить стек |
| `make logs` | Логи сервисов |
| `make test` | Поднять postgres, создать `santa_test`, прогнать pytest и проверить пороги покрытия (общий 85%, `modules/payments` и `modules/accounts` по 90%) |
| `make lint` | ruff, ruff format --check, mypy --strict; плюс lint/typecheck frontend, если есть `frontend/package.json` |
| `make seed` | Повторно запустить идемпотентный сид |
| `make demo` | Прогон сценария: регистрация/вход через CMS → донат (подписка CMS) → подтверждение статуса → жеребьёвка → атмосфера → лента → лидерборд → фиксация → розыгрыш → выплаты |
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

- Демо-админ: email из `SANTA_DEMO_ADMIN_CONTACT` или `SANTA_ADMIN_CONTACTS` (явно, Makefile подставляет `demo-admin@santa.example`)
- Демо-участники: `demo1@santa.local` … `demo15@santa.local` с никами DmitryFX, AlexGame, Katyusha, DenisAI, DevMax, Den4ik, MaxPower и др.; сид создаёт локальные профили для ленты и лидерборда, вход в них идёт через CMS
- Вход и регистрация: `POST /api/v1/auth/register {nickname, email, password}` и `POST /api/v1/auth/login {email, password}` вызывают CMS visitor auth и отвечают 200 `{user}`; сессия — HttpOnly cookie `santa_session` и CSRF-cookie `santa_csrf`, токен CMS хранится только на сервере в зашифрованном виде и проверяется через CMS `GET /api/v1/auth/me`
- Платёж: `POST /api/v1/donations` с необязательным `Idempotency-Key` и `return_url?` сопоставляет сумму с активным планом CMS, создаёт подписку и возвращает `redirect_url`; донат, подарок и очки появляются только после подтверждения CMS `succeeded`/`active` (локальный статус `paid`, проверка через `GET /api/v1/payments/{public_id}/status` и фоновую сверку)
- MCP: заголовок `Authorization: Bearer <SANTA_MCP_TOKEN из .env>`.

## CI

`.github/workflows/ci.yml` (проверка синтаксиса: `uvx --from actionlint-py actionlint .github/workflows/ci.yml`):

- `backend` — `uv sync --frozen`, `ruff check`, `ruff format --check`, `mypy --strict src`, установка `postgresql-client-16`, `pytest -q` и `scripts/check_coverage.py` на сервисе `postgres:16` (база `santa_test`);
- `frontend` — `pnpm install --frozen-lockfile`, `pnpm audit --prod`, `lint`, `typecheck`, `build`, установка Chromium Playwright, `test:ui`;
- `prod-config` — `docker compose -f docker-compose.prod.yml config --quiet`, `docker compose -f docker-compose.dokploy.yml config --quiet` и старт `Settings` в `prod` с окружением из compose;
- `pip-audit` — экспорт зависимостей backend и `uvx pip-audit`;
- `lighthouse` — `make env`, `docker compose up -d --build`, ожидание `/ready` и `:3300`, затем `@lhci/cli autorun` с `frontend/lighthouserc.json`;
- `e2e` — `bash scripts/smoke.sh` (чистый запуск стека), установка Playwright и `pnpm test:e2e` против `http://localhost:3300`.

Локально те же шаги: `make lint`, `make test`, `make smoke`, `pnpm --dir frontend build && pnpm --dir frontend test:ui`, `pnpm --dir frontend exec lhci autorun`, `pnpm --dir frontend test:e2e`.

## Документация

- [ARCHITECTURE.md](ARCHITECTURE.md) — модули, реестр, события, сервисы, БД, переменные окружения
- [STRUCTURE.md](STRUCTURE.md) — дерево каталогов
- [MAP.md](MAP.md) — где лежит каждая функция
- [MCP.md](MCP.md) — инструменты MCP-сервера
- [docs/deploy.md](docs/deploy.md) — выкат prod-стека, первый запуск, проверка, откат
- [docs/env.md](docs/env.md) — все переменные окружения, обязательность в prod
- [docs/sitemap.md](docs/sitemap.md) — страницы фронтенда, title, H1, индексация
- [docs/backup.md](docs/backup.md) — резервное копирование, восстановление и проверка
- [docs/TZ.md](docs/TZ.md) — техническое задание

## Frontend: запуск и проверки

```bash
pnpm --dir frontend install --frozen-lockfile
pnpm --dir frontend lint && pnpm --dir frontend typecheck
pnpm --dir frontend build
pnpm --dir frontend test:ui
pnpm --dir frontend test:e2e
```

- Страницы: `/` (лендинг), `/enter` (вход и регистрация по email и паролю), `/me` (личный кабинет), `/feed` (публичная лента), `/leaders` (три борда), `/admin` (админка; 403 — экран «Нет доступа»).
- Для локальной разработки нужен backend на `http://localhost:8300`: `pnpm --dir frontend dev` поднимает фронт на 3000.
- `test:ui` запускает Playwright против prod-сборки на порту 3400 с моками API через `page.route` (перед запуском нужен `build`). `test:e2e` идёт на живой стек `http://localhost:3300` и пропускает спек, если backend недоступен.
- Вход в демо: админ с явным контактом из `SANTA_DEMO_ADMIN_CONTACT`/`SANTA_ADMIN_CONTACTS`, участники `demo1@santa.local` … `demo15@santa.local`; вход и регистрация — по email и паролю через CMS.
- Переменные: `BACKEND_URL` (по умолчанию `http://localhost:8300`, в docker — `http://backend:8000`, в Dokploy — `http://santa-backend:8000`), `NEXT_PUBLIC_WS_URL`, `NEXT_PUBLIC_SITE_URL`.
- CSP с nonce на каждый запрос формирует `frontend/src/proxy.ts` (Next.js proxy): заголовок уходит в ответ и в запрос как `x-nonce`. `frontend/next.config.ts` держит остальные заголовки (`X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`, `Permissions-Policy`) и `Strict-Transport-Security` в production (в dev HSTS не выставляется). Прокси `/api/v1` добавляет реальный адрес клиента в `X-Forwarded-For`.
- Lighthouse: поднять прод на 3300 и выполнить `CHROME_PATH=<chrome> pnpm --dir frontend lighthouse`; бюджеты и ассерты — `frontend/lighthouserc.json`. Скриншоты экранов Playwright кладёт в `frontend/tests/screenshots/` (не коммитятся).
- Ассеты фона пересобираются из референса скриптом `pnpm --dir frontend assets` (нужен PNG-референс в корне репозитория).

## Лицензия

Проприетарная лицензия, все права защищены: [LICENSE](LICENSE). Разрешение на использование — только письмом на info@w1do.ru.
