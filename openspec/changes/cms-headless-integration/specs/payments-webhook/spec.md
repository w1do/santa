# Spec Delta

## Purpose
Дельта фиксирует удаление capability `payments-webhook` из change #85: создание платежа без исхода, подписанный вебхук провайдера, идемпотентность по `event_id`, мок-провайдер и начисление по событию `paid` заменены на `cms-payments` (план-номинал CMS, подписка с `Idempotency-Key`, подтверждение статуса опросом и фоновой сверкой, отмена рекуррентной подписки).

## REMOVED Requirements

### Requirement: Создание платежа без исхода
**Reason**: Донат теперь оформляется подпиской на план-номинал CMS через `POST /api/v1/pay/subscriptions`; локальный платёж создаётся с `cms_payment_id`, `plan_code` и `Idempotency-Key`.
**Migration**: `POST /api/v1/donations` сохраняет `{amount_minor, message, return_url?}` и необязательный `Idempotency-Key`, возвращает `redirect_url`; требование перенесено в `cms-payments`.

### Requirement: Верифицированный вебхук провайдера
**Reason**: Вебхук, подпись `X-Santa-Signature`/HMAC, `SANTA_PAYMENT_WEBHOOK_SECRET` и маршрут `POST /api/v1/payments/webhook` удаляются; статус подтверждается ответом CMS при создании, `GET /api/v1/pay/subscriptions` и опросом Santa.
**Migration**: Удалить обработчик, HMAC, dev-мок и поле `provider_event_id`; подтверждение — `GET /api/v1/payments/{public_id}/status` и фоновая сверка в `run_background`.

### Requirement: Идемпотентность вебхука и платежа
**Reason**: Идемпотентность переносится на `Idempotency-Key` Santa/CMS и уникальный `cms_payment_id`; событие вебхука с `event_id` больше не существует.
**Migration**: Уникальность `(user_id, idempotency_key)` и `payments.cms_payment_id`, блокировка строки платежа `SELECT ... FOR UPDATE` при переходе `pending → paid`; требование перенесено в `cms-payments`.

### Requirement: Мок-провайдер только в dev
**Reason**: `PaymentProvider`, `MockPaymentProvider`, `SANTA_PAYMENT_PROVIDER`, dev-мок `POST /api/v1/payments/dev/mock-webhook/{payment_id}` и MCP `payments_mock_complete` удаляются; оплата идёт через CMS, в тестах используется `FakeCmsClient`.
**Migration**: Убрать провайдер, dev-маршрут, MCP-инструмент и настройки из `Settings`, `.env.example` и compose; dev-сценарии перевести на `FakeCmsClient` или тестовый CMS.

### Requirement: Донат, подарок и очки только после оплаты
**Reason**: Условие сохраняется, но источником истины становится подтверждённый статус CMS `succeeded`/`active`, а не событие вебхука `paid`; дубли исключаются статусом, блокировкой и уникальностями.
**Migration**: Эффекты применяются в `cms-payments` только при переходе `pending → paid` после подтверждения CMS; `pending`, `failed` и `expired` эффектов не дают.
