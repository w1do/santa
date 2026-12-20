# Design

## Context
Проект «santa» — Secret Santa 2027: FastAPI + SQLAlchemy 2 async + PostgreSQL + Alembic на бэкенде, Next.js + React + TanStack Query на фронтенде, MCP-сервер на FastMCP внутри FastAPI, мок-платежи и вход по контакту без верификации. Аудит дал защите 3/10, архитектуре 8/10, DevOps 5/10. Задача #85 закрывает находки P0–P3 до запуска: платежи, аутентификацию, периметр, прод-конфиг, целостность данных, тесты и поставку. Модульный контракт (`ModuleSpec`, `AppContext.services`, `Settings` с префиксом `SANTA_`) и формат ошибок `{"error":{"code","message","details"}}` сохраняются.

## Goals / Non-Goals
**Goals:**
- Исход платежа нельзя подделать из клиента, REST или MCP; донат, подарок и очки появляются только после проверенного вебхука.
- Сессия выдаётся только после подтверждения email или телефона одноразовым кодом; существование контакта не раскрывается.
- Роль админа и сид не создают обходной путь в прод.
- Rate limit, WebSocket, MCP и публичные ручки защищены от злоупотреблений; лимитер общий для воркеров.
- Атмосфера и личные очки не теряют начисления при параллельных донатах; схема БД целостна.
- Прод-поставка без открытых портов БД и backend, с TLS, Secure-cookie, HSTS, закрытой документацией, закреплёнными зависимостями и миграционными тестами.
- Документы и тесты обновляются тем же коммитом.

**Non-Goals:**
- Реальная интеграция конкретного платёжного провайдера (ЮKassa, Stripe) и реальные выплаты призов.
- Реальный SMS/email-провайдер сверх одного SMTP-отправителя; интерфейс `ContactSender` оставляет замену адаптером.
- Горизонтальное масштабирование WebSocket-хаба через брокер: в prod остаётся одна реплика, hub в памяти.
- CSP с nonce, переписывание фронтенда и дизайн-системы.
- Рефанды и частичные возвраты.

## Decisions

### payments-webhook
- `DonationCreateRequest` (`backend/src/santa/modules/donations/schemas.py`) содержит только `amount_minor` и `message`; `create` сервиса не принимает исход. `outcome` удаляется из MCP `donations_create` и из `PaymentService.create_payment`.
- `PaymentProvider` (`modules/payments/provider.py`): `create_payment(amount_minor) -> PaymentIntent`, `verify_webhook(raw_body: bytes, signature: str) -> PaymentDecision`. Исход задаёт только провайдер.
- Вебхук: `POST /api/v1/payments/webhook` принимает сырое тело; подпись — `HMAC-SHA256` от тела ключом `SANTA_PAYMENT_WEBHOOK_SECRET` (SecretStr, ≥32 символа), сравнение через `hmac.compare_digest`. Неверная подпись — 401 `invalid_signature`, запись `payment_webhook_rejected` в `audit_log` без тела и ключа.
- Событие вебхука: `{"event_id", "payment_id", "status": "paid" | "failed"}`. `payments.provider_event_id` уникален; `payment_id` — UUID из наших платежей. Повтор события или переход из финального статуса возвращает 200 и ничего не создаёт. Переход `pending → paid/failed` выполняется под `SELECT ... FOR UPDATE` и только он приводит к `DonationsContract.confirm` (при `paid`) или `payment_failed` (при `failed`).
- `POST /api/v1/payments/{payment_id}/confirm` и MCP `payments_confirm` удаляются. В `SANTA_ENV=dev` доступен `POST /api/v1/payments/dev/mock-webhook/{payment_id}` (и MCP `payments_mock_complete`), который строит тело и подпись через `MockPaymentProvider` и прогоняет его через общий обработчик вебхука; в prod оба маршрута отвечают 404, а `MockPaymentProvider` отклоняется валидацией `Settings`.
- `MockPaymentProvider` активен только при `SANTA_ENV=dev`; `SANTA_PAYMENT_PROVIDER` по умолчанию `mock` в dev, в prod значение `mock` запрещено.
- `Donation.payment_id` получает FK на `payments.id` (`ON DELETE RESTRICT`); дубль доната на один платёж исключается уникальным ограничением и проверкой существующего доната.

