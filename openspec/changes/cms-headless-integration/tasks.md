# Tasks

## Backend

### 1. Конфигурация и клиент CMS
- [x] 1.1 Добавить в `backend/src/santa/settings.py` `CMS_API`, `CMS_ID`, `CMS_API_KEY` (алиасы `SANTA_CMS_*`, `SecretStr` для ключа), `SANTA_CMS_TOKEN_KEY`, `SANTA_CMS_TIMEOUT_SECONDS` (5), `SANTA_CMS_RETRY_ATTEMPTS` (4, всего попыток), `SANTA_CMS_RETRY_BASE_SECONDS` (0.2), `SANTA_CMS_RETRY_MAX_SECONDS` (3), `SANTA_PAYMENT_TTL_SECONDS` (86400), `SANTA_PAYMENT_RETURN_URL`; удалить webhook/провайдер/OTP/contact sender настройки; валидировать обязательность CMS-настроек, `SANTA_CMS_TOKEN_KEY` и `SANTA_PAYMENT_RETURN_URL` в prod
- [x] 1.2 Реализовать `backend/src/santa/modules/cms/client.py` (`CmsClient`, `HttpCmsClient`, `NullCmsClient`, `build_cms_client`), `crypto.py` (`CmsTokenCipher`), `mapping.py` (`to_app_error`): запросы на `CMS_API` + `/api/v1/...`, `X-Api-Key`, visitor Bearer, `Idempotency-Key`; без корректной конфигурации — `NullCmsClient` и 503 `cms_unavailable`
- [x] 1.3 Реализовать до `SANTA_CMS_RETRY_ATTEMPTS` попыток на сетевых сбоях, 5xx и 429; `Retry-After` (число секунд, не больше максимума), иначе backoff `base * 2^n` с джиттером 0.5..1.5 и лимитом; после попыток: 429 (`too_many_attempts` для login/register, `cms_rate_limited` иначе), 5xx/сеть/таймаут — 503 `cms_unavailable`; маппинг 401/403/404/422 в `invalid_credentials`, `email_taken`, `validation_failed`, `cms_unauthorized`, `cms_not_found`, `cms_error` без утечки секретов
- [x] 1.4 Шифровать visitor-токен Fernet-ключом `SANTA_CMS_TOKEN_KEY`, хранить в `auth_sessions.cms_token_encrypted` (`Text`); не отдавать в ответах/логах/аудите; в prod ключ обязателен, в dev при пустом допустим производный ключ
- [x] 1.5 Добавить зависимость `cryptography`, `FakeCmsClient` в `backend/tests/fakes.py` и `AppContext.cms`/`token_cipher`; запретить прямые вызовы CMS из сервисов
- [x] 1.6 Обновить `.env.example`, `docker-compose.yml`, `docker-compose.prod.yml`, `Makefile` (`make env` генерирует `SANTA_CMS_TOKEN_KEY`), `scripts/check-env.sh`, `scripts/smoke.sh`: CMS/SANTA_CMS_* переменные, `SANTA_PAYMENT_TTL_SECONDS`, `SANTA_PAYMENT_RETURN_URL`, удаление старых настроек, требование CMS-настроек и `SANTA_PAYMENT_RETURN_URL` в prod

