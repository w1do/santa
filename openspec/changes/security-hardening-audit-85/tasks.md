# Tasks

## P0. Критические уязвимости

### 1. Платёж и вебхук (пункт 1)
- [x] 1.1 Убрать `outcome` из `backend/src/santa/modules/donations/schemas.py`, `router.py`, `service.py::create` и MCP `donations_create`; обновить форму доната и типы фронтенда
- [x] 1.2 Переписать `PaymentProvider` и `MockPaymentProvider`: создание платежа без исхода, `verify_webhook` с HMAC-SHA256 и `hmac.compare_digest`; `MockPaymentProvider` разрешить только при `SANTA_ENV=dev`
- [x] 1.3 Добавить `POST /api/v1/payments/webhook` с сырым телом, проверкой подписи, блокировкой платежа (`SELECT ... FOR UPDATE`) и идемпотентностью по `provider_event_id`
- [x] 1.4 Удалить `POST /api/v1/payments/{payment_id}/confirm` и MCP `payments_confirm`; в dev оставить `POST /api/v1/payments/dev/mock-webhook/{payment_id}` и MCP `payments_mock_complete`, проводящие подписанное событие через общий обработчик
- [x] 1.5 Перенести создание доната, подарка, очков и аудита в обработку вебхука `paid`; `failed` и `pending` не создают донат, подарок и очки
- [x] 1.6 Добавить в `Settings` `env`, `payment_provider`, `payment_webhook_secret` (≥32, обязателен в prod) и запрет мока в prod
- [x] 1.7 Добавить миграцию `payments.provider_event_id`, FK `donations.payment_id → payments.id` и тесты: подделка подписи, повтор, гонка двух вебхуков, клиентский `outcome`, мок в prod, отсутствие доната до вебхука
- [x] 1.8 Обновить `demo.py` и Playwright-сценарий на dev-мок вебхука

### 2. Вход без пароля (пункт 2)
- [x] 2.1 Добавить таблицу `auth_challenges` и `users.contact_verified_at` миграцией Alembic
- [x] 2.2 Реализовать создание 6-значного кода, хэширование, TTL (`SANTA_AUTH_CODE_TTL_SECONDS`), лимит попыток (`SANTA_AUTH_CODE_MAX_ATTEMPTS`), паузу (`SANTA_AUTH_CODE_RESEND_SECONDS`) и инвалидацию прежних челленджей
- [x] 2.3 Переписать `POST /auth/register`, `POST /auth/login` на выдачу челленджа и `POST /auth/verify` на выдачу сессии только после кода; удалить `session_token` из `AuthResponse` и тел ответов
- [x] 2.4 Добавить `ContactSender`: `LogContactSender` для dev с dev-эндпоинтом `GET /api/v1/auth/dev/code`, `SmtpContactSender` для email, SMS-адаптер; валидация prod-настроек и запрет `log`
- [x] 2.5 Перевести MCP `auth_register` и `auth_login` на челлендж без токена, добавить `auth_verify`; обновить `MCP.md`
- [x] 2.6 Переписать экран `/enter` и `features/auth` на ввод кода подтверждения; обновить Playwright UI/E2E
- [x] 2.7 Добавить тесты OTP-потока: верный код, неверный, исчерпание попыток, истёкший код, повторная отправка, отсутствие сессии без кода, отсутствие кода в `audit_log`

### 3. Seed-админ (пункт 3)
- [x] 3.1 Запретить `backend/src/santa/seed.py` при `SANTA_ENV != dev` до подключения к БД
- [x] 3.2 Перевести compose-сервис `seed` в профиль `dev` и убрать его из `docker-compose.prod.yml`
- [x] 3.3 Убрать дефолт `admin@santa.local` из `seed.py`, `demo.py`, `.env.example` и compose; требовать явный `SANTA_DEMO_ADMIN_CONTACT` или `SANTA_ADMIN_CONTACTS` и отклонять предсказуемый контакт
- [x] 3.4 Помечать контакты, созданные dev-сидом, подтверждёнными; добавить тесты запуска сида в prod и без явного контакта

