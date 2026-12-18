# Spec Delta

## Purpose
Дельта описывает приём донатов через планы-номиналы и подписки headless CMS: создание подписки и возврат `payment.redirect_url`, подтверждение оплаты опросом статуса (фоновая сверка и `GET /payments/{public_id}/status`), начисление доната/подарка/очков только после CMS `succeeded`/`active` (локальный статус `paid`), TTL неоплаченного платежа, отмену рекуррентной подписки и удаление собственного обработчика уведомлений с подписью и мок-провайдером. Требования заменяют `payments-webhook` из change #85.

## ADDED Requirements

### Requirement: Планы-номиналы в CMS
Планы-номиналы SHALL заводиться в CMS оператором через admin API/MCP, а не Santa. Santa SHALL получать активные планы через `GET /api/v1/pay/plans` с `X-Api-Key` и сопоставлять `amount_minor` из `POST /api/v1/donations` с неархивным планом, у которого `price_minor` равен сумме и валюта RUB; из подходящих выбирается первый по коду. При отсутствии подходящего плана API MUST возвращать 422 `payment_plan_not_found` (в `details` — `amount_minor` и `available_minor`) и MUST не создавать платёж, подписку и начисления. Цены и состав номиналов MUST NOT изменяться кодом или агентом без подтверждения человека; кэширования каталога планов нет.

#### Scenario: Номинал найден
- **WHEN** пользователь отправляет донат на сумму, для которой в CMS есть активный план-номинал
- **THEN** Santa использует код этого плана в `POST /api/v1/pay/subscriptions`

#### Scenario: Неизвестный номинал
- **WHEN** `amount_minor` не совпадает с ценой ни одного активного плана-номинала
- **THEN** API отвечает 422 `payment_plan_not_found`, локальный платёж и подписка не создаются

### Requirement: Создание доната через подписку CMS
`POST /api/v1/donations` SHALL принимать `{amount_minor, message, return_url?}` и необязательный заголовок `Idempotency-Key` (до 128 символов). Если ключ не передан, сервер SHALL сгенерировать UUID. Santa MUST проверять фазу, лимит пользователя, минимум, максимум суммы и блокировку, создавать локальный `Payment` в статусе `pending` с `idempotency_key`, `plan_code`, аудит `donation_requested`, а затем вызывать CMS `POST /api/v1/pay/subscriptions` с visitor-токеном владельца, `{plan_code, return_url}` и ключом CMS `donation-<payment_id>`. В ответе SHALL сохраняться `cms_subscription_id`, `cms_payment_id`, `redirect_url`; API возвращает 201 `{payment_id, status:"pending", amount_minor, redirect_url}`. `return_url` берётся из тела, иначе из `SANTA_PAYMENT_RETURN_URL`; если не задан — 503 `payment_return_url_unavailable`. Если сумма или валюта платежа CMS не совпали с донатом, локальный платёж MUST стать `failed`, а API — вернуть 422 `payment_amount_mismatch`. На этом шаге донат, подарок, очки, тикеты и `DonationConfirmed` MUST NOT создаваться.

#### Scenario: Донат создан
- **WHEN** аутентифицированный пользователь отправляет сумму существующего номинала с `Idempotency-Key`
- **THEN** Santa создаёт локальный платёж `pending`, получает от CMS подписку и платёж, сохраняет CMS-id и возвращает 201 с `redirect_url`; донат и подарок ещё не созданы

#### Scenario: Idempotency-Key не передан
- **WHEN** запрос `POST /api/v1/donations` приходит без заголовка `Idempotency-Key`
- **THEN** сервер генерирует ключ сам, создаёт платёж; повтор без заголовка считается новым запросом

#### Scenario: CMS не выдал redirect_url
- **WHEN** CMS создаёт подписку, но `payment.redirect_url` равен `null`
- **THEN** локальный платёж остаётся `pending`, API возвращает `redirect_url: null`, донат, подарок и очки не создаются; интерфейс показывает ошибку перехода

