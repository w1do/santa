# Архитектура

## Общая схема

```
frontend (Next.js, :3300)  --REST /api/v1-->  backend (FastAPI, :8300)  -->  postgres:16
        |                                          |  \
        |                                          |   +-- MCP /mcp (Streamable HTTP, Bearer)
        |                                          |   +-- фоновая задача (сверка платежей, фиксация, розыгрыш)
        |                                          +------> CMS API (server-to-server: X-Api-Key, visitor Bearer)
        +-------- WebSocket /api/v1/ws -----------+
```

Backend — модульный монолит. Доменная логика живёт в сервисном слое, REST-роуты и MCP-инструменты — тонкие адаптеры над одними и теми же сервисами. Состояние WebSocket хранится в памяти процесса, поэтому backend рассчитан на одну реплику. Регистрация, вход и приём оплаты вынесены в headless CMS: браузер общается только с backend Santa (кроме top-level перехода на страницу оплаты CMS), все вызовы CMS идут server-to-server с `X-Api-Key`.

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
| `accounts` | Регистрация и вход через CMS visitor auth (email+пароль), локальный профиль с `users.cms_user_id`, сессии с шифрованным токеном CMS, проверка сессии через CMS, профиль `Me`, роль из `SANTA_ADMIN_CONTACTS` по email | — |
| `payments` | планы-номиналы CMS, подписка на донат, подтверждение статуса опросом и фоновой сверкой, отмена рекуррентной подписки, идемпотентность по `Idempotency-Key` и `cms_payment_id` | `PaymentsContract` |
| `cms` (пакет, не ModuleSpec) | `CmsClient`/`HttpCmsClient`/`NullCmsClient`, шифрование visitor-токена `CmsTokenCipher`, маппинг ошибок CMS | `AppContext.cms`, `AppContext.token_cipher` |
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
- Фоновая задача (lifespan, каждые ~15 с) идемпотентно фиксирует результаты после `deadline` и запускает розыгрыш после `draw_at`; она же сверяет неоплаченные платежи со статусом CMS и повторяет отмену рекуррентных подписок. Чтение лидерборда после дедлайна также фиксирует снимок.
- Платёж живёт `pending` до `SANTA_PAYMENT_TTL_SECONDS` (по умолчанию 24 ч, отсчёт от `created_at`); донат, подарок, очки и тикеты появляются только после подтверждённого статуса CMS `succeeded`/`active`, один раз и под блокировкой строки платежа. Локальные статусы платежа: `pending → paid/failed/expired`.
- Конфиг хранится в БД (`app_config`, id=1) с дефолтами: донаты с 2026-12-01T00:00Z, дедлайн и раскрытие 2027-01-11T23:59Z, розыгрыш 2027-01-12T00:00Z, `prize_fund_share=0.30`, `goal_minor=100000000`, `min_donation_minor=100`.
- Секретность: получатель не видит дарителя до `reveal_at`, в публичной ленте получатель скрыт до `reveal_at`; чужой подарок — 403.

## Аутентификация и безопасность