### 4. ensure_admins (пункт 4)
- [x] 4.1 Выдавать `is_admin` в `AccountService.ensure_admins` только при `contact_verified_at IS NOT NULL` и контакте из `SANTA_ADMIN_CONTACTS`; снимать флаг у неподтверждённых
- [x] 4.2 Вызывать `ensure_admins` на старте и сразу после подтверждения контакта в `verify`
- [x] 4.3 Добавить тесты: неподтверждённый админ получает 403, после подтверждения роль и доступ появляются, чужой контакт роль не получает

## P1. Высокие риски

### 5. Rate limit за прокси (пункт 5)
- [x] 5.1 В `frontend/src/app/api/v1/[...path]/route.ts` выставлять `X-Forwarded-For` из клиентского адреса доверенного прокси и не пробрасывать клиентский заголовок
- [x] 5.2 В `backend/src/santa/api/deps.py::client_key` доверять `X-Forwarded-For` только от `SANTA_TRUSTED_PROXIES`, обходить цепочку справа налево; в prod требовать непустой список
- [x] 5.3 Реализовать Redis-лимитер (атомарный Lua, скользящее окно, `PEXPIRE`) с ключом `santa:rl:<bucket>:<id>` и in-memory fallback только в dev
- [x] 5.4 Добавить `SANTA_REDIS_URL` в dev/prod compose (сервис `redis` без публикации порта), в `Settings` и prod-валидацию
- [x] 5.5 Добавить `backend/tests/test_ratelimit.py`: общий лимит двух воркеров, fallback в dev, отказ prod без Redis, доверенный и недоверенный `X-Forwarded-For`, 429 с `Retry-After`

### 6. Lost update (пункт 6)
- [x] 6.1 Переписать `AtmosphereService.award` на `INSERT ... ON CONFLICT DO NOTHING` + атомарный `UPDATE ... RETURNING` для `atmosphere_state.total_points` и `users.personal_points` в одной транзакции
- [x] 6.2 Вычислять уровни по возвращённым значениям с сохранением достигнутого уровня; проверить блокировки в `DonationsService.confirm` и `_pick_recipient`
- [x] 6.3 Добавить тест параллельных донатов (`asyncio.gather`, две сессии): сумма очков равна сумме донатов, личные очки без потерь, дублей донатов и подарков нет

### 7. Прод-конфиг (пункт 7)
- [x] 7.1 В `Settings` при `SANTA_ENV=prod` требовать `SANTA_COOKIE_SECURE=true`, `SANTA_HSTS=true`, непустые `SANTA_CORS_ORIGINS`, `SANTA_TRUSTED_PROXIES`, `SANTA_MCP_ALLOWED_HOSTS`, `SANTA_REDIS_URL`, `SANTA_PAYMENT_WEBHOOK_SECRET`, `SANTA_CONTACT_SENDER != log` и запрещать пароль БД `santa`
- [x] 7.2 Закрыть `/docs`, `/redoc`, `/openapi.json`, `/docs/oauth2-redirect` при `SANTA_DOCS_ENABLED=false` (по умолчанию) ответом 404 и запретить включение в prod
- [x] 7.3 В `docker-compose.yml` привязать порты к `127.0.0.1`, передать `SANTA_ENV=dev`, вынести `seed` в профиль `dev`
- [x] 7.4 Создать `docker-compose.prod.yml`: TLS-прокси публикует только 80/443, `postgres`/`backend`/`frontend` только `expose`, сильный пароль БД из окружения, `NEXT_PUBLIC_SITE_URL` в build args и env, без `seed`
- [x] 7.5 В `scripts/smoke.sh` и `README.md` описать dev-запуск и прод-стек, проверить доступность сервисов только через прокси

## P2. Средние риски