#### Scenario: CMS недоступен при создании
- **WHEN** CMS отвечает 5xx/таймаутом после ретраев или не настроена
- **THEN** API возвращает 503 `cms_unavailable`, локальный платёж остаётся `pending` без CMS-id и эффектов; повтор с тем же ключом повторяет создание подписки с тем же `donation-<payment_id>`

### Requirement: Идемпотентность по Idempotency-Key и cms_payment_id
Повтор `POST /api/v1/donations` с тем же пользователем и тем же `Idempotency-Key` SHALL возвращать существующий платёж без нового вызова CMS, если у него уже есть `cms_payment_id` или статус не `pending`. Если существующий платёж ещё `pending` без `cms_payment_id`, Santa SHALL повторить создание подписки с тем же ключом CMS `donation-<payment_id>`, чтобы CMS вернула тот же объект. Тело запроса при повторе MUST NOT сравниваться, кодов конфликта или «запрос уже выполняется» нет. Пара `(user_id, idempotency_key)` MUST быть уникальной в БД; `payments.cms_payment_id` MUST быть уникальным; повторная сверка или опрос одного платежа MUST NOT создавать второй локальный платёж, донат, подарок или начисление.

#### Scenario: Повтор запроса с тем же ключом
- **WHEN** клиент повторяет `POST /api/v1/donations` с тем же `Idempotency-Key` после успешного создания
- **THEN** API возвращает тот же `payment_id` и `redirect_url`, новый вызов `POST /api/v1/pay/subscriptions` не выполняется

#### Scenario: Повтор во время создания подписки
- **WHEN** платёж с этим ключом существует в `pending` без `cms_payment_id`
- **THEN** Santa повторяет вызов CMS с ключом `donation-<payment_id>`; дубль подписки не создаётся

#### Scenario: Повторный CMS-id
- **WHEN** CMS возвращает уже известный `payment.id` для другого запроса
- **THEN** уникальное ограничение не даёт создать второй платёж, эффекты не дублируются

### Requirement: Подтверждение статуса через CMS
Статус оплаты SHALL подтверждаться опросом CMS, а не уведомлением провайдера: `GET /api/v1/payments/{public_id}/status` и фоновая сверка. Публичный GET платежа в CMS отсутствует, поэтому используется `GET /api/v1/pay/subscriptions` с visitor-токеном владельца. `GET /api/v1/payments/{public_id}/status` (`public_id` — UUID локального платежа `payments.id`) MUST требовать сессию Santa и проверять владельца (чужой или неизвестный платёж — 404 `not_found`), при `pending` синхронно сверять статус под блокировкой и возвращать `PaymentStatusView` (`payment_id`, `status`, `amount_minor`, `redirect_url`, `confirmed_at`, `donation`, `gift`, `atmosphere`). Соответствие статусов: CMS `payment.status = succeeded` или `subscription.status = active` с `grants_access=true` → локальный `paid`; CMS `failed`/`canceled`/`refunded` или подписка `canceled`/`expired` → `failed`; `pending`/`created` — без изменений. При расхождении суммы с CMS MUST быть `failed` и 422 `payment_amount_mismatch`; при недоступности CMS — 503 `cms_unavailable`; при отсутствии подходящей подписки — текущий `pending`.

#### Scenario: Статус оплачен
- **WHEN** CMS в списке подписок возвращает платёж со статусом `succeeded` или подписку `active` с `grants_access=true`
- **THEN** локальный платёж переходит в `paid`, API возвращает `paid` и данные доната/подарка/атмосферы, эффекты применяются один раз

#### Scenario: Статус ещё pending
- **WHEN** CMS возвращает `payment.status = pending` и `subscription.status = pending`
- **THEN** локальный платёж остаётся `pending`, донат, подарок и очки не создаются, ответ содержит `pending`

#### Scenario: Оплата не прошла
- **WHEN** CMS возвращает `payment.status` = `failed`/`canceled`/`refunded` или подписку `expired` без успешного платежа
- **THEN** локальный платёж переходит в `failed`, донат, подарок и очки не создаются