- Регистрация и вход — через headless CMS visitor auth: `POST /api/v1/auth/register {nickname, email, password}` и `POST /api/v1/auth/login {email, password}` вызывают CMS server-to-server с `X-Api-Key`; пароль хранится только в CMS, одноразовые коды и их отправители не используются. Регистрация отвечает 200 `{user}` с cookie, вход — 200. Santa хранит локальный профиль: `users.cms_user_id` (`String(64)`, уникальный, nullable), `nickname`, `email`-зеркало из CMS, `public_id`, `avatar_seed`, `is_admin`, очки и уровни; `phone`, `contact_verified_at` и таблица `auth_challenges` удалены. Старые профили без `cms_user_id` сохраняются для истории и при входе через CMS с тем же email могут связаться.
- Сессия: случайный токен Santa, в БД только SHA-256; токен посетителя CMS хранится в `auth_sessions.cms_token_encrypted` в зашифрованном виде (Fernet, `SANTA_CMS_TOKEN_KEY`) и браузеру не передаётся. Транспорт: httpOnly cookie `santa_session` (SameSite=Lax) + читаемая cookie `santa_csrf`; мутации с cookie требуют `X-CSRF-Token`, равный `santa_csrf` (double-submit, сравнение `compare_digest`). MCP получает session token только своим интерфейсом.
- Проверка сессии CMS: refresh-эндпоинта нет; каждый авторизованный запрос (`CurrentUser` в `api/deps.py`) вызывает CMS `GET /api/v1/auth/me`. При 401 CMS сессия Santa с этим токеном удаляется, ответ — 401 `unauthorized`; при `blocked=true` — 403 `user_blocked`; при ошибке CMS — 503/502 по маппингу. `GET /me` читает локальный профиль после этой проверки. `POST /auth/logout` требует сессию, удаляет её, очищает cookie и best-effort вызывает CMS logout; ответ 204, повтор с удалённым токеном — 401.
- Уникальность ника и email-зеркала — функциональные уникальные индексы по `lower(...)`; дубликаты — 409 `nickname_taken` / `email_taken`. Телефон не хранится и не используется для входа.
- Rate limiting: вход/регистрация — по адресу клиента (X-Forwarded-For принимается только от `SANTA_TRUSTED_PROXIES`), создание донатов — по пользователю (10/час по умолчанию), `/feed`, `/stats` и `/leaderboard` — по адресу (120/мин), MCP — по токену (120/мин); общий счётчик в Redis (`SANTA_REDIS_URL`, атомарный Lua со скользящим окном), в `dev` без Redis — в памяти процесса с предупреждением в лог. Если Redis недоступен, лимитер работает fail-open: запрос пропускается, счётчик ошибок растёт, в лог пишется предупреждение. Размер тела запроса ограничен `SANTA_MAX_BODY_BYTES` (413 `payload_too_large`).
- Админ — флаг `is_admin`; роль выдаётся только пользователю, чей email-адрес из CMS входит в `SANTA_ADMIN_CONTACTS`, при старте, регистрации и входе; телефоны в списке не используются.
- Только параметризованные запросы SQLAlchemy; поиск и сортировки — по whitelist, `%`/`_` в поиске экранируются; лимиты и курсоры валидируются.
- Ошибки: `{"error":{"code","message","details"}}`; traceback наружу не отдаётся, подробности — в JSON-логах structlog. Уровень логов задаёт `SANTA_LOG_LEVEL` (`configure_logging`), неизвестное значение даёт `INFO`; лог идёт в stdout. Заголовки безопасности выставляются middleware: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` для API-ответов (исключая документацию только при `SANTA_DOCS_ENABLED=true`); `Strict-Transport-Security` добавляется при `SANTA_HSTS=true`. Ответ 429 содержит `Retry-After`. CORS — только из настроек (звёздочка запрещена валидатором); для CMS CORS не используется.
- Аудит: все изменения и вызовы MCP пишутся в `audit_log`; секретные поля в payload маскируются (`token`, `secret`, `password`, `csrf`), ключ CMS и visitor-токен в аудит и логи не попадают.
- MCP: `/mcp` закрыт Bearer-токенами `SANTA_MCP_TOKEN`/`SANTA_MCP_TOKENS` со scopes (`SANTA_MCP_SCOPES`; `SANTA_MCP_TOKEN_PREVIOUS` для ротации); инструмент вне scope скрыт и отвечает `forbidden`; вызов пишет `mcp.<имя>` с префиксом токена; разрушительные инструменты требуют `confirm=true` и без него возвращают `confirmation_required`. MCP `auth_register`/`auth_login`/`auth_logout` работают через CMS; `auth_verify` и `payments_mock_complete` удалены. WebSocket проверяет Origin по `SANTA_CORS_ORIGINS`, ограничивает соединения (`SANTA_WS_*`), размер сообщения (`SANTA_WS_MAX_MESSAGE_BYTES`) и частоту сообщений; истёкшие `auth_sessions` удаляет фоновая задача `cleanup_expired_auth`.

## База данных

Таблицы: `users`, `auth_sessions`, `payments`, `donations`, `gifts`, `atmosphere_state`, `app_config`, `results_snapshots`, `draws`, `payouts`, `audit_log`. В `users` — `cms_user_id` (unique), `nickname`, `email`-зеркало, `avatar_seed`, `is_admin`, очки; в `auth_sessions` — `cms_token_encrypted` (шифротекст) и CSRF; в `payments` — `plan_code`, `idempotency_key`, `cms_payment_id` (unique), `cms_subscription_id`, `redirect_url`, `cms_cancel_pending`, `cms_canceled_at`, `confirmed_at`, статус `pending|paid|failed|expired`; отдельной колонки `expires_at` нет, TTL считается от `created_at`. Миграции — Alembic (`backend/alembic`), naming convention и `compare_type` включены. Все времена — `TIMESTAMPTZ` в UTC.

## Внешние вызовы и CMS

Пакет `backend/src/santa/modules/cms/` (`client.py`, `crypto.py`, `mapping.py`) — единственный адаптер к headless CMS (`CMS_API`, `CMS_ID`, `CMS_API_KEY`, `SANTA_CMS_TOKEN_KEY`). Запросы идут server-to-server на `CMS_API` + `/api/v1/...` с `X-Api-Key`; вызовы от имени посетителя добавляют `Authorization: Bearer <visitor token>`; подписка и отмена передают `Idempotency-Key`. Браузер к CMS не обращается, CORS для CMS не используется; возможен только top-level переход на `payment.redirect_url`. Таймаут — `SANTA_CMS_TIMEOUT_SECONDS`; попыток не более `SANTA_CMS_RETRY_ATTEMPTS` (включая первую) на сетевых сбоях, 5xx и 429; `Retry-After` (число секунд) соблюдается с ограничением `SANTA_CMS_RETRY_MAX_SECONDS`, иначе задержка `SANTA_CMS_RETRY_BASE_SECONDS × 2^n` с джиттером 0.5..1.5. После попыток: 429 → `too_many_attempts` для login/register, `cms_rate_limited` иначе; 5xx/сеть/таймаут → 503 `cms_unavailable`. Маппинг ошибок: login 401/422 → `invalid_credentials`, register 422 про email → `email_taken`, 401 visitor → `cms_unauthorized`/`unauthorized`, 422 → `validation_failed`, 404 → `cms_not_found`, прочее → `cms_error`. Visitor-токен хранится только на сервере в `auth_sessions.cms_token_encrypted` (Fernet) и при 401 CMS инвалидирует сессию; refresh-эндпоинта нет. Без корректных CMS-настроек используется `NullCmsClient`, вызовы дают 503 `cms_unavailable`; секреты CMS не логируются.

Платежи: планы-номиналы (100/500/1000 ₽ и т.д., любые уникальные коды) заводятся оператором в CMS через admin API/MCP; Santa читает активные планы `GET /api/v1/pay/plans`, выбирает неархивный план с `price_minor == amount_minor` и валютой RUB (первый по коду; при отсутствии — 422 `payment_plan_not_found`) и создаёт подписку `POST /api/v1/pay/subscriptions {plan_code, return_url}` с ключом CMS `donation-<payment_id>`; в ответе сохраняются `cms_subscription_id`, `cms_payment_id`, `redirect_url`. `return_url` берётся из тела доната или `SANTA_PAYMENT_RETURN_URL` (иначе 503 `payment_return_url_unavailable`); `Idempotency-Key` необязателен, без него генерируется UUID, повтор по ключу возвращает существующий платёж. Публичного GET платежа в CMS нет: статус получается через `GET /api/v1/pay/subscriptions` токеном владельца при `GET /api/v1/payments/{public_id}/status` (возврат пользователя; при ошибке CMS — 503 `cms_unavailable`) и фоновой сверкой в `run_background` (до 100 платежей `pending`/`cms_cancel_pending` за цикл, по каждому используется токен владельца из активной сессии, 401-сессии удаляются). Оплата подтверждается только статусом CMS `succeeded`/`active` (`grants_access=true`), при этом локальный статус становится `paid`; после этого в одной транзакции под `SELECT ... FOR UPDATE` создаются донат, подарок, очки, тикеты и аудит `donation_confirmed`, публикуются `DonationConfirmed`/`AtmosphereLevelReached`. Затем рекуррентная подписка (`day|month|year`) отменяется `POST /api/v1/pay/subscriptions/{subscription}/cancel` с ключом `cancel-<payment_id>`; при ошибке `cms_cancel_pending` остаётся и отмена повторяется фоном; повторные списания не создают новых эффектов. Неоплаченный платёж ждёт свежей сессии владельца и по истечении `SANTA_PAYMENT_TTL_SECONDS` от `created_at` переходит в `expired` без эффектов. Собственного обработчика уведомлений провайдера, подписи запросов и мок-провайдера нет: соответствующий маршрут, dev-маршруты и MCP `payments_mock_complete` удалены, `PaymentProvider`/`MockPaymentProvider` и их настройки удалены.

## Резервное копирование

Пакет `backend/src/santa/backup/` (`service.py`, `manifest.py`, `crypto.py`, `storage.py`, `rotation.py`, `schedule.py`, `cli.py`) — встроенный функционал: `backup_create` снимает `pg_dump -Fc -Z 6 --no-owner --no-privileges`, шифрует дамп Fernet с ключом, производным от `SANTA_BACKUP_KEY` через SHA-256, и сохраняет файл `santa-YYYYmmddTHHMMSSZ.dump.enc` с манифестом `*.manifest.json` (UTC-время, размер, имя базы, SHA-256 дампа и зашифрованного файла). Хранилище — локальный каталог `SANTA_BACKUP_DIR` (в prod том `santa_backups` в `/backups`) и опционально S3-совместимый endpoint (path-style, подпись AWS Signature V4 через httpx, без новых зависимостей). При настроенном S3 копия пишется в оба хранилища, чтение при отсутствии локального файла идёт из S3, ротация удаляет в обоих. `backup_list` объединяет манифесты; `backup_restore` проверяет манифест и SHA-256, по умолчанию восстанавливает во временную базу `santa_restore_<hex>` и удаляет её после снятия счёта строк, в указанную базу восстанавливает через `pg_restore --clean --if-exists`, а рабочую БД перезаписывает только с `--force`/`confirm=true`; `backup_verify` дополнительно проверяет наличие ключевых таблиц и отдаёт счёт строк. Ротация хранит последние копии за `SANTA_BACKUP_KEEP_DAILY` дней, `SANTA_BACKUP_KEEP_WEEKLY` недель и `SANTA_BACKUP_KEEP_MONTHLY` месяцев (объединение окон). CLI — `python -m santa.backup create|list|restore|verify|rotate|daemon|health`. MCP-инструменты `backup_create`, `backup_list`, `backup_restore` требуют scope `backup.manage`; `backup_restore` без `confirm=true` отвечает `confirmation_required`. В прод-стеке сервис `backup` из того же образа запускает `python -m santa.backup daemon` по `SANTA_BACKUP_SCHEDULE` (UTC, `HH:MM`), пишет heartbeat для healthcheck, стартует после `migrate` и healthy `postgres` и монтирует `santa_backups`; в backend тот же том смонтирован в `/backups`; в образ добавлен `postgresql-client-16`. В `prod` при `SANTA_BACKUP_ENABLED=true` ключ обязателен и проверяется на длину и стойкость.

## Переменные окружения

Префикс `SANTA_` у настроек Santa; CMS-переменные `CMS_API`, `CMS_ID`, `CMS_API_KEY` задаются заказчиком (допускаются алиасы `SANTA_CMS_API`, `SANTA_CMS_ID`, `SANTA_CMS_API_KEY`). Значения по умолчанию — из `Settings` (`backend/src/santa/settings.py`), отличия локального compose указаны в строках. Секреты (`SANTA_MCP_TOKEN`, `SANTA_CMS_TOKEN_KEY`, `CMS_API_KEY`) в репозиторий не коммитятся, `.env` в `.gitignore`.

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `CMS_API` | нет (обязателен в prod) | База API headless CMS без пути, например `https://backend.w1do.ru`; запросы идут на `CMS_API` + `/api/v1/...`; в dev при отсутствии используется `NullCmsClient` (503) |
| `CMS_ID` | нет (обязателен в prod) | Идентификатор проекта CMS; в site-запросах проект определяется `X-Api-Key`, отдельный заголовок не передаётся |
| `CMS_API_KEY` | нет (обязателен в prod) | Секретный проектный ключ CMS в заголовке `X-Api-Key`; не логируется и не отдаётся клиенту |
| `SANTA_CMS_TOKEN_KEY` | нет (обязателен в prod; в dev при пустом — производный от MCP-токена/дев-значения) | Ключ Fernet для шифрования visitor-токена CMS в `auth_sessions.cms_token_encrypted`; невалидная строка преобразуется в ключ через SHA-256 |
| `SANTA_CMS_FAKE` | `false` (в `.env.example` для dev/e2e — `true`; в prod запрещён валидацией) | Встроенная fake CMS в процессе backend для dev/e2e: регистрация/вход, планы 100/500/1000 ₽ и локальная страница оплаты; в prod старт с ней запрещён |
| `SANTA_CMS_SESSION_CACHE_SECONDS` | `30` | TTL in-memory кэша проверки сессии CMS (`GET /api/v1/auth/me`) по хэшу сессии; `0` — кэш выключен; logout и 401 сбрасывают запись |
| `SANTA_CMS_TIMEOUT_SECONDS` | `5` | Таймаут одного HTTP-запроса к CMS |
| `SANTA_CMS_RETRY_ATTEMPTS` | `4` | Всего попыток запроса к CMS (включая первую) при 429/5xx/сетевой ошибке |
| `SANTA_CMS_RETRY_BASE_SECONDS` | `0.2` | Базовая пауза экспоненциального backoff к CMS |
| `SANTA_CMS_RETRY_MAX_SECONDS` | `3` | Верхняя граница задержки backoff и `Retry-After` (в секундах) |
| `SANTA_PAYMENT_TTL_SECONDS` | `86400` (24 ч) | Срок жизни неоплаченного платежа (от `created_at`) до статуса `expired` |
| `SANTA_PAYMENT_RETURN_URL` | `http://localhost:3300/` в dev; в prod обязателен (алиас `PAYMENT_RETURN_URL`) | URL возврата после оплаты, если он не передан в теле доната; должен быть адресом сайта в настройках CMS |
| `SANTA_ENV` | `prod` в Settings; `dev` в docker-compose.yml | Окружение: `dev` или `prod`; в `prod` обязательны безопасные флаги, CORS, доверенные прокси, MCP-хосты, Redis, CMS-настройки, сильный пароль БД |
| `SANTA_DATABASE_URL` | `postgresql+asyncpg://santa:santa@localhost:5440/santa` в Settings; `postgresql+asyncpg://santa:santa@postgres:5432/santa` в compose | Строка подключения SQLAlchemy async |
| `SANTA_DATABASE_ECHO` | `false` | Печать SQL в лог |
| `SANTA_MCP_TOKEN` | нет (нужен `SANTA_MCP_TOKEN` или `SANTA_MCP_TOKENS`, ≥16 символов) | Bearer-токен MCP с полными правами |
| `SANTA_MCP_TOKEN_PREVIOUS` | пусто | Предыдущий MCP-токен на время ротации; принимается одновременно с `SANTA_MCP_TOKEN` |
| `SANTA_MCP_TOKENS` | пусто | MCP-токены со scope: `токен:scope[,..]`, токены через `;` или перенос строки |
| `SANTA_MCP_SCOPES` | пусто (все) | Разрешённые scopes MCP через запятую: `content.read`, `content.write`, `payments.write`, `backup.manage`, `admin`, `auth`; в `prod` обязателен непустой список |
| `SANTA_ENABLED_MODULES` | все 10 модулей | Список включаемых модулей через запятую |
| `SANTA_ADMIN_CONTACTS` | пусто | Email администраторов через запятую; роль по email-зеркалу из CMS, телефоны не используются |
| `SANTA_DEMO_ADMIN_CONTACT` | пусто | Явный email администратора для dev-демо и сида; `admin@santa.local` отклоняется |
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
| `SANTA_RATE_LIMIT_MCP_PER_MINUTE` | `120` | Лимит MCP-вызовов с токена в минуту |
| `SANTA_MAX_BODY_BYTES` | `65536` | Максимальный размер тела HTTP-запроса в байтах (413 `payload_too_large`) |
| `SANTA_WS_MAX_TOTAL_CONNECTIONS` | `1000` | Максимум одновременных WebSocket-соединений |
| `SANTA_WS_MAX_CONNECTIONS_PER_IP` | `10` | Максимум одновременных WebSocket-соединений с адреса |
| `SANTA_WS_MAX_CONNECTIONS` | нет | Синоним `SANTA_WS_MAX_TOTAL_CONNECTIONS`; если задан, имеет приоритет |
| `SANTA_WS_MAX_PER_IP` | нет | Синоним `SANTA_WS_MAX_CONNECTIONS_PER_IP`; если задан, имеет приоритет |
| `SANTA_WS_MAX_MESSAGE_BYTES` | `4096` | Максимальный размер входящего WebSocket-сообщения (иначе close 1009) |
| `SANTA_AUTH_CLEANUP_INTERVAL_SECONDS` | `3600` | Период фоновой чистки истёкших `auth_sessions` |
| `SANTA_BACKGROUND_ENABLED` | `true` | Фоновая сверка платежей, фиксация и розыгрыш |
| `SANTA_BACKGROUND_INTERVAL_SECONDS` | `15` | Период фоновой проверки дат, сверки платежей и отмены подписок |
| `SANTA_LOG_LEVEL` | `INFO` | Уровень JSON-логов |
| `SANTA_BACKUP_ENABLED` | `false` в `Settings`; `true` в `docker-compose.prod.yml` | Включает проверку ключа в `prod` и демон `backup`; при `false` демон завершается ошибкой `backup_disabled`. MCP-инструменты `backup_*` доступны по scope `backup.manage` |
| `SANTA_BACKUP_DIR` | `backups` в `Settings`; `/backups` в compose | Каталог локального хранилища копий (том `santa_backups`) |
| `SANTA_BACKUP_KEY` | нет (обязателен в `prod` при `SANTA_BACKUP_ENABLED=true`) | Ключ шифрования копий (Fernet после SHA-256); не короче 32 случайных символов, не логируется |
| `SANTA_BACKUP_KEEP_DAILY` | `7` | Сколько последних дней хранить при ротации |
| `SANTA_BACKUP_KEEP_WEEKLY` | `4` | Сколько последних недель хранить при ротации |
| `SANTA_BACKUP_KEEP_MONTHLY` | `12` | Сколько последних месяцев хранить при ротации |
| `SANTA_BACKUP_SCHEDULE` | `03:30` | Время ежедневной копии в UTC, `HH:MM` |
| `SANTA_BACKUP_S3_ENDPOINT` | пусто | S3-совместимый endpoint; вместе с bucket и ключами включает внешнее хранилище |
| `SANTA_BACKUP_S3_BUCKET` | пусто | Бакет S3 |
| `SANTA_BACKUP_S3_ACCESS_KEY` | пусто | Access key S3 (SecretStr) |
| `SANTA_BACKUP_S3_SECRET_KEY` | пусто | Secret key S3 (SecretStr) |
| `SANTA_BACKUP_S3_REGION` | `us-east-1` | Регион для подписи S3 |
| `SANTA_TEST_DATABASE_URL` | `postgresql+asyncpg://santa:santa@localhost:5440/santa_test` | База для pytest (хост) |
| `SANTA_DEMO_API_URL` | `http://localhost:8300/api/v1` | Адрес API для `python -m santa.demo` |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | `santa` | Учётные данные PostgreSQL в compose |
| `SANTA_POSTGRES_PORT`, `SANTA_BACKEND_PORT`, `SANTA_FRONTEND_PORT` | `5440`, `8300`, `3300` | Порты хоста |
| `BACKEND_URL` | `http://santa-backend:8000` в `docker-compose.dokploy.yml` (`http://backend:8000` в остальных compose); `http://localhost:8300` по умолчанию во frontend | Внутренний адрес backend для серверного прокси frontend |
| `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_WS_URL` | `http://localhost:8300/api/v1`, `ws://localhost:8300/api/v1/ws` | Адреса backend для frontend; в `prod` передаются build args |
| `NEXT_PUBLIC_SITE_URL` | `http://localhost:3300` | Публичный адрес фронтенда (canonical, OG, sitemap) и адрес TLS-прокси в `docker-compose.prod.yml` |

