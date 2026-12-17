# Структура

```
santa/
├── backend/                       # FastAPI, SQLAlchemy async, Alembic, MCP
│   ├── pyproject.toml             # зависимости, ruff, mypy strict, pytest
│   ├── uv.lock                    # зафиксированные версии
│   ├── Dockerfile                 # multi-stage на python:3.12-slim, запуск от непривилегированного пользователя
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py                 # async-окружение, compare_type, понятная ошибка подключения
│   │   └── versions/              # миграции, начальная схема
│   ├── src/santa/
│   │   ├── main.py                # create_app: lifespan, модули, роуты, CORS, health, /ready, монтирование /mcp
│   │   ├── settings.py            # Settings из env (SANTA_*)
│   │   ├── models.py              # общие ORM-модели всех модулей
│   │   ├── mcp_server.py          # сборка FastMCP и инструмента capabilities
│   │   ├── seed.py                # идемпотентный сид-демо
│   │   ├── demo.py                # сценарий прогона через REST
│   │   ├── core/
│   │   │   ├── app.py             # AppContext, ServiceRegistry
│   │   │   ├── module.py          # ModuleSpec и загрузка модулей
│   │   │   ├── contracts.py       # Protocol-контракты и общие дата-классы
│   │   │   ├── events.py          # EventBus и доменные события
│   │   │   ├── schemas.py         # общие Pydantic-модели ответов
│   │   │   ├── config.py          # конфиг БД, дефолты дат, расчёт фазы
│   │   │   ├── levels.py          # таблицы уровней FR-21/FR-40, формулы, доли призов
│   │   │   ├── errors.py          # AppError и обработчики ошибок
│   │   │   ├── security.py        # токены, cookie, хеширование
│   │   │   ├── mcp.py             # обёртка инструментов: аудит и ошибки
│   │   │   ├── middleware.py      # security-заголовки, Bearer-защита /mcp
│   │   │   ├── hub.py             # RealtimeHub в памяти
│   │   │   ├── ratelimit.py       # скользящее окно лимитов
│   │   │   ├── pagination.py      # курсор
│   │   │   ├── queries.py         # поиск пользователя по контакту/ID/нику
│   │   │   ├── audit.py           # запись аудита из сервисов
│   │   │   ├── db.py              # Base, naming convention, engine, session factory
│   │   │   ├── logs.py            # structlog JSON
│   │   │   └── time.py            # UTC-хелперы
│   │   ├── api/
│   │   │   └── deps.py            # сессия, текущий пользователь, админ, CSRF, rate limit
│   │   └── modules/               # каждый модуль: module.py + service/router/tools/schemas
│   │       ├── accounts/          # регистрация, вход, сессии, /me
│   │       ├── payments/          # провайдер и платежи, POST /payments/{id}/confirm
│   │       ├── donations/         # донаты, жеребьёвка, история, полученные подарки
│   │       ├── atmosphere/        # очки, уровни, тикеты, шанс, /stats
│   │       ├── feed/              # лента, GET /gifts/{id}
│   │       ├── leaderboard/       # борды и фиксация
│   │       ├── prizes/            # розыгрыш и выплаты
│   │       ├── admin/             # админские эндпоинты и инструменты
│   │       ├── audit/             # журнал и GET /admin/audit
│   │       └── realtime/          # WS /ws и рассылка событий
│   └── tests/                     # pytest на реальном PostgreSQL (santa_test)
│       ├── conftest.py            # схема на тест, приложение с lifespan, клиент
│       ├── support.py             # регистрация, вход, донат, конфиг, админ
│       └── test_*.py              # сценарии spec.md, MCP, WS, безопасность, сид
├── docs/TZ.md                     # техническое задание (пишет docs-воркер)
├── frontend/                      # Next.js (пишет frontend-воркер)
├── openspec/                      # спецификация изменений
├── scripts/smoke.sh               # чистый запуск стека и проверка сид-данных
├── .github/workflows/ci.yml       # backend, frontend, lighthouse, e2e
├── docker-compose.yml             # postgres, migrate, seed, backend, frontend
├── Makefile                       # env, up, down, logs, smoke, test, lint, seed, demo
├── .env.example                   # пример окружения
├── ARCHITECTURE.md
├── STRUCTURE.md
├── MAP.md
├── MCP.md
└── README.md
```

Тесты бэкенда создают схему из метаданных SQLAlchemy в базе `santa_test` перед каждым тестом; продовая схема — только через Alembic.

## Frontend (Next.js, `frontend/`)

```
frontend/
├── Dockerfile                     # multi-stage, standalone, non-root, порт 3000
├── next.config.ts                 # заголовки безопасности, output: standalone
├── lighthouserc.json              # бюджеты Lighthouse (mobile)
├── playwright.config.ts           # проекты ui (3400, моки) и e2e (3300, живой стек)
├── scripts/                       # build-scene-assets.py (фон/OG), mock-api.mjs (dev-мок)
├── public/bg/                     # AVIF/WebP сцены главной (десктоп и мобильный кроп), og.jpg
├── tests/                         # Playwright-спеки, фикстуры API, support/api.ts
└── src/
    ├── app/                       # layout, провайдеры, страницы /, /enter, /me, /feed, /leaders, /admin, API-прокси
    ├── widgets/                   # home-landing, app-shell, atmosphere-banner, profile-cabinet, feed-view, leaders-view
    ├── features/                  # auth (вход, guards), donate (диалог и мок-чекаут), admin (панели)
    ├── entities/                  # user, stats, leaderboard, feed, donation: типы, API, хуки, карточки
    └── shared/                    # api (клиент, query-ключи, серверный fetch), ws (live-provider), ui, lib
```
