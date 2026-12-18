# Архитектура

## Общая схема

```
frontend (Next.js, :3300)  --REST /api/v1-->  backend (FastAPI, :8300)  -->  postgres:16
        |                                          |  \
        +-------- WebSocket /api/v1/ws -----------+   +-- MCP /mcp (Streamable HTTP, Bearer)
                                                   +-- фоновая задача (фиксация, розыгрыш)
```

Backend — модульный монолит. Доменная логика живёт в сервисном слое, REST-роуты и MCP-инструменты — тонкие адаптеры над одними и теми же сервисами. Состояние WebSocket хранится в памяти процесса, поэтому backend рассчитан на одну реплику.

## Модули и реестр

Список включённых модулей задаёт `SANTA_ENABLED_MODULES` (env, по умолчанию все). `santa.core.module.load_modules` импортирует `santa.modules.<имя>.module`, вызывает `build(ctx)` и получает `ModuleSpec`:

- `router` — REST-роутер, монтируется под `/api/v1`;
- `register_tools` — MCP-инструменты модуля;
- `register_events` — подписки на доменные события;
- `task` — периодическая фоновая задача;
- `startup` — хук старта приложения.

Сервисы публикуются в `ServiceRegistry` (`ctx.services.provide(Protocol, service)`), другие модули получают их через `ctx.services.find(Protocol)`. Модули не импортируют друг друга: общие ORM-модели лежат в `santa/models.py`, контракты и события — в `santa/core/contracts.py` и `santa/core/events.py`.

| Модуль | Ответственность | Контракт для соседей |
|---|---|---|
| `accounts` | Регистрация и вход по одноразовому коду, `auth_challenges`, сессии, профиль `Me`, роли из `SANTA_ADMIN_CONTACTS` только подтверждённым контактам | — |
| `payments` | `PaymentProvider`, `MockPaymentProvider` только в `dev`, платежи `pending → paid/failed`, подписанный вебхук и идемпотентность по `event_id` | `PaymentsContract` |
| `donations` | Создание доната, жеребьёвка, отложенное назначение получателя, история донатов и полученных подарков | `DonationsContract` |
| `atmosphere` | Очки, глобальные и личные уровни, тикеты, шанс, `/stats` | `AtmosphereContract` |
| `feed` | Публичная лента и детали подарка с учётом тайны дарителя | `FeedContract` |
| `leaderboard` | Борды `amount`, `count`, `santa_index`, порог 3 подарка, фиксация снимка | `LeaderboardContract` |
| `prizes` | Розыгрыш призового фонда и моковые выплаты | `PrizesContract` |
| `admin` | Пользователи, блокировки, конфиг, фиксация, розыгрыш, выплаты | использует контракты |
| `audit` | Запись и чтение журнала действий | `AuditContract` |
| `realtime` | WebSocket-хаб, рассылка событий, `online` | — |

Выключение модуля не ломает остальные: необязательные зависимости ищутся через `find`, отсутствующая зависимость даёт понятную ошибку или пропуск побочного эффекта. Модуль `realtime` подписан на события и рассылает обновления только по включённым модулям.

## Доменные события

`EventBus` — внутрипроцессная шина. Сервисы публикуют события после коммита транзакции; ошибка обработчика логируется и не ломает основной запрос.

| Событие | Кто публикует | Кто слушает и что делает |
|---|---|---|
| `UserRegistered` | `accounts` | `donations` назначает получателей подаркам без получателя |
| `UserUnblocked` | `admin` | `donations` назначает получателей отложенным подаркам |
| `UserBlocked` | `admin` | `donations` пережеребливает подарки, где заблокированный был получателем |
| `DonationConfirmed` | `donations` | `realtime` рассылает `stats`, `feed`, `leaderboard` |
| `AtmosphereLevelReached` | `donations` | `realtime` рассылает `atmosphere_level` |
| `ResultsFrozen` | `leaderboard` | `realtime` рассылает замороженные лидерборды |
| `DrawCompleted` | `prizes` | `realtime` рассылает `stats` и лидерборды |

## Ключевые правила

