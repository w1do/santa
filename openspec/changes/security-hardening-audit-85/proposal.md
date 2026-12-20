# Proposal

## Why
Аудит безопасности MVP поставил защиту 3/10, архитектуру 8/10, DevOps 5/10. Клиент сам передаёт исход платежа (`outcome` в `DonationCreateRequest`, `MockPaymentProvider`, `POST /api/v1/payments/{payment_id}/confirm` и MCP `payments_confirm`), поэтому донат, подарок и очки начисляются без реальной оплаты. Вход по одному контакту открывает чужой аккаунт, сид создаёт предсказуемого админа `admin@santa.local`, а `ensure_admins` выдаёт роль до подтверждения контакта. Rate limit считает `request.client.host` и за Next-прокси схлопывает всех клиентов в один адрес. Начисление атмосферы и личных очков читает и перезаписывает значения в двух параллельных донатах. Прод-конфиг публикует порты Postgres, backend и frontend на все интерфейсы, оставляет `/docs` и не включает Secure-cookie и HSTS. Схема БД не связывает `Donation.payment_id` с `payments`, статусы и доли не ограничены, `audit_log.actor_id` уже не вмещает `BigInteger`. Есть N+1 в списках и розыгрыше, дубли и мёртвый код, тесты поднимают схему через `create_all` мимо миграций, образы и GitHub Actions не закреплены, PNG-исходник ассетов лежит вне git.

## What Changes
- P0-1. Убрать `outcome` из REST, MCP и `MockPaymentProvider`; исход оплаты принимается только верифицированным HMAC-вебхуком провайдера с идемпотентностью; мок доступен только при `SANTA_ENV=dev`; без вебхука донат, подарок и очки не создаются.
- P0-2. Вход и регистрация через одноразовый код подтверждения контакта: `auth_challenges`, хэш кода, TTL, лимит попыток, `User.contact_verified_at`, `ContactSender` (лог в dev, настроенный отправитель в prod), сессия только после подтверждения.
- P0-3. Сид недоступен в prod (compose-профиль `dev`), админ сида не создаётся с предсказуемым контактом.
- P0-4. `ensure_admins` выдаёт `is_admin` только аккаунту с подтверждённым контактом из `SANTA_ADMIN_CONTACTS` и перепроверяет после подтверждения.
- P1-5. Next-прокси форвардит `X-Forwarded-For`, backend доверяет заголовку только от `SANTA_TRUSTED_PROXIES`; лимитер переезжает в Redis при нескольких воркерах, in-memory fallback только в dev.
- P1-6. Устранить lost update в начислении атмосферы и личных очков атомарным `UPDATE ... RETURNING` или `SELECT ... FOR UPDATE`; тест параллельных донатов.
- P1-7. Прод-конфиг: `SANTA_COOKIE_SECURE=true`, `SANTA_HSTS=true`, `/docs`, `/redoc`, `/openapi.json` закрыты, порты dev-compose только на `127.0.0.1`, прод-compose с TLS-прокси и без публикации портов сервисов, сильный пароль БД, `NEXT_PUBLIC_SITE_URL`.
- P2-8. CSP/HSTS фронтенда (сейчас CSP с nonce формирует `frontend/src/proxy.ts`, HSTS и остальные заголовки держит `frontend/next.config.ts`), проверка Origin и лимиты соединений и размера сообщений WebSocket, лимиты на `/feed`, `/stats`, `/leaderboard`, вебхук/confirm и MCP, лимит размера тела запроса.
- P2-9. MCP: scopes на инструменты, ротация токена, обязательный `SANTA_MCP_ALLOWED_HOSTS` в prod.
- P2-10. Единые ответы login/register без раскрытия существования контакта, `session_token` убран из тела ответа.
- P2-11. `Donation.payment_id` → FK на `payments`, CHECK на статусы, доли призов в `Numeric`/целых, `audit_log.actor_id` `BigInteger`.
- P2-12. Убрать N+1 в `donations/service.py`, `prizes/service.py`, `leaderboard/service.py`.
- P2-13. Тесты поднимают схему через `alembic upgrade`, пороги покрытия, тесты rate limiter и CSRF.
- P3-14. Фоновая чистка истёкших `auth_sessions` и `auth_challenges`.
- P3-15. `chmod 600` для `.env`, `backend/.dockerignore`, образы по digest, GitHub Actions по SHA, `pip-audit` в CI.
- P3-16. Дедупликация `QueryClient`/`shouldRetry`, удаление `_fallback_profile` и `board_literal`, ленивые админ-панели.
- P3-17. PNG-исходник для `pnpm assets` в репозитории, синхронизация env-таблицы в `ARCHITECTURE.md`.