#### Scenario: CMS недоступен при проверке статуса
- **WHEN** пользователь запрашивает статус, а CMS отвечает 5xx/таймаутом или не настроена
- **THEN** API возвращает 503 `cms_unavailable`, локальный статус не меняется, фоновая сверка повторит проверку позже

#### Scenario: Чужой платёж
- **WHEN** пользователь запрашивает статус платежа другого пользователя или неизвестный UUID
- **THEN** API отвечает 404 `not_found`, статус и данные платежа не раскрываются

### Requirement: Фоновая сверка и TTL неоплаченного платежа
Фоновая задача `reconcile_payments` модуля `payments` в `run_background` SHALL выбирать до 100 платежей со статусом `pending` или `cms_cancel_pending=true` (по `created_at`) и для каждого сверять статус через CMS `GET /api/v1/pay/subscriptions` токеном из активной неистёкшей сессии владельца (`expires_at > now`, расшифрованный `cms_token_encrypted`). Сессии перебираются от новой к старой; отклонённые CMS 401 сессии MUST удаляться. Если активных сессий нет или они отклонены, платёж MUST оставаться `pending`/в ожидании отмены и повторяться позже; ошибки CMS MUST логироваться без изменения статуса. Неоплаченный платёж по истечении `SANTA_PAYMENT_TTL_SECONDS` (по умолчанию 86400 секунд, 24 часа) MUST переойти в `expired` (с заполнением `confirmed_at` и аудитом `payment_expired`) без эффектов; отдельной колонки `expires_at` нет, TTL считается от `created_at`. Фоновая сверка MUST NOT использовать токен чужого пользователя и MUST NOT логировать токен.

#### Scenario: Фоновая сверка подтверждает оплату
- **WHEN** пользователь оплатил подписку, а у него есть действующая сессия Santa
- **THEN** ближайший цикл `run_background` получает статус из CMS, переводит платёж в `paid` и применяет эффекты один раз

#### Scenario: Сессий нет
- **WHEN** у владельца платежа нет действующих сессий Santa
- **THEN** платёж остаётся `pending` без успешного вызова CMS; после истечения TTL он становится `expired`, донат и подарок не создаются

#### Scenario: Токен CMS отклонён фоновой сверкой
- **WHEN** CMS отвечает 401 на токен сессии при фоновой сверке
- **THEN** строка сессии с этим токеном удаляется, платёж проверяется следующей сессией или ждёт TTL

#### Scenario: Истёк TTL
- **WHEN** `created_at + SANTA_PAYMENT_TTL_SECONDS <= now` у `pending`-платежа
- **THEN** платёж переходит в `expired`, опрос и фоновая сверка не создают донат, подарок, очки и событие

### Requirement: Эффекты только после подтверждённой оплаты
Донат, подарок, жеребьёвка, очки атмосферы, тикеты, аудит `donation_confirmed`, события `DonationConfirmed` и `AtmosphereLevelReached` MUST создаваться только при переходе платежа `pending → paid` после подтверждения CMS `succeeded`/`active`. Переход MUST выполняться под `SELECT ... FOR UPDATE` с повторной проверкой статуса и в одной транзакции с эффектами; повторный опрос, фоновая сверка и гонка MUST не создавать второй донат, подарок или начисление. Платёж в `pending`, `failed` или `expired` MUST NOT менять `atmosphere_state`, `users.personal_points`, ленту и лидерборд. Возвраты и частичные возвраты MUST NOT откатывать уже начисленные эффекты (вне объёма).

#### Scenario: Нет эффектов до оплаты
- **WHEN** платёж создан и CMS ещё возвращает `pending`
- **THEN** `/api/v1/stats` и `/api/v1/me` показывают прежние очки, подарки и донаты

#### Scenario: Оплата добавляет эффекты один раз
- **WHEN** CMS подтверждает `succeeded`/`active` для платежа с суммой больше 1 ₽
- **THEN** создаётся донат с подарком, один раз начисляются очки по формуле, пишется `donation_confirmed`, публикуется `DonationConfirmed`