## Запуск и сервисы compose

- `postgres` — postgres:16, volume `santa_pgdata`, healthcheck `pg_isready`, порт 5440 на `127.0.0.1`.
- `redis` — redis:7-alpine с `appendonly`, volume `santa_redisdata`, healthcheck `redis-cli ping`, без публикации порта.
- `migrate` — `alembic upgrade head`, стартует после healthy postgres, при недоступной БД завершается ненулевым кодом с сообщением «Не удалось подключиться к базе данных…».
- `seed` — идемпотентный сид-демо (`python -m santa.seed`), стартует после успешного `migrate`.
- `backend` — uvicorn, стартует после успешного `migrate` и healthy Redis, healthcheck по `/ready`, порт 8300 на `127.0.0.1`. `/ready` проверяет Postgres (`SELECT 1`) и, если задан `SANTA_REDIS_URL`, пинг Redis; ответ 200 `{"status":"ready"}` или 503 `not_ready` с `details.checks`.
- `backup` — `python -m santa.backup daemon`, тот же образ backend с `postgresql-client-16`, том `santa_backups`, стартует после `migrate` и healthy `postgres`, healthcheck по heartbeat, ежедневная копия и ротация.
- `frontend` — сборка `./frontend`, порт 3300 на `127.0.0.1`, стартует после healthy backend.
- `docker-compose.prod.yml` — отдельный prod-стек: Caddy публикует только 80/443 и терминирует TLS, `frontend`, `backend`, `backup`, `postgres` и `redis` доступны только во внутренней сети (`expose`), секреты и пароль БД обязательны из окружения, сервиса `seed` нет.
- `docker-compose.dokploy.yml` — вариант для Dokploy: без `ports` и Caddy, наружу только Traefik в `dokploy-network`, Postgres вынесен в отдельный сервис Dokploy и задаётся `SANTA_DATABASE_URL`, `redis`, `migrate`, `backend`, `backup` и `frontend` собираются из репозитория; `migrate`, `backend`, `backup` и `frontend` подключены также к `dokploy-network` с уникальными алиасами `santa-migrate`, `santa-backend`, `santa-backup` и `santa-frontend` (домен на `frontend:3000`, путь `/api/v1/ws` и при необходимости `/mcp` на `backend:8000`). Порядок выката — в [docs/deploy.md](docs/deploy.md#dokploy).

## Безопасность и деплой

- Периметр: наружу в prod смотрит только Caddy (80/443); Postgres, Redis, backend и frontend не публикуют порты на хост. В dev-compose порты привязаны к `127.0.0.1`, сервис `seed` включён только профилем `dev`.
- Прод-валидация `Settings`: при `SANTA_ENV=prod` обязательны `SANTA_COOKIE_SECURE=true`, `SANTA_HSTS=true`, непустые `SANTA_CORS_ORIGINS`, `SANTA_TRUSTED_PROXIES`, `SANTA_MCP_ALLOWED_HOSTS`, `SANTA_MCP_SCOPES`, `SANTA_REDIS_URL`, `CMS_API`, `CMS_ID`, `CMS_API_KEY`, `SANTA_CMS_TOKEN_KEY`, `SANTA_PAYMENT_RETURN_URL`, пароль БД не `santa`, а при `SANTA_BACKUP_ENABLED=true` — сильный `SANTA_BACKUP_KEY`; `SANTA_DOCS_ENABLED=true` запрещён. Ошибка валидации останавливает старт.
- Заголовки: backend отдаёт CSP `default-src 'none'; frame-ancestors 'none'` (кроме документации в dev при `SANTA_DOCS_ENABLED=true`), HSTS при `SANTA_HSTS=true`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`; frontend CSP с nonce на каждый запрос формирует `frontend/src/proxy.ts` (nonce передаётся в запрос через `x-nonce`), `frontend/next.config.ts` отдаёт остальные заголовки и HSTS в production (в dev HSTS не выставляется).
- MCP: `/mcp` закрыт Bearer-токенами со scopes, поддерживает ротацию через `SANTA_MCP_TOKEN_PREVIOUS`, проверяет `Host` по `SANTA_MCP_ALLOWED_HOSTS`, лимитирует вызовы по токену и пишет в аудит только префикс токена.
- CMS: вызовы только server-to-server, `X-Api-Key` и visitor-токен не попадают в браузер, логи и аудит; visitor-токен шифруется Fernet; вход/донат ограничены rate limit, мутации с cookie — CSRF; неоплаченный платёж истекает по `SANTA_PAYMENT_TTL_SECONDS`.
- WebSocket: проверка Origin по `SANTA_CORS_ORIGINS`, лимиты соединений на адрес и всего, размера и частоты сообщений.
- Секреты: только в `.env`/окружении, `.env` с правами 600 не попадает в git и образ; `.env.example` без боевых значений, значения `CMS_API_KEY`, `SANTA_CMS_TOKEN_KEY`, `SANTA_BACKUP_KEY` и ключей S3 не печатаются. В CI — ruff, mypy, pytest с порогами покрытия (общий 85%, `modules/payments` и `modules/accounts` 90%), интеграционный тест бэкапа с `postgresql-client-16`, Playwright, `pip-audit` и джоба `prod-config`: `docker compose -f docker-compose.prod.yml config --quiet`, `docker compose -f docker-compose.dokploy.yml config --quiet` и старт `Settings` в `prod` с окружением из обоих compose.

## Frontend

Next.js 16 (App Router) + React 19 + TypeScript strict + TanStack Query 5 + Tailwind CSS 4. shadcn-примитивы на Radix (диалог, вкладки) используются только во внутренних экранах, на главной — нативные `<dialog>` и серверные компоненты. Структура FSD: `src/app` (роуты и провайдеры), `src/widgets` (главная, оболочка кабинета, лента, лидеры, ЛК), `src/features` (вход, донат, админка), `src/entities` (пользователь, статистика, лидерборд, лента, донаты), `src/shared` (API-клиент, WebSocket, UI, утилиты).

Поток данных: серверные компоненты страниц читают `/stats`, `/leaderboard`, `/feed` и `/me` (по cookie `santa_session`) напрямую из `BACKEND_URL`. Вход и регистрация — формы email+пароль (регистрация добавляет ник) через API Santa; ввод кода и dev-код удалены. Донат выбирает номинал, отправляет `POST /donations` с `Idempotency-Key` и переходит по `redirect_url` CMS; возврат на `/me?payment=<id>` опрашивает `GET /payments/{public_id}/status` каждые 2,5 с (до 60 с) до терминального статуса. На главной серверный лендинг сам рисует все карточки и кладёт начальные данные в JSON-скрипт; после `load` (по idle через ~5 с или по первому взаимодействию) подгружается отдельный чанк `widgets/home-landing/model/live-runtime.tsx` с TanStack Query, WebSocket-провайдером и диалогом доната, который подменяет слоты `data-live-slot` и открывает чекаут по требованию. Внутренние экраны получают провайдеры из `(app)/layout` и `/enter`. WebSocket-провайдер (`NEXT_PUBLIC_WS_URL`, по умолчанию `ws://localhost:8300/api/v1/ws`) обновляет кеш сообщениями `hello`/`online`/`stats`/`leaderboard`/`feed`/`atmosphere_level` и переподключается с backoff. Пока сокет не подключён, запросы опрашиваются по `refetchInterval` (15–20 с). Событие `atmosphere_level` показывает глобальный баннер (aria-live). Браузер не обращается к CMS напрямую.

Браузер ходит на тот же origin: `/api/v1/*` обрабатывает Route Handler `src/app/api/v1/[...path]/route.ts`, который проксирует запрос в `BACKEND_URL` и пробрасывает `cookie`, `set-cookie` и `X-CSRF-Token`. Поэтому `BACKEND_URL` задаётся в рантайме, а не на этапе сборки; в `docker-compose.dokploy.yml` это `http://santa-backend:8000` (уникальный алиас в `dokploy-network`), в остальных compose — `http://backend:8000` (внутренний порт backend-контейнера). Cookie сессии httpOnly, CSRF-токен читается из cookie `santa_csrf`; для мутаций клиент добавляет заголовок.

Деньги приходят в копейках и форматируются в рубли; даты UTC показываются в локальном времени браузера (`LocalDateTime`). Аватары — детерминированные SVG по `avatar_seed`, иконки — собственные инлайн-SVG. Главная — серверный лендинг с CSS-модулями и слотами для live-обновлений; в начальном JS только таймер-тикер, обёртки формы доната и кнопки подарка и загрузчик live-рантайма, ссылки на главной без prefetch; фон — AVIF/WebP из `public/bg` (скрипт `scripts/build-scene-assets.py`), шрифты Manrope и Caveat через `next/font`.

Переменные окружения: `BACKEND_URL` (по умолчанию `http://localhost:8300`, в compose `http://backend:8000`, в Dokploy `http://santa-backend:8000`), `NEXT_PUBLIC_WS_URL`, `NEXT_PUBLIC_SITE_URL` (canonical, OG, sitemap). Тесты — Playwright с моками `page.route` и отдельным `@e2e`-спеком против живого стека; Lighthouse-бюджеты — `frontend/lighthouserc.json`.