### 2. Пользователи и сессии через CMS
- [x] 2.1 Миграцией `b7c9d1e2f3a4` удалить `auth_challenges`, `users.phone`, `users.contact_verified_at`, `payments.provider_event_id`; добавить `users.cms_user_id` (`String(64)`, unique), `auth_sessions.cms_token_encrypted`, поля `payments` и новые LIMIT/UNIQUE/CHECK; обновить downgrade
- [x] 2.2 Переписать `modules/accounts`: `POST /auth/register {nickname,email,password}` → CMS register → локальный профиль с `cms_user_id`, `nickname`, `email`-зеркалом, `public_id`, `avatar_seed`, `is_admin`; 200 и cookie `santa_session`/`santa_csrf`, тело `{user}` без `session_token`; уникальность ника проверять при создании локального профиля (409 `nickname_taken`)
- [x] 2.3 Переписать `POST /auth/login {email,password}` через CMS login: поиск по `cms_user_id`, при отсутствии — по email-зеркалу с привязкой пустого `cms_user_id`, иначе создание профиля с уникальным ником из `name` CMS; обновлять email-зеркало и `is_admin`; ошибки CMS → 401 `invalid_credentials`, blocked → 403 `user_blocked`
- [x] 2.4 Проверять CMS-сессию в `CurrentUser`/`api/deps.py`: каждый авторизованный запрос вызывает `GET /api/v1/auth/me`; при 401 удалять сессию Santa и отдавать 401 `unauthorized`, при `blocked` — 403 `user_blocked`, при ошибке CMS — 503/502; сохранить HttpOnly `santa_session`, `santa_csrf` и CSRF для мутаций; `GET /me` возвращает локальный профиль
- [x] 2.5 Реализовать `POST /auth/logout` (204): удалить сессию Santa, очистить cookie, best-effort CMS logout; повтор с удалённым токеном — 401; MCP `auth_logout` — `{"logged_out": true}`
- [x] 2.6 Удалить `POST /auth/verify`, `GET /auth/dev/code`, `AuthChallenge`, `ContactSender`/`LogContactSender`/SMTP/SMS, старые OTP-настройки, схемы/поиск по телефону; фоновая чистка удаляет только истёкшие `auth_sessions`
- [x] 2.7 Обновить `ensure_admins` и вход/регистрацию: `SANTA_ADMIN_CONTACTS` сравнивается только с email (без учёта регистра, записи без `@` игнорируются), сверка на старте, регистрации и входе; обновить `seed.py` (dev-only, без CMS-учёток) и `demo.py`
- [x] 2.8 Обновить MCP: `auth_register(nickname,email,password)`, `auth_login(email,password)`, `auth_logout(session_token)` с session token в ответе, удалить `auth_verify`; `donations_create` принимает `contact`, использует сохранённые сессии CMS и возвращает `redirect_url`

