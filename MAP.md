# Карта: где что лежит

Все пути бэкенда — от `backend/src/santa/`. REST-эндпоинты — под префиксом `/api/v1`, MCP-инструменты — `/mcp`.

| Функция | Модуль | Файлы | REST | MCP |
|---|---|---|---|---|
| Регистрация через CMS | `accounts` | `modules/accounts/{service,router,tools,schemas}.py`, `modules/cms/client.py` | `POST /auth/register` | `auth_register` |
| Вход через CMS | `accounts` | `modules/accounts/{service,router,tools}.py`, `modules/cms/client.py` | `POST /auth/login` | `auth_login` |
| Сессия и профиль | `accounts` | `modules/accounts/{service,router,tools,schemas}.py` | `GET /me` | `me_show` |
| Выход | `accounts` | `modules/accounts/{service,router,tools}.py` | `POST /auth/logout` | `auth_logout` |
| Роли админов по email | `accounts` | `modules/accounts/{service,module}.py` | — | — |
| Создание доната через подписку CMS | `payments` + `donations` | `modules/payments/{service,router,schemas}.py`, `modules/donations/service.py`, `modules/cms/client.py` | `POST /donations` | `donations_create` |
| Подтверждение статуса платежа | `payments` | `modules/payments/{service,router}.py`, `modules/cms/client.py` | `GET /payments/{public_id}/status` | — |
| Фоновая сверка и отмена подписки | `payments` | `modules/payments/{service,module}.py`, `main.py` | — | — |
| Создание доната | `donations` | `modules/donations/{service,router,tools,schemas}.py` | `POST /donations` | `donations_create` |
| История донатов | `donations` | `modules/donations/{service,router,tools}.py` | `GET /me/donations` | `me_donations` |
| Полученные подарки | `donations` | `modules/donations/{service,router,tools}.py` | `GET /me/gifts/received` | `me_gifts_received` |
| Жеребьёвка и отложенное назначение | `donations` | `modules/donations/service.py`, `modules/donations/module.py` | — | — |
| Атмосфера, уровни, тикеты, шанс | `atmosphere` | `modules/atmosphere/service.py`, `core/levels.py` | `GET /stats` | `stats_show`, `atmosphere_levels` |
| Публичная лента | `feed` | `modules/feed/{service,router,tools}.py` | `GET /feed` | `feed_list` |
| Подарок и тайна дарителя | `feed` | `modules/feed/service.py` | `GET /gifts/{gift_id}` | `gifts_show` |
| Лидерборд | `leaderboard` | `modules/leaderboard/{service,router,tools}.py` | `GET /leaderboard` | `leaderboard_show` |
| Фиксация результатов | `leaderboard` + `admin` | `modules/leaderboard/service.py`, `modules/admin/router.py` | `POST /admin/results/freeze` | `admin_results_freeze` |
| Розыгрыш | `prizes` + `admin` | `modules/prizes/service.py`, `modules/admin/{service,router,tools}.py` | `POST /admin/draw` | `admin_draw` |
| Выплаты | `prizes` | `modules/prizes/{service,tools}.py`, `GET /admin/payouts` в `admin` | `GET /admin/payouts` | `payouts_list` |
| Пользователи и блокировки | `admin` | `modules/admin/{service,router,tools,schemas}.py` | `GET /admin/users`, `POST /admin/users/{id}/block`, `POST /admin/users/{id}/unblock` | `admin_users_list`, `admin_user_block`, `admin_user_unblock` |
| Все донаты | `admin` | `modules/admin/{service,router,tools}.py` | `GET /admin/donations` | `admin_donations_list` |
| Конфиг дат и фонда | `admin` | `modules/admin/{service,router,tools}.py`, `core/config.py` | `GET /admin/config`, `PUT /admin/config` | `admin_config_show`, `admin_config_update` |
| Аудит | `audit` | `modules/audit/{service,router,tools}.py` | `GET /admin/audit` | `audit_list` |
| Резервное копирование и восстановление БД | `backup` | `backup/{service,manifest,crypto,storage,rotation,schedule,cli}.py` | CLI `python -m santa.backup` | `backup_create`, `backup_list`, `backup_restore` |
| WebSocket | `realtime` | `modules/realtime/{router,module,tools}.py`, `core/hub.py` | `WS /ws` | `realtime_status` |
| Фоновая сверка платежей, фиксация и розыгрыш | `payments`, `leaderboard`, `prizes` | задачи в `modules/*/module.py`, запуск в `main.py` | — | — |
| Проверка готовности `/ready` | ядро | `main.py` (Postgres, Redis) | `GET /ready` | — |
| Логирование по `SANTA_LOG_LEVEL` | ядро | `core/logs.py` | — | — |
| Ошибки и коды | ядро | `core/errors.py` | — | — |
| Аутентификация и CSRF | ядро | `api/deps.py`, `core/security.py`, `modules/accounts/router.py` | — | — |
| CSP/HSTS, лимит тела, rate limit | ядро | `core/middleware.py`, `core/ratelimit.py`, `api/deps.py` | — | — |
| MCP scopes (включая `backup.manage`), ротация и Host | ядро | `core/scopes.py`, `core/mcp.py`, `core/middleware.py` | `/mcp` | — |
| Очистка истёкших auth-записей | `accounts` | `modules/accounts/{module,service}.py` | — | — |
| Миграции | — | `backend/alembic/versions/` | — | — |
| Сид-демо | — | `seed.py` | — | — |
| Демо-сценарий | — | `demo.py` | — | — |