### 8. Заголовки, WebSocket, лимиты (пункт 8)
- [x] 8.1 Добавить CSP и HSTS для production (сейчас CSP с nonce формирует `frontend/src/proxy.ts`, `frontend/next.config.ts` держит остальные заголовки и HSTS), сохранить остальные заголовки, не отдавать HSTS в dev
- [x] 8.2 В WebSocket (`modules/realtime/router.py`, `core/hub.py`) проверять Origin по `SANTA_CORS_ORIGINS` до `accept`, лимитировать соединения на IP и всего, размер сообщения (`SANTA_WS_MAX_MESSAGE_BYTES`) и частоту сообщений
- [x] 8.3 Добавить `SANTA_RATE_LIMIT_PUBLIC_PER_MINUTE` на `/feed`, `/stats`, `/leaderboard` и `SANTA_RATE_LIMIT_WEBHOOK_PER_MINUTE` на вебхук и dev-мок
- [x] 8.4 Добавить `SANTA_RATE_LIMIT_MCP_PER_MINUTE` на MCP-вызовы по токену
- [x] 8.5 Добавить middleware лимита размера тела `SANTA_MAX_BODY_BYTES` (413 `payload_too_large`) до разбора JSON
- [x] 8.6 Добавить тесты `backend/tests/test_ws_limits.py` и расширить `test_security.py` на CSP/HSTS, 413, лимиты публичных ручек

### 9. MCP (пункт 9)
- [x] 9.1 Ввести scopes инструментов (`content.read`, `content.write`, `payments.write`, `admin`, `auth`), настройку `SANTA_MCP_SCOPES`; скрывать недоступные инструменты в `tools/list` и `capabilities`, возвращать `forbidden` на прямой вызов
- [x] 9.2 Реализовать ротацию `SANTA_MCP_TOKEN` + `SANTA_MCP_TOKEN_PREVIOUS`, сравнение через `compare_digest`, аудит только с префиксом токена
- [x] 9.3 Сделать `SANTA_MCP_ALLOWED_HOSTS` обязательным в prod и всегда включать DNS-rebinding защиту при заданном списке
- [x] 9.4 Добавить `backend/tests/test_mcp_scopes.py` и обновить `MCP.md` (scopes, ротация, Host, `auth_verify`, dev-инструменты)

### 10. Единые ответы auth (пункт 10)
- [x] 10.1 Сделать ответы login/register одинаковыми `202 {"status": "code_sent"}` для существующего и несуществующего контакта; ошибки проверки кода едины
- [x] 10.2 Убрать `session_token` из всех тел ответов и клиентских типов, оставить сессию только в cookie
- [x] 10.3 Добавить тесты сравнения ответов для существующего и неизвестного контакта, проверки отсутствия `session_token` и cookie до `verify`

### 11. Схема БД (пункт 11)
- [x] 11.1 Миграцией добавить FK `donations.payment_id → payments.id` (`ON DELETE RESTRICT`), unique и `payments.provider_event_id` unique
- [x] 11.2 Добавить CHECK на `payments.status`, `gifts.status`, `payouts.status`, `audit_log.actor_type`
- [x] 11.3 Перевести `payouts.share` и `app_config.prize_fund_share` на `Numeric(6,5)` с CHECK; пересчитать доли в `Decimal`/целых так, чтобы сумма выплат равнялась `fund_minor`
- [x] 11.4 Изменить `audit_log.actor_id` на `BigInteger`
- [x] 11.5 Миграция должна падать с числом сирот при FK-нарушении, а не удалять данные; добавить тесты ограничений и распределения призов

### 12. N+1 (пункт 12)
- [x] 12.1 Убрать поштучную выборку получателей в `DonationsService.assign_pending` и `reassign_from_blocked` — один запрос пула на пачку
- [x] 12.2 В `PrizesService.draw` загружать пользователей одним `WHERE public_id IN (...)`
- [x] 12.3 В `LeaderboardService` считать агрегат один раз и переиспользовать для всех бордов в `ensure_frozen` и `broadcast_leaderboards`, пользователи — одним `IN`-запросом
- [x] 12.4 Добавить `backend/tests/test_query_count.py` с подсчётом SQL-запросов на страницу, розыгрыш и снимок борда