## Capabilities

### New Capabilities
- `payments-webhook`: создание платежа без исхода, подписанный вебхук, идемпотентность, мок только в dev, начисление только по оплаченному платежу.
- `passwordless-auth`: OTP-подтверждение контакта, `auth_challenges`, `ContactSender`, сессия после подтверждения, единые ответы, роль админа после подтверждения, безопасный сид, чистка сессий.
- `deploy-hardening`: прод-валидация настроек, закрытая документация API, прод-compose с TLS, секреты и файлы, закреплённые зависимости и CI, миграционные тесты и покрытие, ассеты и документация.
- `edge-protection`: доверенные прокси, Redis rate limiter, CSP/HSTS, Origin и лимиты WebSocket, лимиты публичных ручек и размера тела, MCP scopes, ротация токена и Host.
- `data-integrity`: атомарное начисление очков, FK/CHECK/Numeric в схеме, устранение N+1, дедупликация и мёртвый код.

### Modified Capabilities
- `secret-santa-mvp`: заменяются требования «Мок-приём доната», «Регистрация в один клик», «Личный кабинет» и «Админка» в части платежа, входа, роли админа и сида; требования по вебхуку, OTP, прод-режиму, лимитам и целостности данных добавлены новыми capabilities.

## Impact
- Backend: `modules/payments`, `modules/donations`, `modules/accounts`, `modules/atmosphere`, `modules/prizes`, `modules/leaderboard`, `modules/realtime`, `modules/admin`, `modules/audit`, `core/config.py`, `core/middleware.py`, `core/ratelimit.py`, `core/mcp.py`, `core/app.py`, `core/security.py`, `settings.py`, `models.py`, `main.py`, `seed.py`, `demo.py`.
- БД: миграция Alembic — `auth_challenges`, `users.contact_verified_at`, FK `donations.payment_id`, CHECK-ограничения, `Numeric` для долей, `BigInteger` у `audit_log.actor_id`.
- Frontend: `features/auth` (ввод кода), `features/donations` (без исхода, dev-подтверждение через dev-вебхук), `features/admin` (ленивые панели), `app/api/v1/[...path]/route.ts` (X-Forwarded-For), `proxy.ts` (CSP с nonce), `next.config.ts` (HSTS и заголовки безопасности), `app/providers.tsx` и `widgets/home-landing/model/live-runtime.tsx` (общий query client).
- Конфигурация и поставка: `.env.example`, `docker-compose.yml`, `docker-compose.prod.yml`, `backend/Dockerfile`, `frontend/Dockerfile`, `Makefile`, `scripts/smoke.sh`, `.github/workflows/ci.yml`, `backend/.dockerignore`, `frontend/.dockerignore`, `backend/pyproject.toml`.
- Ломающие изменения: `POST /payments/{payment_id}/confirm` и MCP `payments_confirm` удаляются; `register`/`login` возвращают 202 без сессии, тело `AuthResponse` без `session_token`; MCP `auth_register`/`auth_login` не выдают токен без кода; `seed` работает только в dev; в prod обязательны `SANTA_ENV=prod`, `SANTA_PAYMENT_WEBHOOK_SECRET`, `SANTA_REDIS_URL`, `SANTA_MCP_ALLOWED_HOSTS`, `SANTA_TRUSTED_PROXIES`, настроенный `ContactSender`.
- Документация: `ARCHITECTURE.md` (безопасность, БД, compose, таблица переменных), `README.md`, `STRUCTURE.md`, `MAP.md`, `MCP.md`, `docs/TZ.md` (FR-110–FR-115, FR-140–FR-144, NFR-12, NFR-17, NFR-18, раздел 4.2, модель данных).

## Критерии приёмки
- Все пункты P0 закрыты автотестами: подделка/повтор вебхука, мок вне dev, OTP-поток, `ensure_admins`, сид в prod.
- `ruff check`, `ruff format --check`, `mypy --strict`, `pnpm lint`, `pnpm typecheck`, `make test` и Playwright проходят.
- Повторный аудит даёт не ниже 7/10 без критических и высоких находок.
- `ARCHITECTURE.md` и таблица переменных окружения обновлены тем же коммитом, что и код.