### passwordless-auth
- Таблица `auth_challenges`: `id BigInteger PK`, `contact String(255)`, `contact_type` (`email`/`phone`), `purpose` (`register`/`login`), `nickname` (для register), `code_hash String(64)`, `expires_at`, `attempts Integer`, `max_attempts Integer`, `consumed_at`, `created_at`; индекс `(contact, purpose, created_at desc)`. Код — 6 цифр, в БД только `sha256(challenge_id + code)`, срок `SANTA_AUTH_CODE_TTL_SECONDS` (600), попыток `SANTA_AUTH_CODE_MAX_ATTEMPTS` (5), пауза перед повтором `SANTA_AUTH_CODE_RESEND_SECONDS` (60).
- Поток: `POST /auth/register` и `POST /auth/login` отвечают одинаковым `202 {"status": "code_sent"}` без сессии и cookie. Для `login` челлендж создаётся, только если пользователь с таким контактом есть и контакт подтверждён (либо подтверждается в этом же входе — см. ниже); для `register` — если контакт и ник свободны. В остальных случаях ответ тот же, код не отправляется.
- `POST /auth/verify` с `contact`, `code` (и `purpose` без раскрытия деталей): проверяет активный челлендж, инкрементит `attempts` до сравнения, при исчерпании инвалидирует; при верном коде помечает `consumed_at`, для register в транзакции перепроверяет уникальность и создаёт `User` с `contact_verified_at = utcnow()`, для login выставляет `contact_verified_at`, если пуст, затем создаёт `AuthSession` и ставит cookie. Ошибка — единая `invalid_code` (422) без указания причины.
- `ContactSender` (протокол `send_code(contact, code)`): `LogContactSender` пишет код в dev-лог и в dev-буфер для `GET /api/v1/auth/dev/code` (только `SANTA_ENV=dev`), `SmtpContactSender` отправляет email через `SANTA_SMTP_URL`/`SANTA_SMTP_FROM`. В prod `SANTA_CONTACT_SENDER=log` запрещён; для телефона в prod обязательны `SANTA_SMS_API_URL`/`SANTA_SMS_API_KEY`, иначе старт падает. Коды не попадают в прод-логи и `audit_log`.
- `AuthResponse` теряет `session_token`; остаётся `user: MeView`, сессия только в HttpOnly-cookie `santa_session` (Secure при `SANTA_COOKIE_SECURE`, SameSite=Lax) и CSRF-cookie. MCP `auth_register`/`auth_login` создают челлендж и не возвращают токен; добавляется MCP `auth_verify`, токен сессии выдаётся только по коду.
- `ensure_admins` (`accounts/service.py`) срабатывает на старте и сразу после подтверждения контакта: `is_admin=True` только пользователю с `contact_verified_at IS NOT NULL` и контактом из `SANTA_ADMIN_CONTACTS`; у неподтверждённого роль снимается.
- `seed.py` отказывается работать при `SANTA_ENV != dev`; compose-сервис `seed` получает `profiles: ["dev"]`, в `docker-compose.prod.yml` его нет. Контакт админа сида задаётся явно (`SANTA_DEMO_ADMIN_CONTACT` или `SANTA_ADMIN_CONTACTS`), дефолт `admin@santa.local` удалён и отклоняется; созданные сидом пользователи в dev помечаются подтверждёнными.
- Фоновая чистка (`cleanup_expired_auth` в `modules/accounts/module.py`): удаляет `AuthSession` с `expires_at <= now` и `AuthChallenge` с `expires_at <= now` или `consumed_at` старше TTL; период `SANTA_AUTH_CLEANUP_INTERVAL_SECONDS` (3600), пишется только счётчик в лог.
- Миграция: `users.contact_verified_at` nullable, существующие аккаунты не подтверждаются автоматически; до подтверждения роль админа с них снимается.

