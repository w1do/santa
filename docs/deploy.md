# Деплой

Прод-контур — `docker-compose.prod.yml`. Наружу смотрит только Caddy на 80/443, остальные сервисы доступны во внутренней сети `santa` через `expose`. Сервиса `seed` нет.

## Сервисы

- `caddy` — TLS и обратный прокси на `frontend:3000`; конфиг `deploy/Caddyfile`, адрес сайта берёт из `NEXT_PUBLIC_SITE_URL` (переменная `SITE_ADDRESS`). Сертификаты и конфиг лежат в томах `santa_caddy_data` и `santa_caddy_config`.
- `postgres` — `postgres:16`, том `santa_pgdata`, healthcheck `pg_isready`.
- `redis` — `redis:7-alpine` с `appendonly`, том `santa_redisdata`, healthcheck `redis-cli ping`.
- `migrate` — одноразовый `alembic -c alembic.ini upgrade head`, стартует после healthy `postgres`.
- `backend` — uvicorn на 8000, стартует после успешного `migrate` и healthy `redis`, healthcheck по `/ready`.
- `backup` — `python -m santa.backup daemon` из того же образа, том `santa_backups` в `/backups`, healthcheck `python -m santa.backup health`, стартует после `migrate` и healthy `postgres`. Настройка и восстановление — в [backup.md](backup.md).
- `frontend` — Next.js standalone, стартует после healthy `backend`.

Compose сам выставляет `SANTA_ENV=prod`, `SANTA_COOKIE_SECURE=true`, `SANTA_HSTS=true`, `SANTA_DOCS_ENABLED=false`, `SANTA_REDIS_URL` на `redis://redis:6379/0`, `SANTA_TRUSTED_PROXIES` на подсеть стека, если не задано. Небезопасная конфигурация `Settings` останавливает старт backend.

## Первый запуск

1. Подготовить `.env`: `make env` создаёт его из `.env.example`, генерирует `SANTA_MCP_TOKEN`, `SANTA_CMS_TOKEN_KEY`, `SANTA_BACKUP_KEY`, `POSTGRES_PASSWORD` и ставит права 600. Затем выставить прод-значения; список и обязательность — в [env.md](env.md). В CMS должны быть заведены планы-номиналы и адрес сайта для возврата после оплаты.
2. Проверить конфигурацию: `docker compose -f docker-compose.prod.yml config --quiet`.
3. Поднять стек: `docker compose -f docker-compose.prod.yml up -d --build`. Порядок запуска: `postgres` и `redis` → `migrate` → `backend` и `backup` → `frontend` → `caddy`. Для TLS имя сайта должно указывать на хост, порты 80 и 443 открыты.
4. Проверить статус: `docker compose -f docker-compose.prod.yml ps` — сервисы `healthy`, `migrate` завершился с кодом 0.
5. Проверить `/ready` (Postgres и Redis):

   ```bash
   docker compose -f docker-compose.prod.yml exec backend \
     curl -fsS http://127.0.0.1:8000/ready
   ```

   Ответ `{"status":"ready"}`; при недоступной базе или Redis — 503 `not_ready` с `details.checks`.
6. Прогнать прод-смоук через Caddy:

   ```bash
   SMOKE_PROD_URL=https://santa.example make smoke-prod
   ```

   Скрипт `scripts/smoke.sh` в режиме `prod` проверяет, что `/docs`, `/redoc` и `/openapi.json` отвечают 404, а на `/` есть `Strict-Transport-Security` и `Content-Security-Policy`. Для самоподписанного сертификата — `SMOKE_INSECURE=1`.
7. Сделать первую копию БД: `make backup`, затем `make backup-verify BACKUP=<имя>`.

`make smoke` и `scripts/smoke.sh` без аргумента — только для dev: они делают `docker compose down -v` и поднимают dev-стек с сид-демо. На проде запускать только `make smoke-prod` или `bash scripts/smoke.sh prod`.

## Обновление

1. `make backup` и `make backup-verify BACKUP=<имя>` до выката.
2. Обновить код на хосте и пересобрать: `docker compose -f docker-compose.prod.yml up -d --build`. Сервис `migrate` применит миграции до старта `backend` и `backup`.
3. Проверить `docker compose -f docker-compose.prod.yml ps`, `/ready` и `make smoke-prod`.

