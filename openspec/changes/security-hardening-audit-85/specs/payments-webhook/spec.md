# Spec Delta

## Purpose
Дельта фиксирует безопасный поток оплаты доната: клиент создаёт платёж без выбора исхода, исход сообщает только верифицированный вебхук провайдера, мок доступен исключительно в dev, а донат, подарок и очки начисляются только после подтверждённой оплаты. Требования заменяют «Мок-приём доната» и FR-142–FR-144 из `secret-santa-mvp` и `docs/TZ.md`.

## ADDED Requirements

### Requirement: Создание платежа без исхода
`DonationCreateRequest` SHALL содержать только `amount_minor` и `message`; поле `outcome` MUST быть удалено из `modules/donations/schemas.py`, `DonationsService.create`, MCP `donations_create` и `PaymentService.create_payment`. Переданное клиентом поле `outcome` MUST не влиять на статус платежа или донат. Создание платежа SHALL записывать `Payment` со статусом `pending` и MUST не создавать донат, подарок, очки атмосферы и записи `donation_confirmed`.

#### Scenario: Создан платёж без доната
- **WHEN** аутентифицированный пользователь отправляет `POST /api/v1/donations` с `amount_minor` и `message` в активной фазе
- **THEN** API возвращает 201 с `payment_id` и `status: pending`, запись `payments` создана, а `donations`, `gifts` и очки атмосферы не изменены

#### Scenario: Клиент пытается передать исход
- **WHEN** клиент добавляет в тело запроса `"outcome": "success"` или `"outcome": "fail"`
- **THEN** платёж создаётся в статусе `pending`, донат не появляется до вебхука, а последующий вебхук со статусом `failed` не создаёт подарок и не начисляет очки

#### Scenario: Клиентское подтверждение удалено
- **WHEN** клиент вызывает `POST /api/v1/payments/{payment_id}/confirm` или MCP-инструмент `payments_confirm`
- **THEN** REST отвечает 404, MCP-инструмента нет в списке, донат и подарок не создаются

### Requirement: Верифицированный вебхук провайдера
Система SHALL принимать `POST /api/v1/payments/webhook` с сырым телом и подписью `X-Payment-Signature` — `HMAC-SHA256` тела ключом `SANTA_PAYMENT_WEBHOOK_SECRET`. Подпись MUST проверяться через `hmac.compare_digest` до разбора тела. Неверная подпись MUST давать 401 `invalid_signature` и MUST писать в `audit_log` `payment_webhook_rejected` без тела, ключа и подписи. Событие SHALL содержать `event_id`, `payment_id` и `status` (`paid`/`failed`); применяться MUST только переход из `pending`.

#### Scenario: Корректный вебхук оплаты
- **WHEN** провайдер присылает подписанное событие со статусом `paid` для платежа в статусе `pending`
- **THEN** платёж переходит в `paid`, создаётся донат с подарком и начисляются очки атмосферы по FR-11/FR-12, в `audit_log` пишется `donation_confirmed`

#### Scenario: Подпись не совпадает
- **WHEN** приходит событие с изменённым телом или неверной подписью
- **THEN** API возвращает 401 `invalid_signature`, платёж остаётся `pending`, донат и очки не создаются, в `audit_log` появляется `payment_webhook_rejected` без секретов

#### Scenario: Вебхук неуспешной оплаты
- **WHEN** провайдер присылает подписанное событие `failed`
- **THEN** платёж переходит в `failed`, донат, подарок и очки не создаются, пишется аудит `payment_failed`

#### Scenario: Неизвестный платёж
- **WHEN** подписанное событие ссылается на несуществующий `payment_id`
- **THEN** API возвращает 404 `not_found` и ничего не меняет

### Requirement: Идемпотентность вебхука и платежа
Повтор подписанного события с тем же `event_id` или для платежа в финальном статусе SHALL возвращать 200 и MUST не создавать второй донат, подарок, начисление очков или выплату. `payments.provider_event_id` MUST быть уникальным, `donations.payment_id` MUST быть уникальным внешним ключом на `payments.id`. Гонка двух одновременных вебхуков по одному платежу MUST разрешаться блокировкой строки платежа (`SELECT ... FOR UPDATE`) и одной транзакцией.

#### Scenario: Повторная доставка события
- **WHEN** провайдер повторно присылает то же событие после успешной обработки
- **THEN** API отвечает 200, число донатов, подарков и сумма очков не меняются

#### Scenario: Два вебхука одновременно
- **WHEN** два запроса с одним `payment_id` приходят параллельно
- **THEN** один создаёт донат и подарок, второй получает 200 без изменений, дублей в БД нет

#### Scenario: Вебхук после финального статуса
- **WHEN** приходит событие `failed` для уже оплаченного платежа
- **THEN** статус `paid` не меняется, донат не удаляется и не дублируется

### Requirement: Мок-провайдер только в dev
`MockPaymentProvider` SHALL использоваться только при `SANTA_ENV=dev`; в prod `SANTA_PAYMENT_PROVIDER=mock` MUST отклоняться валидацией `Settings`. Dev-эндпоинт `POST /api/v1/payments/dev/mock-webhook/{payment_id}` и MCP `payments_mock_complete` SHALL быть доступны только в dev и MUST проводить подписанное событие через общий обработчик вебхука. В prod эти маршруты MUST отвечать 404. В prod пустой или короткий (менее 32 символов) `SANTA_PAYMENT_WEBHOOK_SECRET` MUST завершать старт ошибкой.

#### Scenario: Dev-мок подтверждает оплату
- **WHEN** в `SANTA_ENV=dev` клиент вызывает dev-мок для платежа с `success`
- **THEN** создаётся подписанное событие, оно проходит проверку подписи, платёж становится `paid`, донат и подарок создаются один раз

#### Scenario: Dev-эндпоинты в prod
- **WHEN** в `SANTA_ENV=prod` запрос приходит на `/api/v1/payments/dev/mock-webhook/{payment_id}` или MCP `payments_mock_complete`
- **THEN** API отвечает 404, инструмент отсутствует в `tools/list`, платёж не меняется

#### Scenario: Запуск prod с моком
- **WHEN** сервис стартует с `SANTA_ENV=prod` и `SANTA_PAYMENT_PROVIDER=mock`
- **THEN** приложение не стартует и сообщает об ошибке настроек платежей

### Requirement: Донат, подарок и очки только после оплаты
Донат, подарок, очки атмосферы и тикеты MUST создаваться только при обработке верифицированного вебхука со статусом `paid`. Отклонённый или неоплаченный платёж MUST не менять `atmosphere_state`, `users.personal_points`, ленту и лидерборд. После успешного вебхука SHALL публиковаться `DonationConfirmed` и при необходимости `AtmosphereLevelReached`.

#### Scenario: Очки не начислены до оплаты
- **WHEN** платёж создан, но вебхук ещё не пришёл
- **THEN** `/api/v1/stats` и `/api/v1/me` показывают прежние значения очков и подарков

#### Scenario: Оплата добавляет очки один раз
- **WHEN** приходит подтверждённый вебхук `paid` на сумму больше 1 ₽
- **THEN** шкала и личные очки увеличиваются на `1 + log2(amount)` один раз, публикуется событие `DonationConfirmed`