### edge-protection
- Next-прокси `frontend/src/app/api/v1/[...path]/route.ts` не пропускает клиентский `X-Forwarded-For`, а выставляет его из адреса соединения с доверенным TLS-прокси (в prod прокси перезаписывает заголовок адресом клиента); также форвардит `X-Forwarded-Proto` и `X-Request-Id`.
- Backend `client_key` (`api/deps.py`): берёт `X-Forwarded-For`, только если `request.client.host` входит в `SANTA_TRUSTED_PROXIES` (CIDR через запятую), идёт по цепочке справа налево, пропуская доверенные адреса, первый недоверенный считает клиентом; при недоверенном пире заголовок игнорируется. IPv6 нормализуется в `/128`/`/64`-бакет.
- `RateLimiter` (`core/ratelimit.py`) получает реализацию на Redis (`SANTA_REDIS_URL`): атомарный Lua-скрипт скользящего окна по ключу `santa:rl:<bucket>:<id>` с `PEXPIRE`; при `SANTA_ENV=prod` `SANTA_REDIS_URL` обязателен, в dev без него используется in-memory реализация с явным предупреждением в лог. Лимиты: `SANTA_RATE_LIMIT_AUTH_PER_MINUTE`, `SANTA_RATE_LIMIT_DONATIONS_PER_HOUR`, `SANTA_RATE_LIMIT_PUBLIC_PER_MINUTE` (120 на IP для `/feed`, `/stats`, `/leaderboard`), `SANTA_RATE_LIMIT_WEBHOOK_PER_MINUTE` (60 на IP для вебхука и dev-мока), `SANTA_RATE_LIMIT_MCP_PER_MINUTE` (120 на токен). Ответ 429 прежнего формата с `Retry-After`.
- Размер тела: middleware отклоняет `Content-Length` и поток больше `SANTA_MAX_BODY_BYTES` (65536) с 413 `payload_too_large`; для вебхука лимит тела тот же, подпись считается по фактически прочитанным байтам.
- CSP/HSTS фронтенда: CSP с nonce на каждый запрос формирует `frontend/src/proxy.ts` (nonce в `x-nonce`, `default-src 'self'`, `script-src` с nonce и `'strict-dynamic'`, `connect-src 'self' wss:`, `frame-ancestors 'none'`, `base-uri 'self'`, `form-action 'self'`, `object-src 'none'`); `frontend/next.config.ts` в production отдаёт `Strict-Transport-Security: max-age=31536000; includeSubDomains` и остальные заголовки безопасности. Существующие заголовки сохраняются; backend CSP не меняется.
- WebSocket (`modules/realtime/router.py`, `core/hub.py`): Origin из `SANTA_CORS_ORIGINS` (иначе close 1008 до `accept`), лимит соединений с адреса `SANTA_WS_MAX_CONNECTIONS_PER_IP` (10) и всего `SANTA_WS_MAX_TOTAL_CONNECTIONS` (1000), максимальный размер сообщения `SANTA_WS_MAX_MESSAGE_BYTES` (4096, иначе close 1009), частота ping/сообщений не чаще 10 в секунду (иначе close 1008), невалидный JSON игнорируется с ограничением частоты.
- MCP (`core/mcp.py`, `mcp_server.py`): у каждого инструмента объявлен scope (`content.read`, `content.write`, `payments.write`, `admin`, `auth`), допустимые scope задаёт `SANTA_MCP_SCOPES` (через запятую, по умолчанию все в dev; в prod обязателен непустой список). Инструмент без scope скрыт из `tools/list` и из `capabilities`, вызов возвращает `forbidden`. Ротация: `SANTA_MCP_TOKEN` и опциональный `SANTA_MCP_TOKEN_PREVIOUS` принимаются одновременно (сравнение `compare_digest`), аудит пишет только префикс токена. `SANTA_MCP_ALLOWED_HOSTS` в prod обязателен и не пуст; проверка Host включена всегда, когда список задан.