## Точки входа

- ASGI: `santa.main:create_app` (factory), `uvicorn santa.main:create_app --factory`.
- MCP: `santa.mcp_server.build_mcp_server`, смонтирован на `/mcp` с Bearer-проверкой `McpAuthMiddleware`.
- Сид: `python -m santa.seed`.
- Демо: `python -m santa.demo` или `make demo`.
- Миграции: `alembic -c alembic.ini upgrade head` (сервис `migrate` в compose).
- Резервное копирование: `python -m santa.backup create|list|restore|verify|rotate|daemon|health`; сервис `backup` в `docker-compose.prod.yml`, том `santa_backups`.
- CMS-клиент: `backend/src/santa/modules/cms/` (`client.py`, `crypto.py`, `mapping.py`; `CmsClient`, `HttpCmsClient`, `NullCmsClient`; `FakeCmsClient` в `backend/tests/fakes.py`); вызовы только server-to-server с `X-Api-Key` и visitor Bearer.
- Платежи: `POST /api/v1/donations` (необязательный `Idempotency-Key`, `return_url?`) → `POST /api/v1/pay/subscriptions`, статус — `GET /api/v1/payments/{public_id}/status` и фоновая сверка `GET /api/v1/pay/subscriptions`.
- Проверка покрытия: `backend/scripts/check_coverage.py` (пороги из `[tool.santa.coverage]` в `pyproject.toml`).

## Тесты по сценариям

| Сценарий | Файл |
|---|---|
| Регистрация и вход через CMS, сессии, CSRF | `tests/test_auth.py`, `tests/test_accounts_extra.py` |
| Донаты, платёж, история, блокировка | `tests/test_payments_cms.py`, `tests/test_donations.py`, `tests/test_donations_extra.py` |
| Клиент CMS: заголовки, ретраи, 429, 401 | `tests/test_cms_client.py` |
| CSRF для cookie-сессий | `tests/test_csrf.py` |
| Жеребьёвка, отложенное назначение, секретность, пережеребьёвка | `tests/test_draw.py` |
| Атмосфера, уровни, тикеты, шанс, cap | `tests/test_atmosphere.py` |
| Лента, пагинация, раскрытие | `tests/test_feed.py` |
| Лидерборд, порог, фиксация | `tests/test_leaderboard.py` |
| Админка, поиск, конфиг, аудит | `tests/test_admin.py` |
| Розыгрыш, доли, 409, выплаты | `tests/test_prizes.py` |
| Фоновые задачи | `tests/test_background.py` |
| WebSocket и его лимиты | `tests/test_ws.py`, `tests/test_ws_limits.py` |
| MCP tools/call, scopes и ротация | `tests/test_mcp.py`, `tests/test_mcp_scopes.py` |
| Инъекции, CORS, заголовки, настройки, 413 | `tests/test_security.py` |
| Rate limit, доверенные прокси, Redis, docs | `tests/test_ratelimit.py` |
| Параллельные донаты, целостность, N+1 | `tests/test_parallel_donations.py`, `tests/test_data_integrity.py`, `tests/test_query_count.py` |
| Миграции Alembic | `tests/test_migrations.py` |
| Шифрование, манифест, ротация, S3, CLI и планировщик бэкапов | `tests/test_backup.py` |
| Бэкап на живом PostgreSQL: create, verify, restore во временную БД, сверка строк | `tests/test_backup_integration.py` |
| `/ready`: Postgres, Redis, 503 `not_ready`, пропуск Redis без настройки | `tests/test_ready.py` |
| Логи structlog и уровень из `SANTA_LOG_LEVEL` | `tests/test_logs.py` |
| Точки входа и отказ сида в prod | `tests/test_entrypoints.py` |
| Отключение модулей | `tests/test_modules.py` |
| Сид-демо | `tests/test_seed.py` |

