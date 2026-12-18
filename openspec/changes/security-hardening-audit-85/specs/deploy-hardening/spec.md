# Spec Delta

## Purpose
Дельта описывает прод-режим настроек и запуска, сетевой периметр compose, закрепление зависимостей и CI, тесты на миграциях с порогами покрытия, а также гигиену репозитория: исходник PNG для ассетов и синхронизацию документации с таблицей переменных окружения.

## ADDED Requirements

### Requirement: Прод-режим настроек
`Settings` SHALL иметь `env` (`dev` или `prod`, по умолчанию `dev`). При `SANTA_ENV=prod` MUST требоваться `SANTA_COOKIE_SECURE=true`, `SANTA_HSTS=true`, непустые `SANTA_CORS_ORIGINS`, `SANTA_TRUSTED_PROXIES`, `SANTA_MCP_ALLOWED_HOSTS`, `SANTA_MCP_SCOPES`, `SANTA_REDIS_URL`, `SANTA_PAYMENT_WEBHOOK_SECRET` от 32 символов и `SANTA_CONTACT_SENDER_URL`; MUST запрещаться `SANTA_PAYMENT_PROVIDER=mock` и пароль БД `santa` или пустой. Ошибка MUST останавливать старт.

#### Scenario: Prod с небезопасными флагами
- **WHEN** сервис стартует с `SANTA_ENV=prod`, `SANTA_COOKIE_SECURE=false` или `SANTA_HSTS=false`
- **THEN** приложение не стартует и указывает небезопасные параметры в ошибке настроек

#### Scenario: Prod с паролем по умолчанию
- **WHEN** `SANTA_ENV=prod` и в `SANTA_DATABASE_URL` или `POSTGRES_PASSWORD` используется `santa`
- **THEN** старт и `make env` для prod отклоняют значение

#### Scenario: Полный прод-набор
- **WHEN** переданы все обязательные prod-переменные с корректными значениями
- **THEN** приложение стартует, cookie получает `Secure`, ответы содержат HSTS

### Requirement: Закрытая документация API
При `SANTA_DOCS_ENABLED=false` (значение по умолчанию) маршруты `/docs`, `/redoc`, `/openapi.json`, `/docs/oauth2-redirect` MUST отвечать 404, а CSP должен закрывать все ответы, включая бывшие исключения документации. В `SANTA_ENV=prod` включение `SANTA_DOCS_ENABLED=true` MUST быть запрещено.

#### Scenario: Документация закрыта в prod
- **WHEN** запрос приходит на `/docs`, `/redoc` или `/openapi.json` в prod-режиме
- **THEN** API отвечает 404, спецификация OpenAPI наружу не отдаётся

#### Scenario: Документация в dev
- **WHEN** в `SANTA_ENV=dev` задано `SANTA_DOCS_ENABLED=true`
- **THEN** `/docs` и `/openapi.json` открываются, CSP-исключения действуют только для dev

### Requirement: Прод-compose с TLS-прокси
`docker-compose.prod.yml` SHALL содержать TLS-прокси только на 80/443. `postgres`, `backend`, `frontend` MUST не публиковать порты на хосте, общаться через `expose`; `postgres` MUST иметь volume и сильный пароль из окружения. `frontend` MUST получать `NEXT_PUBLIC_*` при сборке и в окружении. `backend` MUST работать с `SANTA_ENV=prod`, доверенным прокси сети compose и без `seed`. В dev-compose порты только на `127.0.0.1`, `seed` — в профиле `dev`.

#### Scenario: Наружу открыт только прокси
- **WHEN** разворачивается `docker-compose.prod.yml`
- **THEN** на хосте слушают только 80/443 прокси, порты 5432, 8000 и 3000 недоступны снаружи, TLS-сертификат валиден, HSTS и Secure-cookie приходят через прокси

#### Scenario: Dev-порты не наружу
- **WHEN** поднимается `docker-compose.yml` для локальной разработки
- **THEN** Postgres, backend и frontend опубликованы на `127.0.0.1`