### data-integrity
- `AtmosphereService.award`: синглтоны создаются `INSERT ... ON CONFLICT DO NOTHING`; начисление — одним `UPDATE atmosphere_state SET total_points = total_points + :delta, updated_at = :now WHERE id = 1 RETURNING total_points` и `UPDATE users SET personal_points = personal_points + :delta WHERE id = :user_id RETURNING personal_points`, затем уровень считается по возвращённым значениям (`max` с прежним). Очки `delta` считаются один раз из суммы платежа. `DonationsService.confirm` и `PrizesService.draw` сохраняют `FOR UPDATE` на `app_config`; `_pick_recipient` выбирает получателя в транзакции с блокировкой и без двойного назначения.
- Схема: `Donation.payment_id` — FK `payments.id`, unique, `ON DELETE RESTRICT`; `payments.status` CHECK `('pending','paid','failed')`, `gifts.status` CHECK `('assigned','unassigned')`, `payouts.status` CHECK `('mock')`, `payments.provider_event_id` unique; `Payout.share` `Numeric(6,5)` с CHECK `0 <= share <= 1`, `AppConfig.prize_fund_share` `Numeric(6,5)` с CHECK; суммы — целые копейки (`BigInteger`), доли фонда считаются в `Decimal` и целочисленном делении с распределением остатка так, что сумма выплат равна `fund_minor`; `AuditLog.actor_id` — `BigInteger`, `actor_type` CHECK `('user','admin','system','mcp')`.
- Миграция Alembic: добавляет ограничения и типы после проверки данных; при наличии сиротских `donations.payment_id` без платежа миграция завершается ошибкой с числом строк, а не удаляет данные. Downgrade снимает ограничения и возвращает прежние типы.
- N+1: `DonationsService.assign_pending`/`reassign_from_blocked` выбирают кандидатов одного пула одним запросом и не делают `_pick_recipient` в цикле; `PrizesService.draw` загружает всех пользователей снимка одним `WHERE public_id IN (...)`, `payouts` остаётся одним join; `LeaderboardService` строит агрегат по подаркам один раз и переиспользует его для всех трёх бордов в `ensure_frozen` и `broadcast_leaderboards`, пользователи — одним `IN`-запросом.
- Дедупликация фронтенда: `shouldRetry` и `createQueryClient()` выносятся в `frontend/src/shared/api/query-client.ts`; `app/providers.tsx` и `widgets/home-landing/model/live-runtime.tsx` используют его. Мёртвый код: `AccountService._fallback_profile` удаляется, нейтральный профиль при выключенном `atmosphere` считается одной функцией в `core/levels.py`; `LeaderboardService.board_literal` удаляется, тип борда сужается валидацией. `AdminView` и его панели (`frontend/src/features/admin/ui/*`) подключаются через `next/dynamic` с `ssr: false` из `admin/page.tsx` и ленивым монтированием вкладок.