## Frontend: где что лежит

| Функция | Где | API |
|---|---|---|
| Лендинг 1:1 по референсу | `frontend/src/widgets/home-landing/`, фон `frontend/public/bg/`, скрипт `frontend/scripts/build-scene-assets.py` | SSR `/stats`, `/leaderboard?board=amount&limit=5`, `/feed?limit=3` |
| Таймер до дедлайна и фазы | `frontend/src/widgets/home-landing/ui/hero-timer.tsx`, `frontend/src/widgets/home-landing/ui/countdown-ticker.tsx` | `/stats.dates`, `/stats.phase` |
| Форма доната, редирект и статус оплаты | `frontend/src/widgets/home-landing/ui/donate-card.tsx`, `frontend/src/widgets/home-landing/model/live-runtime.tsx`, `frontend/src/features/donate/`, `frontend/src/app/(app)/me/page.tsx` | `POST /donations` с `Idempotency-Key`, `GET /payments/{public_id}/status` |
| Вход и регистрация | `frontend/src/features/auth/`, `frontend/src/app/enter/page.tsx` | `POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `GET /me` |
| Личный кабинет | `frontend/src/widgets/profile-cabinet/`, `frontend/src/app/(app)/me/page.tsx` | `/me`, `/me/donations`, `/me/gifts/received` |
| Публичная лента | `frontend/src/widgets/feed-view/`, `frontend/src/entities/feed/` | `GET /feed` (курсор) |
| Лидерборд и три борда | `frontend/src/widgets/leaders-view/`, `frontend/src/entities/leaderboard/` | `GET /leaderboard?board=…` |
| Админка | `frontend/src/features/admin/`, `frontend/src/app/(app)/admin/page.tsx` | `/admin/users`, `/admin/donations`, `/admin/config`, `/admin/results/freeze`, `/admin/draw`, `/admin/payouts`, `/admin/audit` |
| WebSocket и баннер уровня | `frontend/src/shared/ws/live-provider.tsx`, `frontend/src/shared/ui/level-up-banner.tsx` | WS `NEXT_PUBLIC_WS_URL` |
| Прокси `/api/v1` с `X-Forwarded-For` | `frontend/src/app/api/v1/[...path]/route.ts`, `frontend/src/shared/api/forwarded.ts` | `BACKEND_URL` |
| CSP с nonce на запрос | `frontend/src/proxy.ts` | заголовок `x-nonce` |
| Заголовки безопасности и HSTS | `frontend/next.config.ts` | — |
| UI-тесты | `frontend/tests/*.spec.ts`, моки `frontend/tests/support/api.ts`, фикстуры `frontend/tests/fixtures/` | `page.route` |

Тесты frontend: `home.spec.ts`, `enter.spec.ts`, `donate.spec.ts`, `donate-return.spec.ts`, `me.spec.ts`, `feed.spec.ts`, `leaders.spec.ts`, `admin.spec.ts`, `proxy-headers.spec.ts`, `screenshots.spec.ts` и `e2e.spec.ts` (метка `@e2e`, живой стек); сценарии оплаты — редирект и возврат по статусу.

## Документация

- `docker-compose.dokploy.yml` — стек для Dokploy: Traefik без Caddy и `ports`, внешний Postgres, домены и пути (`/` на `frontend:3000`, `/api/v1/ws` и `/mcp` на `backend:8000`) — в [docs/deploy.md](docs/deploy.md#dokploy)
- [docs/deploy.md](docs/deploy.md) — выкат prod-стека, первый запуск, проверка, откат
- [docs/env.md](docs/env.md) — переменные окружения и обязательность в prod
- [docs/sitemap.md](docs/sitemap.md) — страницы фронтенда, title, H1, индексация
- [docs/backup.md](docs/backup.md) — резервное копирование, восстановление, ротация
- [docs/TZ.md](docs/TZ.md) — техническое задание
