# Карта: где что лежит

Все пути бэкенда — от `backend/src/santa/`. REST-эндпоинты — под префиксом `/api/v1`, MCP-инструменты — `/mcp`.

| Функция | Модуль | Файлы | REST | MCP |
|---|---|---|---|---|
| Регистрация с кодом | `accounts` | `modules/accounts/{service,router,tools,schemas,sender}.py` | `POST /auth/register` | `auth_register` |
| Вход по коду | `accounts` | `modules/accounts/{service,router,tools,sender}.py` | `POST /auth/login` | `auth_login` |
| Проверка кода и сессия | `accounts` | `modules/accounts/{service,router,tools,schemas}.py` | `POST /auth/verify` | `auth_verify` |
| Выход | `accounts` | `modules/accounts/{service,router,tools}.py` | `POST /auth/logout` | `auth_logout` |
| Личный кабинет | `accounts` | `modules/accounts/{service,router,tools}.py` | `GET /me` | `me_show` |
| Роли админов из env после подтверждения | `accounts` | `modules/accounts/{service,module}.py` | — | — |
| Создание платежа без исхода | `payments` | `modules/payments/{provider,service,router,module}.py` | `POST /donations` | `donations_create` |
| Вебхук платёжного провайдера | `payments` + `donations` | `modules/payments/{router,service,schemas}.py`, `modules/donations/service.py` | `POST /payments/webhook` | — |
| Dev-мок оплаты | `payments` | `modules/payments/{router,provider,tools}.py` | `POST /payments/dev/mock-webhook/{payment_id}` | `payments_mock_complete` (только dev) |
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
| WebSocket | `realtime` | `modules/realtime/{router,module,tools}.py`, `core/hub.py` | `WS /ws` | `realtime_status` |
| Фоновая фиксация и розыгрыш | `leaderboard`, `prizes` | задачи в `modules/*/module.py`, запуск в `main.py` | — | — |
| Ошибки и коды | ядро | `core/errors.py` | — | — |
| Аутентификация и CSRF | ядро | `api/deps.py`, `core/security.py`, `modules/accounts/router.py` | — | — |
| CSP/HSTS, лимит тела, rate limit | ядро | `core/middleware.py`, `core/ratelimit.py`, `api/deps.py` | — | — |
| MCP scopes, ротация и Host | ядро | `core/scopes.py`, `core/mcp.py`, `core/middleware.py` | `/mcp` | — |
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
- Вебхук платежей: `POST /api/v1/payments/webhook` с подписью `X-Santa-Signature` (HMAC-SHA256).
- Dev-мок платежа: `POST /api/v1/payments/dev/mock-webhook/{payment_id}?status=succeeded` и MCP `payments_mock_complete` только при `SANTA_ENV=dev`.
- Проверка покрытия: `backend/scripts/check_coverage.py` (пороги из `[tool.santa.coverage]` в `pyproject.toml`).

## Тесты по сценариям

| Сценарий | Файл |
|---|---|
| Регистрация, вход по коду, сессии, CSRF | `tests/test_auth.py`, `tests/test_accounts_extra.py` |
| Донаты, платёж, история, блокировка | `tests/test_donations.py`, `tests/test_donations_extra.py` |
| Вебхук: подпись, повторы, event_id | `tests/test_payments_webhook_edges.py` |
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
| Точки входа и отказ сида в prod | `tests/test_entrypoints.py` |
| Отключение модулей | `tests/test_modules.py` |
| Сид-демо | `tests/test_seed.py` |

## Frontend: где что лежит

| Функция | Где | API |
|---|---|---|
| Лендинг 1:1 по референсу | `frontend/src/widgets/home-landing/`, фон `frontend/public/bg/`, скрипт `frontend/scripts/build-scene-assets.py` | SSR `/stats`, `/leaderboard?board=amount&limit=5`, `/feed?limit=3` |
| Таймер до дедлайна и фазы | `frontend/src/widgets/home-landing/ui/hero-timer.tsx`, `frontend/src/widgets/home-landing/ui/countdown-ticker.tsx` | `/stats.dates`, `/stats.phase` |
| Форма доната и ожидание оплаты | `frontend/src/widgets/home-landing/ui/donate-card.tsx`, `frontend/src/widgets/home-landing/model/live-runtime.tsx`, `frontend/src/features/donate/` | `POST /donations` и вебхук `POST /payments/webhook` на backend |
| Вход по коду подтверждения | `frontend/src/features/auth/`, `frontend/src/app/enter/page.tsx` | `POST /auth/register`, `POST /auth/login`, `POST /auth/verify`, `POST /auth/logout` |
| Личный кабинет | `frontend/src/widgets/profile-cabinet/`, `frontend/src/app/(app)/me/page.tsx` | `/me`, `/me/donations`, `/me/gifts/received` |
| Публичная лента | `frontend/src/widgets/feed-view/`, `frontend/src/entities/feed/` | `GET /feed` (курсор) |
| Лидерборд и три борда | `frontend/src/widgets/leaders-view/`, `frontend/src/entities/leaderboard/` | `GET /leaderboard?board=…` |
| Админка | `frontend/src/features/admin/`, `frontend/src/app/(app)/admin/page.tsx` | `/admin/users`, `/admin/donations`, `/admin/config`, `/admin/results/freeze`, `/admin/draw`, `/admin/payouts`, `/admin/audit` |
| WebSocket и баннер уровня | `frontend/src/shared/ws/live-provider.tsx`, `frontend/src/shared/ui/level-up-banner.tsx` | WS `NEXT_PUBLIC_WS_URL` |
| Прокси `/api/v1` с `X-Forwarded-For` | `frontend/src/app/api/v1/[...path]/route.ts`, `frontend/src/shared/api/forwarded.ts` | `BACKEND_URL` |
| UI-тесты | `frontend/tests/*.spec.ts`, моки `frontend/tests/support/api.ts`, фикстуры `frontend/tests/fixtures/` | `page.route` |

Тесты frontend: `home.spec.ts`, `enter.spec.ts`, `donate.spec.ts`, `me.spec.ts`, `feed.spec.ts`, `leaders.spec.ts`, `admin.spec.ts`, `proxy-headers.spec.ts`, `webhook.spec.ts`, `screenshots.spec.ts` и `e2e.spec.ts` (метка `@e2e`, живой стек).