#### Scenario: Прод-стек без сида
- **WHEN** запускается `docker-compose.prod.yml`
- **THEN** сервис `seed` отсутствует, миграции применяются отдельным сервисом, админ сида не создаётся

### Requirement: Секреты, файлы и зависимости
`make env` MUST создавать `.env` с правами `0600` и генерировать случайные `SANTA_MCP_TOKEN`, `SANTA_PAYMENT_WEBHOOK_SECRET` и сильный `POSTGRES_PASSWORD`; `.env.example` MUST не содержать готовых секретов и пароля `santa`. `.dockerignore` backend MUST исключать `.venv`, `.env`, кэши, `tests`, `*.pyc`, frontend — артефакты тестов и сборки. Образы в Dockerfile и compose MUST быть закреплены по `@sha256`, `uses:` в CI — полным SHA. В CI MUST быть `pip-audit`, пайплайн — до 10 минут.

#### Scenario: Права на .env
- **WHEN** выполняется `make env` на чистой машине
- **THEN** созданный `.env` имеет права `600`, случайные токены и пароль, файл не попадает в git

#### Scenario: Секрет не утекает в образ backend
- **WHEN** собирается образ backend
- **THEN** `.env`, `.venv` и тесты не входят в контекст сборки, образы закреплены по digest

#### Scenario: Уязвимая зависимость
- **WHEN** CI выполняет проверку зависимостей и `pip-audit` находит уязвимость
- **THEN** backend-job завершается ошибкой и пайплайн не проходит

### Requirement: Миграционные тесты и покрытие
`backend/tests/conftest.py` SHALL поднимать тестовую схему через `alembic upgrade head`, а не `create_all`. MUST быть тест миграций на `upgrade head → downgrade base → upgrade head` и отсутствие расхождения моделей и схемы. `pytest-cov` MUST задавать общее покрытие не ниже 85% и 90% для `modules/payments` и `modules/accounts`; нарушение MUST валить `make test` и CI. CI MUST включать тесты rate limiter, CSRF для cookie-сессий и сквозные тесты P0.

#### Scenario: Схема собрана миграцией
- **WHEN** запускается любой backend-тест
- **THEN** схема создана цепочкой Alembic до `head`, а `test_migrations` подтверждает совпадение с моделями и обратимость последней ревизии

#### Scenario: Падение покрытия
- **WHEN** изменения снижают общее покрытие ниже 85% или покрытие `modules/payments`/`modules/accounts` ниже 90%
- **THEN** прогон тестов и CI завершаются ошибкой

#### Scenario: Тесты безопасности в CI
- **WHEN** CI запускает backend-job
- **THEN** выполняются тесты подделки вебхука, OTP-потока, сида в prod, rate limiter за доверенным прокси и CSRF

### Requirement: Исходник ассетов и документация
PNG-референс для `pnpm --dir frontend assets` SHALL храниться в `frontend/scripts/assets/reference.png`, `SOURCE` в `frontend/scripts/build-scene-assets.py` MUST указывать на него, а игнорирование `648c0e58-*.png` MUST быть удалено из `.gitignore`. `ARCHITECTURE.md` MUST содержать полную таблицу переменных окружения с дефолтами и назначением; изменения MUST синхронно отражаться в `README.md`, `STRUCTURE.md`, `MAP.md`, `MCP.md` и `docs/TZ.md`.

#### Scenario: Сборка ассетов из репозитория
- **WHEN** разработчик клонирует репозиторий и выполняет `pnpm --dir frontend assets`
- **THEN** скрипт находит отслеживаемый PNG и пересобирает фоны без ручного копирования файла

#### Scenario: Новая переменная без документации
- **WHEN** в `Settings` или compose добавляется переменная окружения
- **THEN** тот же коммит содержит строку в таблице `ARCHITECTURE.md` и упоминание в `README.md`/`STRUCTURE.md`/`MAP.md`, где это применимо