- Деньги — целые копейки в полях `*_minor`; рубли получаются делением на 100.
- Публичный ID — `Santa #N` по номеру пользователя.
- Очки атмосферы: `1 + log2(amount_руб)` при `amount > 1 ₽`, иначе 0. Глобальная шкала — сумма очков; 8 уровней FR-21; личные — 7 уровней FR-40. Хранится достигнутый максимум уровня, уровень не сбрасывается.
- Тикеты: `points × (1 + global_bonus) × personal_mult`. Шанс: `min(1, 1/N × (1 + global_bonus) × personal_mult)`, где N — число незаблокированных пользователей.
- Жеребьёвка: случайный незаблокированный получатель, не равный дарителю; выбор через `ORDER BY random()` c `FOR UPDATE SKIP LOCKED`; отложенные подарки (`status=unassigned`) назначаются в транзакции при регистрации или разблокировке участника.
- Даты и фаза: `before_start → active → frozen → drawn`. Донаты принимаются только в `active`. Фиксация — снимок трёх бордов в `results_snapshots`; после фиксации лидерборд не меняется. Розыгрыш использует замороженный борд `santa_index`: фонд = `prize_fund_share × пул`, доли 40/20/10 и 30%/7 для 4–10 мест, выплаты `status=mock`; повторный розыгрыш — 409 `already_drawn`.
- Фоновая задача (lifespan, каждые ~15 с) идемпотентно фиксирует результаты после `deadline` и запускает розыгрыш после `draw_at`. Чтение лидерборда после дедлайна также фиксирует снимок.
- Конфиг хранится в БД (`app_config`, id=1) с дефолтами: донаты с 2026-12-01T00:00Z, дедлайн и раскрытие 2027-01-11T23:59Z, розыгрыш 2027-01-12T00:00Z, `prize_fund_share=0.30`, `goal_minor=100000000`, `min_donation_minor=100`.
- Секретность: получатель не видит дарителя до `reveal_at`, в публичной ленте получатель скрыт до `reveal_at`; чужой подарок — 403.

## Аутентификация и безопасность

