# Переменные окружения

Источник имён — `.env.example` и `backend/src/santa/settings.py`. Секреты помечены, их значения не хранятся в репозитории и не печатаются. Обязательность в prod: «да» — старт без переменной невозможен (compose или валидатор `Settings`), «нет» — есть безопасное умолчание.

## Backend и общие

| Переменная | В prod | Назначение | Где используется |
|---|---|---|---|
| `SANTA_ENV` | да, задаёт compose (`prod`) | `dev` или `prod`; в prod включает проверки безопасности | backend, compose |
| `SANTA_DATABASE_URL` (секрет) | да | строка подключения SQLAlchemy async; пароль проверяется в prod | backend, compose |
| `SANTA_DATABASE_ECHO` | нет | печать SQL-запросов в лог | backend |
| `SANTA_MCP_TOKEN` (секрет) | да (compose требует; нужен хотя бы один из `SANTA_MCP_TOKEN`/`SANTA_MCP_TOKENS`) | Bearer-токен MCP с полными правами | backend |
| `SANTA_MCP_TOKEN_PREVIOUS` (секрет) | нет | предыдущий MCP-токен на время ротации | backend |
| `SANTA_MCP_TOKENS` (секрет) | нет, альтернатива `SANTA_MCP_TOKEN` | токены со scope в формате `токен:scope[,..]`, несколько — через `;` или перенос строки | backend |
| `SANTA_MCP_SCOPES` | да | разрешённые scopes через запятую; для `backup_*` нужен `backup.manage` | backend |
| `SANTA_ENABLED_MODULES` | нет | список включаемых модулей | backend |
| `SANTA_ADMIN_CONTACTS` | нет | email администраторов через запятую | backend |
| `SANTA_DEMO_ADMIN_CONTACT` | нет | email администратора для dev-демо и сида | backend, Makefile |
| `SANTA_CORS_ORIGINS` | да | разрешённые Origin фронтенда | backend |
| `SANTA_MCP_ALLOWED_HOSTS` | да | домены для проверки Host и DNS-rebinding в MCP | backend |
| `SANTA_TRUSTED_PROXIES` | да | IP/CIDR доверенных прокси для `X-Forwarded-For` | backend |
| `SANTA_REDIS_URL` | да | Redis для общего rate limiter и проверки в `/ready`; в dev без него лимитер в памяти | backend, compose |
| `SANTA_DOCS_ENABLED` | нет, в prod запрещён | открывает `/docs`, `/redoc`, `/openapi.json` | backend |
| `SANTA_SESSION_TTL_DAYS` | нет | срок жизни сессии | backend |
| `SANTA_COOKIE_SECURE` | да, compose выставляет | флаг Secure у cookie | backend, compose |
| `SANTA_HSTS` | да, compose выставляет | заголовок `Strict-Transport-Security` | backend, compose |
| `SANTA_RATE_LIMIT_AUTH_PER_MINUTE` | нет | лимит входа и регистрации с адреса | backend |
| `SANTA_RATE_LIMIT_DONATIONS_PER_HOUR` | нет | лимит создания донатов с аккаунта | backend |
| `SANTA_RATE_LIMIT_PUBLIC_PER_MINUTE` | нет | лимит `/feed`, `/stats`, `/leaderboard` с адреса | backend |
| `SANTA_RATE_LIMIT_MCP_PER_MINUTE` | нет | лимит MCP-вызовов с токена | backend |
| `SANTA_MAX_BODY_BYTES` | нет | максимальный размер тела запроса | backend |
| `SANTA_WS_MAX_TOTAL_CONNECTIONS` | нет | максимум одновременных WebSocket-соединений | backend |
| `SANTA_WS_MAX_CONNECTIONS_PER_IP` | нет | максимум WebSocket-соединений с адреса | backend |
| `SANTA_WS_MAX_CONNECTIONS` | нет | синоним `SANTA_WS_MAX_TOTAL_CONNECTIONS`, имеет приоритет | backend |
| `SANTA_WS_MAX_PER_IP` | нет | синоним `SANTA_WS_MAX_CONNECTIONS_PER_IP`, имеет приоритет | backend |
| `SANTA_WS_MAX_MESSAGE_BYTES` | нет | максимальный размер входящего WebSocket-сообщения | backend |
| `SANTA_AUTH_CLEANUP_INTERVAL_SECONDS` | нет | период чистки истёкших сессий | backend |
| `CMS_API` (алиас `SANTA_CMS_API`) | да | базовый адрес API headless CMS | backend |
| `CMS_ID` (алиас `SANTA_CMS_ID`) | да | идентификатор проекта CMS | backend |
| `CMS_API_KEY` (секрет, алиас `SANTA_CMS_API_KEY`) | да | ключ CMS в заголовке `X-Api-Key` | backend |
| `SANTA_CMS_TOKEN_KEY` (секрет) | да | ключ Fernet для токена посетителя CMS в `auth_sessions` | backend |
| `SANTA_CMS_FAKE` | нет, в prod запрещён | встроенная fake CMS для dev и e2e | backend |
| `SANTA_CMS_SESSION_CACHE_SECONDS` | нет | TTL кэша проверки сессии CMS | backend |
| `SANTA_CMS_TIMEOUT_SECONDS` | нет | таймаут запроса к CMS | backend |
| `SANTA_CMS_RETRY_ATTEMPTS` | нет | число попыток запроса к CMS | backend |
| `SANTA_CMS_RETRY_BASE_SECONDS` | нет | база экспоненциального backoff к CMS | backend |
| `SANTA_CMS_RETRY_MAX_SECONDS` | нет | верхняя граница задержки и `Retry-After` к CMS | backend |
| `SANTA_PAYMENT_TTL_SECONDS` | нет | срок жизни неоплаченного платежа | backend |
| `SANTA_PAYMENT_RETURN_URL` (алиас `PAYMENT_RETURN_URL`) | да | URL возврата после оплаты | backend |
| `SANTA_BACKGROUND_ENABLED` | нет | фоновая фиксация, розыгрыш и сверка платежей | backend |
| `SANTA_BACKGROUND_INTERVAL_SECONDS` | нет | период фоновой задачи | backend |
| `SANTA_LOG_LEVEL` | нет | уровень JSON-логов structlog | backend |

