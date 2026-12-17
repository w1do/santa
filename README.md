# Secret Santa 2027

Коллективный новогодний подарок: участники вносят донат деньгами, система случайно назначает получателя, топ-10 дарителей получает призы. Глобальная мета-игра «Атмосфера» даёт бонусы к тикетам и шансу получить подарок.

Монорепо: `backend/` — FastAPI + SQLAlchemy async + PostgreSQL + MCP, `frontend/` — Next.js. ТЗ лежит в `docs/TZ.md` и `openspec/`.

## Быстрый старт

```bash
cp .env.example .env
make up
```

`make up` собирает образы, поднимает `postgres`, применяет миграции (`migrate`), загружает сид-демо (`seed`), запускает `backend` и ждёт `/ready`. Если `frontend/Dockerfile` ещё нет, поднимается только backend-стек.

Адреса:

- Backend REST: `http://localhost:8300/api/v1`
- Backend health: `http://localhost:8300/health`, `http://localhost:8300/ready`
- MCP (Streamable HTTP): `http://localhost:8300/mcp`
- WebSocket: `ws://localhost:8300/api/v1/ws`
- Frontend: `http://localhost:3300`
- PostgreSQL: `localhost:5440`, база `santa`, логин/пароль `santa` из `.env`

## Команды

| Команда | Что делает |
|---|---|
| `make up` | Сборка, запуск стека и ожидание `/ready` |
| `make down` | Остановить стек |
| `make logs` | Логи сервисов |
| `make test` | Поднять postgres, создать `santa_test` и прогнать pytest |
| `make lint` | ruff, ruff format --check, mypy --strict; плюс lint/typecheck frontend, если есть `frontend/package.json` |
| `make seed` | Повторно запустить идемпотентный сид |
| `make demo` | Прогон сценария: регистрация → донат → подтверждение → жеребьёвка → атмосфера → лента → лидерборд → фиксация → розыгрыш → выплаты |

Проверки бэкенда напрямую:

```bash
cd backend
uv sync
uv run ruff check . && uv run ruff format --check . && uv run mypy --strict src
SANTA_TEST_DATABASE_URL=postgresql+asyncpg://santa:santa@localhost:5440/santa_test uv run pytest -q
```

## Демо-доступы

- Демо-админ: `admin@santa.local` (роль Admin выдаётся из `SANTA_ADMIN_CONTACTS`)
- Демо-участники: `demo1@santa.local` … `demo15@santa.local` с никами DmitryFX, AlexGame, Katyusha, DenisAI, DevMax, Den4ik, MaxPower и др.
- Вход без пароля: `POST /api/v1/auth/login` с `email` или `phone`.
- MCP: заголовок `Authorization: Bearer <SANTA_MCP_TOKEN из .env>`.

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

- Страницы: `/` (лендинг), `/enter` (вход в один клик), `/me` (личный кабинет), `/feed` (публичная лента), `/leaders` (три борда), `/admin` (админка; 403 — экран «Нет доступа»).
- Для локальной разработки нужен backend на `http://localhost:8300`: `pnpm --dir frontend dev` поднимает фронт на 3000.
- `test:ui` запускает Playwright против prod-сборки на порту 3400 с моками API через `page.route` (перед запуском нужен `build`). `test:e2e` идёт на живой стек `http://localhost:3300` и пропускает спек, если backend недоступен.
- Вход в демо: админ `admin@santa.local`, участники `demo1@santa.local` … `demo15@santa.local` (без пароля, вкладка «Уже участвую»).
- Переменные: `BACKEND_URL` (по умолчанию `http://localhost:8300`, в docker — `http://backend:8000`), `NEXT_PUBLIC_WS_URL`, `NEXT_PUBLIC_SITE_URL`.
- Lighthouse: поднять прод на 3300 и выполнить `CHROME_PATH=<chrome> pnpm --dir frontend lighthouse`; бюджеты и ассерты — `frontend/lighthouserc.json`. Скриншоты экранов Playwright кладёт в `frontend/tests/screenshots/` (не коммитятся).
- Ассеты фона пересобираются из референса скриптом `pnpm --dir frontend assets` (нужен PNG-референс в корне репозитория).