- Паролей нет: `POST /auth/register` и `POST /auth/login` создают челлендж и отвечают 202 `{"status": "code_sent"}` без сессии и `session_token`; `POST /auth/verify` проверяет 6-значный код и только после этого создаёт сессию и ставит cookie. Код хранится в `auth_challenges` как HMAC-хэш, живёт `SANTA_OTP_TTL_SECONDS`, ограничен `SANTA_OTP_MAX_ATTEMPTS`; пауза повторной отправки — `SANTA_OTP_RESEND_SECONDS` (в окне паузы код не отправляется, ответ тот же), после неё новый код инвалидирует прежний челлендж. Ответы существующего и неизвестного контакта одинаковы.
- `ContactSender`: в `dev` — `LogContactSender` (код в лог backend и буфер `GET /api/v1/auth/dev/code`, маршрут только для dev), в `prod` — HTTP-отправитель по `SANTA_CONTACT_SENDER_URL` (обязателен в prod); без настроенного отправителя запрос кода возвращает 503 `contact_sender_unavailable`.
- Сессия: случайный токен, в БД только SHA-256. Транспорт: `Authorization: Bearer <token>` или httpOnly cookie `santa_session` (SameSite=Lax) + читаемая cookie `santa_csrf`. Мутации с cookie требуют `X-CSRF-Token`, равный cookie `santa_csrf` (double-submit, сравнение `compare_digest`).
- Уникальность ника, email и телефона — функциональные уникальные индексы по `lower(...)`; дубликаты — 409 `contact_taken` / `nickname_taken`.
- Rate limiting: вход/регистрация — по адресу клиента (X-Forwarded-For принимается только от `SANTA_TRUSTED_PROXIES`), создание донатов — по пользователю (10/час по умолчанию), `/feed`, `/stats` и `/leaderboard` — по адресу (120/мин), вебхук платежей — по адресу (60/мин), MCP — по токену (120/мин); общий счётчик в Redis (`SANTA_REDIS_URL`, атомарный Lua со скользящим окном), в `dev` без Redis — в памяти процесса с предупреждением в лог. Размер тела запроса ограничен `SANTA_MAX_BODY_BYTES` (413 `payload_too_large`).
- Админ — флаг `is_admin`; роль выдаётся только пользователю с подтверждённым контактом из `SANTA_ADMIN_CONTACTS` при старте и сразу после `verify`.
- Только параметризованные запросы SQLAlchemy; поиск и сортировки — по whitelist, `%`/`_` в поиске экранируются; лимиты и курсоры валидируются.
- Ошибки: `{"error":{"code","message","details"}}`; traceback наружу не отдаётся, подробности — в JSON-логах structlog. Заголовки безопасности выставляются middleware: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` для API-ответов (исключая документацию только при `SANTA_DOCS_ENABLED=true`); `Strict-Transport-Security` добавляется при `SANTA_HSTS=true`. Ответ 429 содержит `Retry-After`. CORS — только из настроек (звёздочка запрещена валидатором).
- Аудит: все изменения и вызовы MCP пишутся в `audit_log`; секретные поля в payload маскируются (`token`, `secret`, `password`, `csrf`).
- MCP: `/mcp` закрыт Bearer-токенами `SANTA_MCP_TOKEN`/`SANTA_MCP_TOKENS` со scopes (`SANTA_MCP_SCOPES`; `SANTA_MCP_TOKEN_PREVIOUS` для ротации); инструмент вне scope скрыт и отвечает `forbidden`; вызов пишет `mcp.<имя>` с префиксом токена; разрушительные инструменты требуют `confirm=true` и без него возвращают `confirmation_required`. WebSocket проверяет Origin по `SANTA_CORS_ORIGINS`, ограничивает соединения (`SANTA_WS_*`), размер сообщения (`SANTA_WS_MAX_MESSAGE_BYTES`) и частоту сообщений; истёкшие `auth_sessions` и `auth_challenges` удаляет фоновая задача `cleanup_expired_auth`.

## База данных

Таблицы: `users`, `auth_sessions`, `auth_challenges`, `payments`, `donations`, `gifts`, `atmosphere_state`, `app_config`, `results_snapshots`, `draws`, `payouts`, `audit_log`. Миграции — Alembic (`backend/alembic`), naming convention и `compare_type` включены. Все времена — `TIMESTAMPTZ` в UTC.

## Внешние вызовы и провайдеры

`PaymentProvider` (`backend/src/santa/modules/payments/provider.py`): `create_payment(amount_minor)` возвращает `pending`; исход оплаты клиент не задаёт. `MockPaymentProvider` используется только при `SANTA_ENV=dev` и `SANTA_PAYMENT_PROVIDER=mock` (в prod `mock` запрещён валидацией `Settings`), реальные списания не выполняются. Событие провайдера приходит на `POST /api/v1/payments/webhook` с сырым телом и подписью `X-Santa-Signature` (HMAC-SHA256 от `SANTA_PAYMENT_WEBHOOK_SECRET`); подпись проверяется до разбора тела. Обработчик блокирует строку платежа `SELECT ... FOR UPDATE`, переводит `pending` в `paid` или `failed`, пишет `provider_event_id` из необязательного `event_id` и не применяет повтор. Донат, подарок, очки и событие `DonationConfirmed` создаются только после статуса `paid`; эндпоинта клиентского подтверждения нет. В `dev` доступны `POST /api/v1/payments/dev/mock-webhook/{payment_id}` и MCP `payments_mock_complete`, которые формируют подписанное событие через мок и проводят его общим обработчиком; в `prod` они отвечают 404/отсутствуют.

## Переменные окружения

Префикс `SANTA_`; значения по умолчанию — из `Settings` (`backend/src/santa/settings.py`), отличия локального compose указаны в строках. Секреты (`SANTA_MCP_TOKEN`) в репозиторий не коммитятся, `.env` в `.gitignore`.

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `SANTA_ENV` | `prod` в Settings; `dev` в docker-compose.yml | Окружение: `dev` или `prod`; мок-провайдер и лог-отправитель кодов только в `dev`; в `prod` обязательны безопасные флаги, CORS, доверенные прокси, MCP-хосты, Redis, секрет вебхука ≥32 символов и сильный пароль БД |
| `SANTA_DATABASE_URL` | `postgresql+asyncpg://santa:santa@localhost:5440/santa` в Settings; `postgresql+asyncpg://santa:santa@postgres:5432/santa` в compose | Строка подключения SQLAlchemy async |
| `SANTA_DATABASE_ECHO` | `false` | Печать SQL в лог |
| `SANTA_MCP_TOKEN` | нет (нужен `SANTA_MCP_TOKEN` или `SANTA_MCP_TOKENS`, ≥16 символов) | Bearer-токен MCP с полными правами |
| `SANTA_MCP_TOKEN_PREVIOUS` | пусто | Предыдущий MCP-токен на время ротации; принимается одновременно с `SANTA_MCP_TOKEN` |
| `SANTA_MCP_TOKENS` | пусто | MCP-токены со scope: `токен:scope[,..]`, токены через `;` или перенос строки |
| `SANTA_MCP_SCOPES` | пусто (все) | Разрешённые scopes MCP через запятую: `content.read`, `content.write`, `payments.write`, `admin`, `auth`; в `prod` обязателен непустой список |
| `SANTA_ENABLED_MODULES` | все 10 модулей | Список включаемых модулей через запятую |
| `SANTA_ADMIN_CONTACTS` | пусто | Email/телефоны администраторов через запятую; роль только у подтверждённого контакта, без значения по умолчанию |
| `SANTA_DEMO_ADMIN_CONTACT` | пусто | Явный контакт администратора для dev-демо и сида; `admin@santa.local` отклоняется |
| `SANTA_CORS_ORIGINS` | `http://localhost:3300` | Разрешённые Origin фронтенда |
| `SANTA_MCP_ALLOWED_HOSTS` | пусто | Проверка Host и DNS-rebinding для MCP; при заданном списке включена всегда, в `prod` список обязателен |
| `SANTA_TRUSTED_PROXIES` | пусто | IP/CIDR доверенных прокси через запятую; X-Forwarded-For доверяется только от них, в `prod` список обязателен |
| `SANTA_REDIS_URL` | пусто в Settings; `redis://redis:6379/0` в compose | Redis для общего rate limiter; в `prod` обязателен, в `dev` без него лимитер работает в памяти |
| `SANTA_DOCS_ENABLED` | `false` в Settings; `true` в docker-compose.yml | Открывает `/docs`, `/redoc`, `/openapi.json`; в `prod` включение запрещено |
| `SANTA_SESSION_TTL_DAYS` | `30` | Срок сессии |
| `SANTA_COOKIE_SECURE` | `true` в `prod`, `false` в `dev` | Флаг Secure у cookie; в `prod` обязателен `true` |
| `SANTA_HSTS` | `true` в `prod`, `false` в `dev` | Заголовок Strict-Transport-Security (max-age=31536000; includeSubDomains); в `prod` обязателен `true` |
| `SANTA_RATE_LIMIT_AUTH_PER_MINUTE` | `30` | Лимит register/login с адреса в минуту |
| `SANTA_RATE_LIMIT_DONATIONS_PER_HOUR` | `10` | Лимит создания донатов с аккаунта в час |
| `SANTA_RATE_LIMIT_PUBLIC_PER_MINUTE` | `120` | Лимит `/feed`, `/stats`, `/leaderboard` с адреса в минуту |
| `SANTA_RATE_LIMIT_WEBHOOK_PER_MINUTE` | `60` | Лимит вебхука платежей с адреса в минуту |
| `SANTA_RATE_LIMIT_MCP_PER_MINUTE` | `120` | Лимит MCP-вызовов с токена в минуту |
| `SANTA_MAX_BODY_BYTES` | `65536` | Максимальный размер тела HTTP-запроса в байтах (413 `payload_too_large`) |
| `SANTA_WS_MAX_TOTAL_CONNECTIONS` | `1000` | Максимум одновременных WebSocket-соединений |
| `SANTA_WS_MAX_CONNECTIONS_PER_IP` | `10` | Максимум одновременных WebSocket-соединений с адреса |
| `SANTA_WS_MAX_CONNECTIONS` | нет | Синоним `SANTA_WS_MAX_TOTAL_CONNECTIONS`; если задан, имеет приоритет |
| `SANTA_WS_MAX_PER_IP` | нет | Синоним `SANTA_WS_MAX_CONNECTIONS_PER_IP`; если задан, имеет приоритет |
| `SANTA_WS_MAX_MESSAGE_BYTES` | `4096` | Максимальный размер входящего WebSocket-сообщения (иначе close 1009) |
| `SANTA_PAYMENT_WEBHOOK_SECRET` | нет (генерирует `make env`) | Секрет HMAC-SHA256 для заголовка `X-Santa-Signature` вебхука платежей; в prod от 32 символов |
| `SANTA_PAYMENT_PROVIDER` | `mock` в dev, `http` в prod | Платёжный провайдер; `mock` запрещён при `SANTA_ENV=prod` |
| `SANTA_OTP_TTL_SECONDS` | `600` | Срок жизни кода подтверждения контакта |
| `SANTA_OTP_RESEND_SECONDS` | `60` | Пауза перед повторной отправкой кода; ответ остаётся тем же |
| `SANTA_OTP_MAX_ATTEMPTS` | `5` | Число попыток проверки кода до инвалидации челленджа |
| `SANTA_AUTH_CLEANUP_INTERVAL_SECONDS` | `3600` | Период фоновой чистки истёкших `auth_sessions` и `auth_challenges` |
| `SANTA_CONTACT_SENDER_URL` | нет | URL HTTP-отправителя кодов подтверждения; в `prod` обязателен |
| `SANTA_BACKGROUND_ENABLED` | `true` | Фоновая фиксация и розыгрыш |
| `SANTA_BACKGROUND_INTERVAL_SECONDS` | `15` | Период фоновой проверки дат |
| `SANTA_LOG_LEVEL` | `INFO` | Уровень JSON-логов |
| `SANTA_TEST_DATABASE_URL` | `postgresql+asyncpg://santa:santa@localhost:5440/santa_test` | База для pytest (хост) |
| `SANTA_DEMO_API_URL` | `http://localhost:8300/api/v1` | Адрес API для `python -m santa.demo` |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | `santa` | Учётные данные PostgreSQL в compose |
| `SANTA_POSTGRES_PORT`, `SANTA_BACKEND_PORT`, `SANTA_FRONTEND_PORT` | `5440`, `8300`, `3300` | Порты хоста |
| `BACKEND_URL` | `http://backend:8000` в compose; `http://localhost:8300` по умолчанию во frontend | Внутренний адрес backend для серверного прокси frontend |
| `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_WS_URL` | `http://localhost:8300/api/v1`, `ws://localhost:8300/api/v1/ws` | Адреса backend для frontend; в `prod` передаются build args |
| `NEXT_PUBLIC_SITE_URL` | `http://localhost:3300` | Публичный адрес фронтенда (canonical, OG, sitemap) и адрес TLS-прокси в `docker-compose.prod.yml` |

