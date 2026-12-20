# Структура

```
santa/
├── backend/                       # FastAPI, SQLAlchemy async, Alembic, MCP
│   ├── pyproject.toml             # зависимости, ruff, mypy strict, pytest, пороги покрытия
│   ├── uv.lock                    # зафиксированные версии
│   ├── Dockerfile                 # multi-stage на python:3.12-slim, запуск от непривилегированного пользователя
│   ├── .dockerignore              # .venv, .env, кэши, тесты, *.pyc вне контекста сборки
│   ├── scripts/check_coverage.py  # пороги покрытия modules/payments и modules/accounts
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py                 # async-окружение, compare_type, понятная ошибка подключения
│   │   └── versions/              # миграции, начальная схема
│   ├── src/santa/
│   │   ├── main.py                # create_app: lifespan, модули, роуты, CORS, health, /ready, монтирование /mcp
│   │   ├── settings.py            # Settings из env (SANTA_*, CMS_*)
│   │   ├── backup/                # pg_dump -Fc, шифрование Fernet, манифест SHA-256, локальный том и S3, ротация, планировщик, CLI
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
│   │   │   ├── mcp.py             # обёртка инструментов: scopes, аудит и ошибки
│   │   │   ├── scopes.py          # разбор и проверка MCP-scopes
│   │   │   ├── middleware.py      # CSP/HSTS, лимит тела, rate limit, Bearer и Host для /mcp
│   │   │   ├── hub.py             # RealtimeHub в памяти с лимитами соединений
│   │   │   ├── ratelimit.py       # Redis Lua со скользящим окном, fail-open при сбое Redis, in-memory в dev
│   │   │   ├── session_cache.py   # in-memory кэш проверки сессии CMS
│   │   │   ├── pagination.py      # курсор
│   │   │   ├── queries.py         # поиск пользователя по контакту/ID/нику
│   │   │   ├── audit.py           # запись аудита из сервисов
│   │   │   ├── db.py              # Base, naming convention, engine, session factory
│   │   │   ├── logs.py            # structlog JSON, уровень из SANTA_LOG_LEVEL
│   │   │   └── time.py            # UTC-хелперы
│   │   ├── api/
│   │   │   └── deps.py            # сессия, текущий пользователь, админ, CSRF, rate limit
│   │   └── modules/               # каждый модуль: module.py + service/router/tools/schemas
│   │       ├── cms/               # CmsClient/HttpCmsClient/NullCmsClient, fake CMS, CmsTokenCipher, маппинг ошибок
│   │       ├── accounts/          # регистрация и вход через CMS, локальный профиль, сессии, /me
│   │       ├── payments/          # планы-номиналы CMS, подписка, статус опросом, фоновая сверка и отмена
│   │       ├── donations/         # донаты, жеребьёвка, история, полученные подарки
│   │       ├── atmosphere/        # очки, уровни, тикеты, шанс, /stats
│   │       ├── feed/              # лента, GET /gifts/{id}
│   │       ├── leaderboard/       # борды и фиксация
│   │       ├── prizes/            # розыгрыш и выплаты
│   │       ├── admin/             # админские эндпоинты и инструменты
│   │       ├── audit/             # журнал и GET /admin/audit
│   │       └── realtime/          # WS /ws и рассылка событий
│   └── tests/                     # pytest на реальном PostgreSQL (santa_test)
│       ├── conftest.py            # alembic upgrade head на тест, приложение с lifespan, клиент, FakeCmsClient
│       ├── fakes.py               # FakeCmsClient для тестов без сети
│       ├── support.py             # регистрация/вход через CMS, донат, статус, конфиг, админ
│       ├── test_backup.py         # шифрование, манифест, ротация, S3, CLI, планировщик, MCP backup_*
│       ├── test_backup_integration.py  # create/verify/restore на живом PostgreSQL
│       ├── test_ready.py          # /ready: Postgres, Redis, 503 not_ready
│       ├── test_logs.py           # structlog и SANTA_LOG_LEVEL
│       └── test_*.py              # сценарии spec.md, MCP, WS, CMS, безопасность, миграции, сид
├── docs/TZ.md                     # техническое задание (пишет docs-воркер)
├── docs/backup.md                 # настройка бэкапов, ключ, S3, восстановление, ротация, RPO/RTO
├── docs/deploy.md                 # выкат prod-стека, первый запуск, проверка, откат
├── docs/env.md                    # переменные окружения и обязательность в prod
├── docs/sitemap.md                # страницы фронтенда, title, H1, индексация
├── deploy/Caddyfile               # TLS-прокси prod-стека
├── frontend/                      # Next.js (пишет frontend-воркер)
├── openspec/                      # спецификация изменений
├── scripts/smoke.sh               # чистый запуск стека и проверка сид-данных
├── scripts/check-env-perms.sh     # проверка прав 600 у .env
├── .github/workflows/ci.yml       # backend, frontend, lighthouse, e2e
├── docker-compose.yml             # dev-стек: postgres, redis, migrate, seed (профиль dev), backend, frontend
├── docker-compose.prod.yml        # prod-стек: Caddy 80/443, сервисы только expose, без seed, backup с томом santa_backups
├── docker-compose.dokploy.yml     # Dokploy: Traefik в dokploy-network, без ports и Caddy, внешний Postgres, redis, migrate, backend, backup, frontend
├── Makefile                       # env, up, down, logs, smoke, test, lint, seed, demo, backup*
├── .env.example                   # пример окружения
├── ARCHITECTURE.md
├── STRUCTURE.md
├── MAP.md
├── MCP.md
└── README.md
```

Тесты бэкенда поднимают схему цепочкой `alembic upgrade head` в базе `santa_test` перед каждым тестом; продовая схема — только через Alembic.

## Frontend (Next.js, `frontend/`)

```
frontend/
├── Dockerfile                     # multi-stage, standalone, non-root, порт 3000
├── next.config.ts                 # заголовки безопасности и HSTS в production, output: standalone
├── lighthouserc.json              # бюджеты Lighthouse (mobile)
├── playwright.config.ts           # проекты ui (3400, моки) и e2e (3300, живой стек)
├── scripts/                       # build-scene-assets.py (фон/OG), assets/reference.png, mock-api.mjs (dev-мок)
├── public/bg/                     # AVIF/WebP сцены главной (десктоп и мобильный кроп), og.jpg
├── tests/                         # Playwright-спеки, фикстуры API, support/api.ts
└── src/
    ├── proxy.ts                   # CSP с nonce на запрос, x-nonce для серверных компонентов
    ├── app/                       # layout, провайдеры, страницы /, /enter, /me, /feed, /leaders, /admin, /donate/return, sitemap.ts, robots.ts, API-прокси с X-Forwarded-For
    ├── widgets/                   # home-landing, app-shell, atmosphere-banner, profile-cabinet, feed-view, leaders-view
    ├── features/                  # auth (email+пароль, guards), donate (номиналы, редирект, статус), admin (панели)
    ├── entities/                  # user, stats, leaderboard, feed, donation: типы, API, хуки, карточки
    └── shared/                    # api (клиент, query-ключи, серверный fetch), ws (live-provider), ui, lib
```