### 3. Платежи и донаты через CMS
- [x] 3.1 Перестроить `payments` миграцией: `idempotency_key` (nullable), `plan_code`, `cms_subscription_id`, `cms_payment_id` (unique), `redirect_url` (2048), `cms_cancel_pending`, `cms_canceled_at`; unique `(user_id, idempotency_key)`, CHECK статусов `pending|paid|failed|expired`; TTL считать от `created_at` (колонки `expires_at` нет); существующие статусы не переписывать
- [x] 3.2 Реализовать сопоставление `amount_minor` с активным планом CMS (`GET /api/v1/pay/plans`, неархивный, `price_minor == amount_minor`, валюта RUB, первый по коду); ошибка 422 `payment_plan_not_found` с `available_minor`; без кэша
- [x] 3.3 Переписать `POST /api/v1/donations {amount_minor,message,return_url?}` с необязательным `Idempotency-Key` (без него генерировать UUID): локальный `pending`-платёж, `return_url` из тела или `SANTA_PAYMENT_RETURN_URL` (иначе 503 `payment_return_url_unavailable`), CMS `POST /api/v1/pay/subscriptions {plan_code,return_url}` с ключом `donation-<payment_id>`, сохранение CMS-id/`redirect_url`, ответ 201 `{payment_id,status,amount_minor,redirect_url}`; повтор по ключу возвращает существующий платёж (без конфликта тел), при `pending` без CMS-id повторяет CMS; несовпадение суммы — `failed` и 422 `payment_amount_mismatch`
- [x] 3.4 Реализовать `GET /api/v1/payments/{public_id}/status`: владелец, 404 для чужого/неизвестного, синхронный `_reconcile` под `SELECT ... FOR UPDATE`, ответ `PaymentStatusView` (`payment_id,status,amount_minor,redirect_url,confirmed_at,donation,gift,atmosphere`); CMS 5xx → 503 `cms_unavailable`, 401 CMS → удаление сессии и 401 `unauthorized` при отсутствии других токенов
- [x] 3.5 Реализовать фоновую сверку `reconcile_payments` в `run_background`: до 100 платежей `pending` или `cms_cancel_pending`, по каждому `GET /api/v1/pay/subscriptions` с токенами активных сессий владельца (от новых к старым, 401-сессии удалять), TTL `created_at + SANTA_PAYMENT_TTL_SECONDS` → `expired` с аудитом; ошибки CMS логировать и оставлять статус
- [x] 3.6 Применять эффекты только при переходе `pending → paid` (CMS `payment.status=succeeded` или `subscription.status=active` с `grants_access=true`) под блокировкой: `DonationsContract.fulfill`, донат, подарок, очки, тикеты, аудит `payment_succeeded`/`donation_confirmed`, события; для `pending/paid-без-подтверждения/failed/expired` повторных эффектов нет; CMS `failed/canceled/refunded` и `canceled/expired` → `failed`
- [x] 3.7 После `paid` при интервале `day|month|year` ставить `cms_cancel_pending`, отменять `POST /api/v1/pay/subscriptions/{subscription}/cancel` с ключом `cancel-<payment_id>`; успех — сбросить флаг и заполнить `cms_canceled_at`, 401 — удалить сессию и пробовать следующую, прочие ошибки — повторять фоном без отдельного счётчика/backoff; повторные списания не создают эффектов
- [x] 3.8 Удалить старый платёжный слой: `POST /payments/webhook`, dev-мок, `PaymentProvider`/`MockPaymentProvider`, подпись/HMAC, `SANTA_PAYMENT_WEBHOOK_SECRET`, `SANTA_PAYMENT_PROVIDER`, лимит уведомлений, MCP `payments_mock_complete`; обновить `PaymentsContract` и `modules/donations`
- [x] 3.9 Обновить OpenAPI/схемы ответов и ошибок: `DonationCreatedView` с `redirect_url`, `PaymentStatusView`, коды `payment_plan_not_found`, `payment_amount_mismatch`, `payment_return_url_unavailable`, `cms_unavailable`, `cms_unauthorized`, `too_many_attempts`, `cms_rate_limited`, `cms_not_found`, `cms_error`

## Frontend
- [x] 4.1 Переписать `features/auth` и `src/app/enter/page.tsx` на вход `{email,password}` и регистрацию `{email,password,nickname}`; показывать ошибки 401/409/422/429/503; удалить ввод кода, таймер повторной отправки и dev-код
- [x] 4.2 Обновить API-клиент и типы: `POST /auth/register`, `/auth/login`, `/auth/logout`, `/me`, `POST /donations` с `Idempotency-Key`, `GET /payments/{public_id}/status`; убрать OTP- и старые платёжные типы/методы
- [x] 4.3 Переписать форму доната: кнопки номиналов 100/500/1000 ₽ и поле суммы, сообщение; генерировать `Idempotency-Key` на попытку (стабильный при повторе, новый после 4xx кроме `idempotency_in_progress`), переходить по `redirect_url`, обрабатывать его отсутствие и ошибки плана/суммы
- [x] 4.4 Реализовать возврат `/me?payment=<id>` (`MePaymentReturn`/`DonateReturnView`): опрос `GET /payments/{public_id}/status` каждые 2,5 с до 60 с, принимать `paid`/`succeeded` как успех, обновлять профиль/статистику/ленту/лидерборд, показывать `failed`/`expired` и ошибки; удалить ожидание старого уведомления и dev-моки
- [x] 4.5 Убедиться, что браузер не обращается к CMS, cookie/CSRF-заголовки уходят через прокси `/api/v1/*`, WebSocket-обновления работают после подтверждённого доната; обновить Playwright-моки и e2e