## Запуск и сервисы compose

- `postgres` — postgres:16, volume `santa_pgdata`, healthcheck `pg_isready`, порт 5440 на `127.0.0.1`.
- `redis` — redis:7-alpine с `appendonly`, volume `santa_redisdata`, healthcheck `redis-cli ping`, без публикации порта.
- `migrate` — `alembic upgrade head`, стартует после healthy postgres, при недоступной БД завершается ненулевым кодом с сообщением «Не удалось подключиться к базе данных…».
- `seed` — идемпотентный сид-демо (`python -m santa.seed`), стартует после успешного `migrate`.
- `backend` — uvicorn, стартует после успешного `migrate` и healthy Redis, healthcheck по `/ready`, порт 8300 на `127.0.0.1`.
- `frontend` — сборка `./frontend`, порт 3300 на `127.0.0.1`, стартует после healthy backend.
- `docker-compose.prod.yml` — отдельный prod-стек: Caddy публикует только 80/443 и терминирует TLS, `frontend`, `backend`, `postgres` и `redis` доступны только во внутренней сети (`expose`), секреты и пароль БД обязательны из окружения, сервиса `seed` нет.

## Безопасность и деплой

- Периметр: наружу в prod смотрит только Caddy (80/443); Postgres, Redis, backend и frontend не публикуют порты на хост. В dev-compose порты привязаны к `127.0.0.1`, сервис `seed` включён только профилем `dev`.
- Прод-валидация `Settings`: при `SANTA_ENV=prod` обязательны `SANTA_COOKIE_SECURE=true`, `SANTA_HSTS=true`, непустые `SANTA_CORS_ORIGINS`, `SANTA_TRUSTED_PROXIES`, `SANTA_MCP_ALLOWED_HOSTS`, `SANTA_MCP_SCOPES`, `SANTA_REDIS_URL`, `SANTA_CONTACT_SENDER_URL`, секрет вебхука не короче 32 символов и пароль БД не `santa`; `SANTA_DOCS_ENABLED=true` запрещён, `SANTA_PAYMENT_PROVIDER=mock` запрещён. Ошибка валидации останавливает старт.
- Заголовки: backend отдаёт CSP `default-src 'none'; frame-ancestors 'none'` (кроме документации в dev при `SANTA_DOCS_ENABLED=true`), HSTS при `SANTA_HSTS=true`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`; frontend в production добавляет CSP и HSTS, в dev HSTS не отдаёт.
- MCP: `/mcp` закрыт Bearer-токенами со scopes, поддерживает ротацию через `SANTA_MCP_TOKEN_PREVIOUS`, проверяет `Host` по `SANTA_MCP_ALLOWED_HOSTS`, лимитирует вызовы по токену и пишет в аудит только префикс токена.
- Вебхук платежей: HMAC-SHA256 проверяется до разбора JSON, тело ограничено `SANTA_MAX_BODY_BYTES`, запросы лимитируются по адресу; повтор события не создаёт эффектов повторно.
- WebSocket: проверка Origin по `SANTA_CORS_ORIGINS`, лимиты соединений на адрес и всего, размера и частоты сообщений.
- Секреты: только в `.env`/окружении, `.env` с правами 600 не попадает в git и образ; `.env.example` без боевых значений. В CI — ruff, mypy, pytest с порогами покрытия (общий 85%, `modules/payments` и `modules/accounts` 90%), Playwright и `pip-audit`.

## Frontend

Next.js 16 (App Router) + React 19 + TypeScript strict + TanStack Query 5 + Tailwind CSS 4. shadcn-примитивы на Radix (диалог, вкладки) используются только во внутренних экранах, на главной — нативные `<dialog>` и серверные компоненты. Структура FSD: `src/app` (роуты и провайдеры), `src/widgets` (главная, оболочка кабинета, лента, лидеры, ЛК), `src/features` (вход, донат, админка), `src/entities` (пользователь, статистика, лидерборд, лента, донаты), `src/shared` (API-клиент, WebSocket, UI, утилиты).

Поток данных: серверные компоненты страниц читают `/stats`, `/leaderboard`, `/feed` и `/me` (по cookie `santa_session`) напрямую из `BACKEND_URL`. На главной серверный лендинг сам рисует все карточки и кладёт начальные данные в JSON-скрипт; после `load` (по idle через ~5 с или по первому взаимодействию) подгружается отдельный чанк `widgets/home-landing/model/live-runtime.tsx` с TanStack Query, WebSocket-провайдером и диалогом доната, который подменяет слоты `data-live-slot` и открывает чекаут по требованию. Внутренние экраны получают провайдеры из `(app)/layout` и `/enter`. WebSocket-провайдер (`NEXT_PUBLIC_WS_URL`, по умолчанию `ws://localhost:8300/api/v1/ws`) обновляет кеш сообщениями `hello`/`online`/`stats`/`leaderboard`/`feed`/`atmosphere_level` и переподключается с backoff. Пока сокет не подключён, запросы опрашиваются по `refetchInterval` (15–20 с). Событие `atmosphere_level` показывает глобальный баннер (aria-live).

