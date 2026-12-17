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
| `accounts` | Регистрация и вход по контакту, сессии, профиль `Me`, роли из `SANTA_ADMIN_CONTACTS` | — |
| `payments` | `PaymentProvider`, `MockPaymentProvider`, платежи `pending → paid/failed`, подтверждение платежа | `PaymentsContract` |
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

- Сессия: случайный токен, в БД только SHA-256. Транспорт: `Authorization: Bearer <token>` или httpOnly cookie `santa_session` (SameSite=Lax) + читаемая cookie `santa_csrf`.
- Мутации с cookie требуют `X-CSRF-Token`, равный cookie `santa_csrf` (double-submit, сравнение `compare_digest`).
- Паролей нет: вход по email или телефону без верификации (ограничение MVP, зафиксировано в ТЗ). Уникальность ника, email и телефона — функциональные уникальные индексы по `lower(...)`; дубликаты — 409 `contact_taken` / `nickname_taken`.
- Rate limiting в памяти процесса: вход/регистрация — по адресу клиента, создание донатов — по пользователю (10/час по умолчанию).
- Админ — флаг `is_admin`; роль выдаётся контактам из `SANTA_ADMIN_CONTACTS` при старте и сидом.
- Только параметризованные запросы SQLAlchemy; поиск и сортировки — по whitelist, `%`/`_` в поиске экранируются; лимиты и курсоры валидируются.
- Ошибки: `{"error":{"code","message","details"}}`; traceback наружу не отдаётся, подробности — в JSON-логах structlog. Заголовки безопасности выставляются middleware: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` для API-ответов (исключая `/docs`, `/redoc`, `/openapi.json`); `Strict-Transport-Security` добавляется при `SANTA_HSTS=true`. CORS — только из настроек (звёздочка запрещена валидатором).
- Аудит: все изменения и вызовы MCP пишутся в `audit_log`; секретные поля в payload маскируются (`token`, `secret`, `password`, `csrf`).
- MCP: `/mcp` закрыт Bearer-токеном `SANTA_MCP_TOKEN`; вызов инструмента пишет запись `mcp.<имя>`; разрушительные инструменты требуют `confirm=true` и без него возвращают `confirmation_required`.

## База данных

Таблицы: `users`, `auth_sessions`, `payments`, `donations`, `gifts`, `atmosphere_state`, `app_config`, `results_snapshots`, `draws`, `payouts`, `audit_log`. Миграции — Alembic (`backend/alembic`), naming convention и `compare_type` включены. Все времена — `TIMESTAMPTZ` в UTC.

## Внешние вызовы и провайдеры

`PaymentProvider` (`backend/src/santa/modules/payments/provider.py`): `create_payment`, `confirm_payment`. Реализация `MockPaymentProvider` — исход задаётся полем `outcome` (`success`/`fail`), реальные списания не выполняются; замена провайдера не затрагивает `donations`.

## Переменные окружения

Префикс `SANTA_`; значения по умолчанию — для локального compose. Секреты (`SANTA_MCP_TOKEN`) в репозиторий не коммитятся, `.env` в `.gitignore`.

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `SANTA_DATABASE_URL` | `postgresql+asyncpg://santa:santa@postgres:5432/santa` | Строка подключения SQLAlchemy async |
| `SANTA_DATABASE_ECHO` | `false` | Печать SQL в лог |
| `SANTA_MCP_TOKEN` | нет (обязателен, ≥16 символов) | Bearer-токен MCP |
| `SANTA_ENABLED_MODULES` | все 10 модулей | Список включаемых модулей через запятую |
| `SANTA_ADMIN_CONTACTS` | пусто в Settings; compose и `seed` — `admin@santa.local` | Email/телефоны администраторов через запятую |
| `SANTA_CORS_ORIGINS` | `http://localhost:3300` | Разрешённые Origin фронтенда |
| `SANTA_MCP_ALLOWED_HOSTS` | пусто | Проверка Host для MCP; пусто — выключена |
| `SANTA_SESSION_TTL_DAYS` | `30` | Срок сессии |
| `SANTA_COOKIE_SECURE` | `false` | Флаг Secure у cookie (true за TLS) |
| `SANTA_HSTS` | `false` | Заголовок Strict-Transport-Security (max-age=31536000; includeSubDomains); включать за HTTPS |
| `SANTA_RATE_LIMIT_AUTH_PER_MINUTE` | `30` | Лимит register/login с адреса в минуту |
| `SANTA_RATE_LIMIT_DONATIONS_PER_HOUR` | `10` | Лимит создания донатов с аккаунта в час |
| `SANTA_BACKGROUND_ENABLED` | `true` | Фоновая фиксация и розыгрыш |
| `SANTA_BACKGROUND_INTERVAL_SECONDS` | `15` | Период фоновой проверки дат |
| `SANTA_LOG_LEVEL` | `INFO` | Уровень JSON-логов |
| `SANTA_TEST_DATABASE_URL` | `postgresql+asyncpg://santa:santa@localhost:5440/santa_test` | База для pytest (хост) |
| `SANTA_DEMO_API_URL` | `http://localhost:8300/api/v1` | Адрес API для `python -m santa.demo` |
| `SANTA_DEMO_ADMIN_CONTACT` | `admin@santa.local` | Контакт админа для демо-сценария |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | `santa` | Учётные данные PostgreSQL в compose |
| `SANTA_POSTGRES_PORT`, `SANTA_BACKEND_PORT`, `SANTA_FRONTEND_PORT` | `5440`, `8300`, `3300` | Порты хоста |
| `BACKEND_URL` | `http://backend:8000` в compose; `http://localhost:8300` по умолчанию во frontend | Внутренний адрес backend для серверного прокси frontend |
| `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_WS_URL` | `http://localhost:8300/api/v1`, `ws://localhost:8300/api/v1/ws` | Адреса backend для frontend |