Логи: `docker compose -f docker-compose.prod.yml logs -f backend` (так же `frontend`, `backup`, `caddy`). Уровень логов backend задаёт `SANTA_LOG_LEVEL`.

## Откат

Код: вернуть предыдущую ревизию репозитория и пересобрать стек тем же `up -d --build`. Образы называются `santa-backend:prod` и `santa-frontend:prod` и пересобираются на месте, поэтому откат — это сборка предыдущего кода.

Схема и данные: если релиз менял схему, восстановить копию, снятую до выката, по [backup.md](backup.md). Короткий порядок:

1. Остановить запись: `docker compose -f docker-compose.prod.yml stop backend frontend caddy`.
2. Восстановить копию в рабочую базу: `docker compose -f docker-compose.prod.yml run --rm backup python -m santa.backup restore <имя> --target-db <имя_базы> --force`.
3. Поднять сервисы: `docker compose -f docker-compose.prod.yml up -d backend frontend caddy`.
4. Проверить `/ready`, `make smoke-prod`, число пользователей и донатов.

У миграций есть `downgrade`; выполнять его можно из сервиса `migrate` (`alembic -c alembic.ini downgrade <ревизия>`), но при откате схемы данные теряются. Копия до релиза надёжнее.

## Dokploy

`docker-compose.dokploy.yml` — вариант для Dokploy: наружу только Traefik, `ports` и Caddy нет, Postgres в стек не входит. Образы backend и frontend Dokploy собирает из репозитория, `NEXT_PUBLIC_*` передаются build args из окружения. `redis` живёт только во внутренней сети `santa`, а `migrate`, `backend`, `backup` и `frontend` подключены также к `dokploy-network`, чтобы видеть внешнюю базу Dokploy и быть доступными Traefik. В `dokploy-network` у них уникальные DNS-алиасы `santa-migrate`, `santa-backend`, `santa-backup`, `santa-frontend`: имена сервисов в общей сети могут совпасть с другим стеком, поэтому внутренние обращения идут по уникальным алиасам, в частности `BACKEND_URL=http://santa-backend:8000` по умолчанию.

1. Создать базу отдельным сервисом Dokploy (PostgreSQL 16) или взять внешний сервер. Строка подключения в формате `postgresql+asyncpg://<пользователь>:<пароль>@<хост>:5432/<база>` идёт в `SANTA_DATABASE_URL`. Сервиса `postgres` в стеке нет: `migrate`, `backend`, `backup` и `/ready` работают только с этим URL. Сервис базы должен быть подключён к `dokploy-network`, иначе DNS-имя хоста из `SANTA_DATABASE_URL` не резолвится из `migrate` и `backup`. Для `backup_restore` и `verify` пользователю нужно право `CREATEDB`: они создают временную базу через служебную базу `postgres` того же сервера.
2. Создать Compose-сервис из GitHub `w1do/santa`, ветка `main`, compose path `./docker-compose.dokploy.yml`. Сеть `dokploy-network` создаёт сам Dokploy.
3. Заполнить Environment. Обязательные значения, которые требует compose:
   - база: `SANTA_DATABASE_URL`;
   - приложение: `SANTA_MCP_TOKEN`, `SANTA_CORS_ORIGINS=https://santa.w1do.ru`, `SANTA_TRUSTED_PROXIES` (CIDR сетей Traefik и стека), `SANTA_MCP_ALLOWED_HOSTS=santa.w1do.ru`, `SANTA_MCP_SCOPES`;
   - CMS и оплата: `CMS_API`, `CMS_ID`, `CMS_API_KEY`, `SANTA_CMS_TOKEN_KEY`, `SANTA_PAYMENT_RETURN_URL=https://santa.w1do.ru/donate/return`;
   - бэкапы: `SANTA_BACKUP_KEY`;
   - публичные адреса: `NEXT_PUBLIC_SITE_URL=https://santa.w1do.ru`, `NEXT_PUBLIC_API_URL=https://santa.w1do.ru/api/v1`, `NEXT_PUBLIC_WS_URL=wss://santa.w1do.ru/api/v1/ws`.
   Остальные переменные и умолчания — в [env.md](env.md). `SANTA_REDIS_URL` compose задаёт сам (`redis://redis:6379/0`), Redis живёт во внутренней сети стека с томом `redisdata`.