### 13. Тесты и покрытие (пункт 13)
- [x] 13.1 Перевести `backend/tests/conftest.py` с `create_all` на `alembic upgrade head` после очистки схемы
- [x] 13.2 Добавить `backend/tests/test_migrations.py`: `upgrade head → downgrade base → upgrade head`, сверка метаданных моделей и схемы
- [x] 13.3 Подключить `pytest-cov`, задать пороги 85% общего покрытия и 90% для `modules/payments` и `modules/accounts`, проверку порогов в `make test` и CI
- [x] 13.4 Расширить `backend/tests/test_security.py` тестами CSRF для cookie-сессий (несовпадение, отсутствие, Bearer-исключение, вебхук без CSRF с обязательным HMAC)
- [x] 13.5 Убедиться, что `make test`, `make lint` и CI проходят с новыми тестами

## P3. Низкие риски

### 14. Чистка истёкших сессий (пункт 14)
- [x] 14.1 Добавить фоновую задачу `cleanup_expired_auth` в `modules/accounts/module.py` с периодом `SANTA_AUTH_CLEANUP_INTERVAL_SECONDS`
- [x] 14.2 Удалять истёкшие `auth_sessions` и `auth_challenges`, не трогая действующие; добавить тест идемпотентности и сохранности активных сессий

### 15. Гигиена репозитория и CI (пункт 15)
- [x] 15.1 В `make env` создать `.env` с `umask 077` и `chmod 600`, генерировать случайные `SANTA_MCP_TOKEN`, `SANTA_PAYMENT_WEBHOOK_SECRET` и сильный `POSTGRES_PASSWORD`; убрать готовые секреты из `.env.example`
- [x] 15.2 Добавить `backend/.dockerignore` (`.venv`, `.env`, кэши, `tests`, `*.pyc`), дополнить `frontend/.dockerignore` (`test-results`)
- [x] 15.3 Закрепить образы в `backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`, `docker-compose.prod.yml` по `@sha256`-digest
- [x] 15.4 Закрепить все `uses:` в `.github/workflows/ci.yml` полным SHA с комментарием версии
- [x] 15.5 Добавить `uv run pip-audit` в backend-job и `pnpm audit --prod` в frontend-job; проверить длительность CI ≤ 10 минут

### 16. Дубли и мёртвый код (пункт 16)
- [x] 16.1 Вынести `shouldRetry` и `createQueryClient` в `frontend/src/shared/api/query-client.ts`, использовать в `app/providers.tsx` и `widgets/home-landing/model/live-runtime.tsx`
- [x] 16.2 Удалить `AccountService._fallback_profile`, оставив расчёт нейтрального профиля одной функцией в `core/levels.py`
- [x] 16.3 Удалить `LeaderboardService.board_literal`, сузить тип борда после валидации
- [x] 16.4 Подключить панели `features/admin/ui/*` через `next/dynamic` с `ssr: false` и ленивым монтированием вкладок в `admin/page.tsx`

### 17. PNG-исходник и документация (пункт 17)
- [x] 17.1 Перенести PNG-референс в `frontend/scripts/assets/reference.png`, добавить в git, обновить `SOURCE` в `frontend/scripts/build-scene-assets.py`, убрать `/648c0e58-*.png` из `.gitignore`
- [x] 17.2 Проверить `pnpm --dir frontend assets` на чистом клоне без ручного копирования файла
- [x] 17.3 Обновить env-таблицу и разделы безопасности, БД, провайдеров, compose и frontend в `ARCHITECTURE.md`
- [x] 17.4 Синхронно обновить `README.md`, `STRUCTURE.md`, `MAP.md`, `MCP.md` и `docs/TZ.md` (FR-110–FR-115, FR-140–FR-144, NFR-12, NFR-17, NFR-18, раздел 4.2, модель данных)

## Приёмка
- [x] A.1 Все пункты P0 закрыты автотестами, включая подделку и повтор вебхука, мок вне dev, OTP, `ensure_admins`, сид в prod
- [ ] A.2 `make lint` (`ruff check`, `ruff format --check`, `mypy --strict`, `pnpm lint`, `pnpm typecheck`), `make test` и Playwright проходят
- [ ] A.3 Повторный аудит даёт ≥ 7/10 без критических и высоких находок
- [ ] A.4 `ARCHITECTURE.md`, env-таблица и остальные документы обновлены тем же коммитом