## Запуск и сервисы compose

- `postgres` — postgres:16, volume `santa_pgdata`, healthcheck `pg_isready`, порт 5440.
- `migrate` — `alembic upgrade head`, стартует после healthy postgres, при недоступной БД завершается ненулевым кодом с сообщением «Не удалось подключиться к базе данных…».
- `seed` — идемпотентный сид-демо (`python -m santa.seed`), стартует после успешного `migrate`.
- `backend` — uvicorn, стартует после успешного `seed`, healthcheck по `/ready`, порт 8300.
- `frontend` — сборка `./frontend`, порт 3300, стартует после healthy backend.

## Frontend

Next.js 16 (App Router) + React 19 + TypeScript strict + TanStack Query 5 + Tailwind CSS 4. shadcn-примитивы на Radix (диалог, вкладки) используются только во внутренних экранах, на главной — нативные `<dialog>` и серверные компоненты. Структура FSD: `src/app` (роуты и провайдеры), `src/widgets` (главная, оболочка кабинета, лента, лидеры, ЛК), `src/features` (вход, донат, админка), `src/entities` (пользователь, статистика, лидерборд, лента, донаты), `src/shared` (API-клиент, WebSocket, UI, утилиты).

Поток данных: серверные компоненты страниц читают `/stats`, `/leaderboard`, `/feed` и `/me` (по cookie `santa_session`) напрямую из `BACKEND_URL`. На главной серверный лендинг сам рисует все карточки и кладёт начальные данные в JSON-скрипт; после `load` (по idle через ~5 с или по первому взаимодействию) подгружается отдельный чанк `widgets/home-landing/model/live-runtime.tsx` с TanStack Query, WebSocket-провайдером и диалогом доната, который подменяет слоты `data-live-slot` и открывает чекаут по требованию. Внутренние экраны получают провайдеры из `(app)/layout` и `/enter`. WebSocket-провайдер (`NEXT_PUBLIC_WS_URL`, по умолчанию `ws://localhost:8300/api/v1/ws`) обновляет кеш сообщениями `hello`/`online`/`stats`/`leaderboard`/`feed`/`atmosphere_level` и переподключается с backoff. Пока сокет не подключён, запросы опрашиваются по `refetchInterval` (15–20 с). Событие `atmosphere_level` показывает глобальный баннер (aria-live).

Браузер ходит на тот же origin: `/api/v1/*` обрабатывает Route Handler `src/app/api/v1/[...path]/route.ts`, который проксирует запрос в `BACKEND_URL` и пробрасывает `cookie`, `set-cookie` и `X-CSRF-Token`. Поэтому `BACKEND_URL` задаётся в рантайме, а не на этапе сборки; в compose это `http://backend:8000` (внутренний порт backend-контейнера). Cookie сессии httpOnly, CSRF-токен читается из cookie `santa_csrf`; для мутаций клиент добавляет заголовок.

Деньги приходят в копейках и форматируются в рубли; даты UTC показываются в локальном времени браузера (`LocalDateTime`). Аватары — детерминированные SVG по `avatar_seed`, иконки — собственные инлайн-SVG. Главная — серверный лендинг с CSS-модулями и слотами для live-обновлений; в начальном JS только таймер-тикер, обёртки формы доната и кнопки подарка и загрузчик live-рантайма, ссылки на главной без prefetch; фон — AVIF/WebP из `public/bg` (скрипт `scripts/build-scene-assets.py`), шрифты Manrope и Caveat через `next/font`.

Переменные окружения: `BACKEND_URL` (по умолчанию `http://localhost:8300`, в compose `http://backend:8000`), `NEXT_PUBLIC_WS_URL`, `NEXT_PUBLIC_SITE_URL` (canonical, OG, sitemap). Тесты — Playwright с моками `page.route` и отдельным `@e2e`-спеком против живого стека; Lighthouse-бюджеты — `frontend/lighthouserc.json`.