Браузер ходит на тот же origin: `/api/v1/*` обрабатывает Route Handler `src/app/api/v1/[...path]/route.ts`, который проксирует запрос в `BACKEND_URL` и пробрасывает `cookie`, `set-cookie` и `X-CSRF-Token`. Поэтому `BACKEND_URL` задаётся в рантайме, а не на этапе сборки; в compose это `http://backend:8000` (внутренний порт backend-контейнера). Cookie сессии httpOnly, CSRF-токен читается из cookie `santa_csrf`; для мутаций клиент добавляет заголовок.

Деньги приходят в копейках и форматируются в рубли; даты UTC показываются в локальном времени браузера (`LocalDateTime`). Аватары — детерминированные SVG по `avatar_seed`, иконки — собственные инлайн-SVG. Главная — серверный лендинг с CSS-модулями и слотами для live-обновлений; в начальном JS только таймер-тикер, обёртки формы доната и кнопки подарка и загрузчик live-рантайма, ссылки на главной без prefetch; фон — AVIF/WebP из `public/bg` (скрипт `scripts/build-scene-assets.py`), шрифты Manrope и Caveat через `next/font`.

Переменные окружения: `BACKEND_URL` (по умолчанию `http://localhost:8300`, в compose `http://backend:8000`), `NEXT_PUBLIC_WS_URL`, `NEXT_PUBLIC_SITE_URL` (canonical, OG, sitemap). Тесты — Playwright с моками `page.route` и отдельным `@e2e`-спеком против живого стека; Lighthouse-бюджеты — `frontend/lighthouserc.json`.