## Документация
- [x] 5.1 Обновить `ARCHITECTURE.md`: схема с CMS API, модули `accounts`/`payments` и пакет `modules/cms`, аутентификация, платежи, фоновые задачи, доменные события/эффекты, БД, внешние вызовы, env-таблица (CMS_*, SANTA_CMS_*), прод-валидация, frontend
- [x] 5.2 Обновить `docs/TZ.md`: FR-01/FR-02, FR-110–FR-115, FR-140–FR-144, NFR-12, модель данных, API, EC-05, критерии приёмки, глоссарий; убрать старые OTP/ContactSender/телефон/уведомления/подпись из актуального описания
- [x] 5.3 Синхронизировать `README.md`, `MAP.md`, `STRUCTURE.md`, `MCP.md` под CMS-вход, планы/подписки, статус оплаты, MCP-инструменты и env; проверить отсутствие устаревших упоминаний в `ARCHITECTURE.md` и `docs/`
- [x] 5.4 Зафиксировать в документации операторские шаги по планам-номиналам и CMS-переменным без публикации значений секретов

## Тесты
- [x] 6.1 Добавить `backend/tests/fakes.py` (`FakeCmsClient`) и `test_cms_client.py`: заголовки `X-Api-Key`/visitor Bearer, ретраи 5xx/сети, 429 с `Retry-After` и без него (backoff/джиттер/лимит), таймауты, маппинг 401/403/404/422/429/5xx, отсутствие секретов, шифрование токена, `NullCmsClient`
- [x] 6.2 Обновить `backend/tests/test_auth.py`: регистрация/вход через CMS, отказ CMS, дубликат email/ника, cookie/CSRF, шифрованный `cms_token_encrypted`, 401 CMS удаляет сессию, `/me` проверяет CMS-сессию, blocked → 403, `too_many_attempts`, logout с CMS, админ по email, чистка сессий, 404 старых OTP-маршрутов
- [x] 6.3 Добавить `backend/tests/test_payments_cms.py`: план-номинал и `payment_plan_not_found`, создание подписки и `redirect_url`, отсутствие эффектов до подтверждения, повтор ключа и повтор без CMS-id, гонка подтверждений, `pending/succeeded/active/failed/expired`, эффекты один раз, `cms_payment_id` unique, TTL без сессии, 401/5xx CMS, несовпадение суммы, отмена подписки и ретраи, повторные списания, 404 удалённых маршрутов
- [x] 6.4 Обновить тесты миграций (нет `auth_challenges`/`phone`/`contact_verified_at`/`provider_event_id`, новые колонки/CHECK, без `expires_at`), MCP-тесты (`auth_register`/`auth_login`/`auth_logout`, `donations_create`, отсутствие `auth_verify`/`payments_mock_complete`), `test_security.py`, `test_parallel_donations.py`, `test_query_count.py`
- [x] 6.5 Обновить `backend/tests/support.py`, `conftest.py` и покрытие: пороги `modules/payments` и `modules/accounts` 90%, общий 85%; тесты не обращаются к реальному CMS

## E2E и самоаудит
- [x] 7.1 Обновить Playwright UI-моки (`home.spec.ts`, `enter.spec.ts`, `donate.spec.ts`, `donate-return.spec.ts`, `me.spec.ts`, `admin.spec.ts`, `proxy-headers.spec.ts`; удалить `webhook.spec.ts`) на CMS-вход, редирект, возврат и статус оплаты
- [x] 7.2 Довести e2e живого стека (`@e2e`) до прохождения с CMS: тестовые учётки CMS, планы-номиналы, возврат по `return_url`, подтверждение статуса без уведомления; закрыть хвост #85
- [x] 7.3 Прогнать `make lint` (`ruff`, `mypy`, `pnpm lint`, `pnpm typecheck`), `make test` и Playwright; приложить результаты к приёмке
- [x] 7.4 Провести повторный самоаудит после перехода, зафиксировать ≥ 7/10 без критических и высоких находок; закрыть хвост #85