4. Настроить домены в Dokploy (TLS letsencrypt):

   | Домен | Путь | Сервис | Порт |
   |---|---|---|---|
   | `santa.w1do.ru` | `/` | `frontend` | 3000 |
   | `santa.w1do.ru` | `/api/v1/ws` | `backend` | 8000 |
   | `santa.w1do.ru` | `/mcp` (нужен только для внешнего MCP) | `backend` | 8000 |

   Браузер открывает WebSocket напрямую по `NEXT_PUBLIC_WS_URL`, а фронтенд WebSocket не проксирует, поэтому путь `/api/v1/ws` должен идти в `backend` и иметь приоритет над `/` (Traefik выбирает более длинное правило); путь не срезать. HTTP-API `/api/v1/*` остаётся на `frontend` через Route Handler. Для пути `/mcp` домен `santa.w1do.ru` уже входит в `SANTA_MCP_ALLOWED_HOSTS`.
5. Выполнить Deploy. Порядок запуска: `redis` → `migrate` завершился с кодом 0 → `backend` и `backup` → healthy `backend` → `frontend`. Если базы нет или пароль неверный, `migrate` завершается ошибкой и `backend` не стартует.
6. Проверить: сервисы `healthy` в Dokploy, затем

   ```bash
   curl -fsS https://santa.w1do.ru/api/v1/health
   curl -fsS https://santa.w1do.ru/ >/dev/null
   SMOKE_PROD_URL=https://santa.w1do.ru make smoke-prod
   ```

   `/ready` наружу не публикуется; его проверяет healthcheck контейнера `backend`, вручную — в терминале Dokploy: `docker compose -f docker-compose.dokploy.yml exec backend curl -fsS http://127.0.0.1:8000/ready`. WebSocket проверяется в браузере на `wss://santa.w1do.ru/api/v1/ws`, MCP — запросом с `Authorization: Bearer <SANTA_MCP_TOKEN>` на `/mcp`.
7. Первая копия БД: `docker compose -f docker-compose.dokploy.yml run --rm backup python -m santa.backup create`, затем `... run --rm backup python -m santa.backup verify <имя>`. Цели `make backup*` привязаны к `docker-compose.prod.yml`.

Обновление: копия БД, затем push в `main` и Deploy в Dokploy (или Deploy вручную); `migrate` применяет миграции до старта `backend`. Откат: вернуть предыдущий коммит в `main` (revert) и выполнить Deploy, затем при необходимости восстановить копию, снятую до выката: остановить `backend` и `frontend`, выполнить `docker compose -f docker-compose.dokploy.yml run --rm backup python -m santa.backup restore <имя> --target-db <имя_базы> --force`, поднять стек. Схема и данные восстанавливаются по [backup.md](backup.md).

### Выкат santa.w1do.ru

Прод-стек santa.w1do.ru живёт в Dokploy, проект Santa (production). База — Postgres 16 отдельным сервисом `santa-db` в сети `dokploy-network`. Compose-сервис собран из GitHub `w1do/santa`, ветка `main`, путь `./docker-compose.dokploy.yml`, autoDeploy включён: push в `main` перезапускает стек.

Домены (TLS letsencrypt): `santa.w1do.ru`, путь `/` → `frontend:3000`, путь `/api/v1/ws` → `backend:8000`. В окружении заданы `SANTA_TRUSTED_PROXIES=172.16.0.0/12` и `SANTA_MCP_SCOPES=content.read,backup.manage`; остальные переменные — по шагам выше и в [env.md](env.md).

Секреты (`SANTA_BACKUP_KEY`, `SANTA_CMS_TOKEN_KEY`, `SANTA_MCP_TOKEN`, пароль БД) лежат в vault, проект «Santa». В документацию и чат значения не попадают.

WebSocket проверять через `curl --http1.1`: по HTTP/2 upgrade не идёт.

## CI

Джоба `prod-config` в `.github/workflows/ci.yml` проверяет `docker compose -f docker-compose.prod.yml config --quiet`, `docker compose -f docker-compose.dokploy.yml config --quiet` и что `Settings` стартует в `prod` с окружением, которое собирают оба compose-файла. Локально та же проверка — `docker compose -f docker-compose.prod.yml config --quiet` и `docker compose -f docker-compose.dokploy.yml config --quiet` с заполненным `.env`.