## Резервное копирование

| Переменная | В prod | Назначение | Где используется |
|---|---|---|---|
| `SANTA_BACKUP_ENABLED` | нет; compose по умолчанию включает; при включённом в prod нужен сильный ключ | проверка ключа в `Settings` и запуск `daemon`; при `false` демон завершается ошибкой `backup_disabled` | backend, compose |
| `SANTA_BACKUP_DIR` | нет, compose задаёт `/backups` | каталог локального хранилища копий | backend |
| `SANTA_BACKUP_KEY` (секрет) | да | ключ шифрования копий (Fernet после SHA-256) | backend, compose |
| `SANTA_BACKUP_KEEP_DAILY` | нет | сколько последних дней хранить | backend |
| `SANTA_BACKUP_KEEP_WEEKLY` | нет | сколько последних недель хранить | backend |
| `SANTA_BACKUP_KEEP_MONTHLY` | нет | сколько последних месяцев хранить | backend |
| `SANTA_BACKUP_SCHEDULE` | нет | время ежедневной копии в UTC, `HH:MM` | backend |
| `SANTA_BACKUP_S3_ENDPOINT` | нет; четыре поля S3 задаются вместе | endpoint S3-совместимого хранилища | backend |
| `SANTA_BACKUP_S3_BUCKET` | нет | бакет S3 | backend |
| `SANTA_BACKUP_S3_ACCESS_KEY` (секрет) | нет | access key S3 | backend |
| `SANTA_BACKUP_S3_SECRET_KEY` (секрет) | нет | secret key S3 | backend |
| `SANTA_BACKUP_S3_REGION` | нет | регион для подписи S3 | backend |

## Compose, dev и тесты

| Переменная | В prod | Назначение | Где используется |
|---|---|---|---|
| `POSTGRES_USER` | да | пользователь PostgreSQL в compose | compose |
| `POSTGRES_PASSWORD` (секрет) | да | пароль PostgreSQL; должен совпадать с паролем в `SANTA_DATABASE_URL` | compose |
| `POSTGRES_DB` | да | имя базы в compose | compose |
| `SANTA_POSTGRES_PORT` | нет | порт postgres на хосте в dev-стеке | compose (dev), Makefile, smoke.sh |
| `SANTA_BACKEND_PORT` | нет | порт backend на хосте в dev-стеке | compose (dev), Makefile, smoke.sh |
| `SANTA_FRONTEND_PORT` | нет | порт frontend на хосте в dev-стеке | compose (dev), Makefile, smoke.sh |
| `SANTA_TEST_DATABASE_URL` (секрет) | нет | база для pytest | backend (tests), Makefile |
| `SANTA_DEMO_API_URL` | нет | адрес API для демо-сценария | backend (demo) |
| `BACKEND_URL` | нет, compose задаёт адрес сервиса backend | адрес backend для серверных компонентов и прокси `/api/v1`; в Dokploy по умолчанию `http://santa-backend:8000` — уникальный DNS-алиас в сети `dokploy-network` | frontend, compose |
| `NEXT_PUBLIC_API_URL` | да | публичный адрес API для сборки фронтенда | frontend, compose |
| `NEXT_PUBLIC_WS_URL` | да | публичный адрес WebSocket | frontend, compose |
| `NEXT_PUBLIC_SITE_URL` | да | публичный адрес сайта: canonical, OG, sitemap и `SITE_ADDRESS` для Caddy | frontend, compose, caddy |

`SITE_ADDRESS` в Caddy не задаётся в `.env` отдельно: compose подставляет в него значение `NEXT_PUBLIC_SITE_URL`. Переменные `SANTA_CMS_API`, `SANTA_CMS_ID`, `SANTA_CMS_API_KEY`, `PAYMENT_RETURN_URL` — алиасы основных имён, использовать их одновременно не нужно.

В `docker-compose.dokploy.yml` сервиса `postgres` нет: `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` нужны только `docker-compose.prod.yml`, а приложение, `migrate`, `backup` и `/ready` работают с внешней базой из `SANTA_DATABASE_URL`. `SANTA_REDIS_URL` там задан как `redis://redis:6379/0`: `redis` подключён только к внутренней сети `santa`. `migrate`, `backend`, `backup` и `frontend` подключены также к `dokploy-network` с уникальными алиасами `santa-migrate`, `santa-backend`, `santa-backup` и `santa-frontend`; при переопределении `BACKEND_URL` используйте уникальный алиас, а не имя `backend`. `SANTA_TRUSTED_PROXIES` там обязателен из окружения (сети Traefik `dokploy-network` и внутренней сети стека), а `NEXT_PUBLIC_SITE_URL` задаёт публичный домен для Traefik. Состав обязательных переменных и домены — в [deploy.md](deploy.md#dokploy).