#### Scenario: Гонка проверки и фоновой сверки
- **WHEN** `GET /payments/{public_id}/status` и фоновая сверка одновременно видят успех по одному платежу
- **THEN** донат, подарок, очки и аудит создаются ровно один раз, оба ответа возвращают `paid`

#### Scenario: Неуспешный платёж
- **WHEN** CMS возвращает `failed`/`canceled`/`refunded` или платёж истёк по TTL
- **THEN** донат, подарок, очки и тикеты не создаются, в `atmosphere_state` и `users` изменений нет

### Requirement: Отмена рекуррентной подписки
Поскольку интервал плана в CMS только `day|month|year`, после перехода платежа в `paid` Santa SHALL выставлять `cms_cancel_pending=true` и отменять подписку `POST /api/v1/pay/subscriptions/{cms_subscription_id}/cancel` с токеном свежей сессии владельца и ключом `cancel-<payment_id>`. Успешная отмена MUST сбрасывать `cms_cancel_pending` и заполнять `cms_canceled_at`; 401 MUST удалять сессию и пробовать следующую; прочие ошибки CMS MUST оставлять флаг и повторяться следующим циклом `run_background` (без отдельного счётчика попыток/backoff; 404 не считается успехом). Отмена MUST NOT отменять уже начисленный донат. Повторные списания/продления CMS по той же подписке MUST NOT создавать новые донаты, подарки, очки и тикеты. Для плана с нерекуррентным интервалом отмена не выполняется.

#### Scenario: Отмена после оплаты
- **WHEN** платёж подтверждён, у подписки есть `cms_subscription_id` и интервал входит в `day|month|year`
- **THEN** Santa вызывает `POST /api/v1/pay/subscriptions/{id}/cancel` с `Idempotency-Key`, при успехе ставит `cms_cancel_pending=false` и `cms_canceled_at`

#### Scenario: Отмена не удалась сразу
- **WHEN** CMS отвечает 5xx или у пользователя нет свежей сессии при отмене
- **THEN** `cms_cancel_pending` остаётся `true`, донат сохраняется, фоновая задача повторяет отмену следующим циклом

#### Scenario: Повторное списание по подписке
- **WHEN** CMS создаёт платёж продления по той же подписке
- **THEN** он не сопоставляется с новым локальным донатом, подарок и очки не создаются повторно

### Requirement: Удаление старого платёжного слоя
Система MUST удалить `POST /api/v1/payments/webhook`, `POST /api/v1/payments/dev/mock-webhook/{payment_id}`, `PaymentProvider`, `MockPaymentProvider`, проверку подписи запроса, `SANTA_PAYMENT_WEBHOOK_SECRET`, `SANTA_PAYMENT_PROVIDER`, `SANTA_RATE_LIMIT_WEBHOOK_PER_MINUTE`, MCP `payments_mock_complete` и поле `payments.provider_event_id`. Исход оплаты MUST NOT приниматься из клиентского запроса, MCP или dev-эндпоинта. На удалённых маршрутах MUST отвечать 404; инструмент `payments_mock_complete` MUST отсутствовать в списке MCP. Миграция SHALL сохранить существующие донаты и подарки; старые статусы не переписываются (`paid` остаётся `paid`, старые `pending` без CMS-id истекают по TTL при сверке).

#### Scenario: Удалённый маршрут
- **WHEN** клиент отправляет запрос на `POST /api/v1/payments/webhook` или dev-мок
- **THEN** API отвечает 404, платёж и донат не меняются

#### Scenario: Клиент не задаёт исход
- **WHEN** клиент передаёт в теле доната поле `status`, `outcome` или `success`
- **THEN** поле отклоняется валидацией (`extra=forbid`), статус определяется только ответом CMS

#### Scenario: Старые платежи после миграции
- **WHEN** выполняется миграция существующей БД
- **THEN** существующие донаты и подарки сохранены, `paid` остаётся `paid`, старые `pending` без CMS-id истекают при фоновой сверке по TTL