## Операторские шаги
- [ ] 8.1 «оператор»: завести в CMS через admin API/MCP активные планы-номиналы для донатов (например, 100, 500, 1000 ₽ в копейках, валюта RUB, рекомендуется `interval=month`); коды планов произвольные уникальные, цена важна; цены и состав номиналов требуют отдельного подтверждения человека, без подтверждения цены не менять
- [ ] 8.2 «оператор»: прописать в окружении `CMS_API` (база без `/api/v1`, например `https://backend.w1do.ru`), `CMS_ID`, `CMS_API_KEY`, `SANTA_CMS_TOKEN_KEY`, `SANTA_CMS_TIMEOUT_SECONDS`, `SANTA_CMS_RETRY_ATTEMPTS`, `SANTA_CMS_RETRY_BASE_SECONDS`, `SANTA_CMS_RETRY_MAX_SECONDS`, `SANTA_PAYMENT_TTL_SECONDS`, `SANTA_PAYMENT_RETURN_URL`; значения ключей не коммитить и не печатать
- [ ] 8.3 «оператор»: убедиться, что домен возврата (`SANTA_PAYMENT_RETURN_URL`) указан в настройках сайта CMS, планы активны, а тестовый платёжный провайдер CMS настроен для dev/e2e
- [ ] 8.4 «оператор»: проверить после выката, что планы видны через `GET /api/v1/pay/plans`, вход/регистрация работают, возврат по `redirect_url` возвращает на Santa, повторные списания по подписке не создают донатов; секреты и сырые токены не попадают в логи

## Приёмка
- [x] A.1 Без подтверждённого CMS-статуса `succeeded`/`active` нет доната, подарка, очков, тикетов и `donation_confirmed`
- [x] A.2 Идемпотентность по `Idempotency-Key` и `cms_payment_id` подтверждена тестами, включая гонку
- [x] A.3 `make lint`, `make test` и Playwright проходят; e2e живого стека закрыт; самоаудит ≥ 7/10
- [x] A.4 `ARCHITECTURE.md`, `docs/` и env-таблица обновлены; в актуальном описании нет старых OTP/ContactSender/уведомлений/подписи

## Самоаудит

Оценка: 9/10. Критических и высоких находок нет; находки ниже 7/10 отсутствуют.

- Visitor-токен CMS хранится только на сервере в `auth_sessions.cms_token_encrypted` (Fernet, `SANTA_CMS_TOKEN_KEY`, в prod обязателен) и не попадает в ответы, cookie, аудит и логи; `CMS_API_KEY` и `SANTA_MCP_TOKEN` — `SecretStr`, аудит маскирует ключи с `token`/`secret`/`password`/`csrf`; в логах стека нет password/token/secret.
- Идемпотентность: `Idempotency-Key` доната, `donation-<payment_id>`/`cancel-<payment_id>` в CMS, уникальные `cms_payment_id` и `(user_id, idempotency_key)`; повтор и гонка подтверждений не создают дублей (тесты и живой e2e).
- Эффекты (донат, подарок, очки, тикеты, аудит) создаются только при подтверждённом CMS `succeeded`/`active` в одной транзакции под `SELECT ... FOR UPDATE`; pending/failed/expired и повторное подтверждение эффектов не дают.
- CSRF: cookie-мутации требуют `X-CSRF-Token` (double-submit, `compare_digest`), Bearer-токены не используют ambient-cookie; `GET /me` и публичные ручки не мутируют состояние.
- Rate limits: вход/регистрация по IP, донаты по пользователю, публичные GET и MCP в middleware; есть `Retry-After`. Остаточный риск 8/10: у `GET /payments/{id}/status` нет отдельного лимита на пользователя (требует входа, но обращается к CMS при каждом опросе).
- Секреты и dev-режим: `SANTA_CMS_FAKE` запрещён валидацией `Settings` и `build_cms_client` в prod; fake-страница оплаты существует только при включённом флаге в dev/e2e, секреты не логируются и не отдаются клиенту.
- In-memory кэш сессий CMS (30 с по умолчанию): ключ — SHA-256 сессии Santa, хранит только профиль CMS без токена; logout и 401 сбрасывают запись. Остаточный риск 8/10: блокировка пользователя в CMS видна до истечения TTL, `0` выключает кэш.