### deploy-hardening и тесты
- `Settings` (`settings.py`): `env: Literal["dev","prod"] = "dev"`. В `prod` валидаторы требуют `cookie_secure=True`, `hsts=True`, непустые `cors_origins`, `trusted_proxies`, `mcp_allowed_hosts`, `mcp_scopes`, `payment_webhook_secret`, `redis_url`, `contact_sender != "log"`, запрещают `payment_provider="mock"` и пароль БД `santa`/пустой. Флаг `docs_enabled` (по умолчанию `False`; в `dev` можно `True`) закрывает `/docs`, `/redoc`, `/openapi.json`, `/docs/oauth2-redirect` ответом 404 и убирает их из CSP-исключений.
- Compose: `docker-compose.yml` для dev — порты `127.0.0.1:${...}:...`, `SANTA_ENV=dev`, сервис `seed` под `profiles: ["dev"]`; `docker-compose.prod.yml` — `env_file`, сервисы без `ports` (только `expose`), TLS-прокси (Traefik/Caddy) публикует 80/443, `postgres` во внутренней сети, `backend` за прокси, `frontend` с `NEXT_PUBLIC_SITE_URL` в build args и env, `SANTA_ENV=prod`, `SANTA_COOKIE_SECURE=true`, `SANTA_HSTS=true`, `SANTA_DOCS_ENABLED=false`, `IP` доверенных прокси задан сетью compose. Пароль БД генерирует `make env` и требует `scripts/check-env.sh`/make-цель; `.env.example` содержит пустые плейсхолдеры без готового пароля и токена.
- Файлы и зависимости: `make env` создаёт `.env` с `umask 077` и `chmod 600`; `backend/.dockerignore` исключает `.venv`, `.env`, `__pycache__`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`, `tests`, `*.pyc`; `frontend/.dockerignore` дополняется `test-results`; образы в Dockerfile и compose фиксируются `@sha256:<digest>` (обновление — отдельной задачей), все `uses:` в `.github/workflows/ci.yml` — полным SHA с комментарием версии; в backend-job добавляется `uv run pip-audit` (и `pnpm audit --prod` в frontend-job), длительность workflow остаётся ≤ 10 минут за счёт кэшей uv/pnpm.
- Тесты: `backend/tests/conftest.py` вместо `create_all` очищает схему и выполняет `alembic upgrade head`; `tests/test_migrations.py` проверяет `upgrade head → downgrade base → upgrade head` и отсутствие расхождения метаданных; `pytest-cov` с порогом общего покрытия 85% и 90% для `modules/payments` и `modules/accounts` (проверка скриптом `backend/scripts/check_coverage.py` в `make test` и CI); новые `tests/test_ratelimit.py`, расширение `tests/test_security.py` (CSRF для cookie-сессий, необязательность для Bearer, обязательность HMAC для вебхука), `tests/test_payments.py`, `tests/test_auth_challenges.py`, `tests/test_ws_limits.py`, `tests/test_mcp_scopes.py`, `tests/test_parallel_donations.py`, `tests/test_query_count.py`.
- Ассеты и документация: PNG-референс переезжает в `frontend/scripts/assets/reference.png` (отслеживается git), `SOURCE` в `frontend/scripts/build-scene-assets.py` указывает на него, правило `/648c0e58-*.png` убирается из `.gitignore`; env-таблица и разделы безопасности, БД, compose, frontend в `ARCHITECTURE.md` дописываются вместе с `README.md`, `STRUCTURE.md`, `MAP.md`, `MCP.md`, `docs/TZ.md`.

## Risks / Trade-offs
- OTP усложняет dev- и e2e-сценарии: для автоматизации вводится dev-эндпоинт кода, который в prod отвечает 404; Playwright mock-api и `scripts/smoke.sh` обновляются под него.
- Удаление confirm-эндпоинта ломает фронтенд-чекаут и MCP-клиенты: обновляются форма доната, `demo.py` и `MCP.md`; в prod остаётся заглушка провайдера, реальный провайдер подключается отдельной задачей.
- Redis становится обязательной зависимостью prod-compose: добавляется сервис `redis` с `appendonly` и внутренней сетью, без публикации порта.
- CSP с `unsafe-inline` для Next ослабляет защиту скриптов, но закрывает framing, base-uri, object-src и connect-src; переход на nonce — вне объёма.
- Проверка Origin у WebSocket опирается на `SANTA_CORS_ORIGINS`: при нескольких доменах список синхронизируется в prod-env.
- Миграция с FK может упасть на грязных dev-базах: сообщение с числом сирот и инструкцией очистки, автоудаления нет.
- Закрепление digest затрудняет обновления: обновление выполняется отдельным PR с проверкой `pip-audit` и Playwright.

## Migration Plan
1. P0: миграция `auth_challenges`, `contact_verified_at`, FK `payments`/`donations`; сервисы платежей и аккаунтов; удаление confirm-эндпоинта и `outcome`; OTP-поток и `ContactSender`; сид и `ensure_admins`.
2. P1: доверенные прокси и Redis-лимитер, атомарное начисление очков, прод-compose со стендом TLS-прокси и Redis, ужесточение `Settings`.
3. P2: CSP/HSTS, WebSocket-лимиты, scopes и ротация MCP, единые ответы auth, CHECK/Numeric/FK, N+1, миграционные тесты, покрытие и CI-пайплайн.
4. P3: очистка сессий, `.env` и `.dockerignore`, digest/SHA/`pip-audit`, дедупликация и ленивые панели, PNG и документация.
5. Прогон `make smoke`, `make test`, `make lint`, Playwright UI/E2E; повторный аудит ≥ 7/10.

## Open Questions
- Какой реальный платёжный провайдер и его формат подписи вебхука (поля события, заголовок подписи) выбираем после MVP-мока?
- Достаточно ли SMTP для продакшена или SMS-провайдер обязателен к запуску?
- Нужна ли вторая реплика backend с общим Redis-хабом WebSocket или остаётся одна реплика?
- Политика хранения `auth_challenges` и `audit_log` (срок ретенции для 152-ФЗ)?
- Допустимо ли в prod включать `SANTA_SMS_*` только для телефонов, оставив email основным каналом входа?
