# MCP-сервер

MCP-сервер встроен в FastAPI и доступен по Streamable HTTP: `http://localhost:8300/mcp`. Транспорт — официальный пакет `mcp` (FastMCP, `stateless_http=True`). Все инструменты вызывают те же сервисы, что и REST-роуты.

## Доступ

- Заголовок `Authorization: Bearer <token>` или `X-API-Key: <token>`. Токены задаются `SANTA_MCP_TOKENS` в формате `токен:scope[,..]` (несколько токенов — через `;` или перенос строки), токены без указания scope — `token:scope`. Для совместимости `SANTA_MCP_TOKEN` даёт токен с полными правами, `SANTA_MCP_TOKEN_PREVIOUS` — предыдущий токен на время ротации. Оба токена принимаются одновременно; сравнение через `compare_digest`. Без токена или с неверным токеном — 401 `{"error":{"code":"unauthorized",...}}`.
- Scopes инструментов: `content.read`, `content.write`, `payments.write`, `backup.manage`, `admin`, `auth`; `admin` открывает все инструменты и scope. Алиасы `read`/`write`/`payments` понимаются как `content.read`/`content.write`/`payments.write`. Допустимый набор задаёт `SANTA_MCP_SCOPES` через запятую (пусто — все в dev; в prod список обязателен непустой). Итоговые права токена — пересечение его scopes и `SANTA_MCP_SCOPES`.
- Инструмент вне scopes скрыт из `tools/list` и `capabilities`; прямой вызов отвечает `forbidden`, ничего не меняет и пишет `mcp.<имя>` с `outcome=forbidden`.
- Проверка Host включается переменной `SANTA_MCP_ALLOWED_HOSTS` (список через запятую, в prod обязателен); при заданном списке DNS-rebinding защита активна всегда.
- Частота вызовов ограничена `SANTA_RATE_LIMIT_MCP_PER_MINUTE` (120 в минуту по умолчанию) для каждого токена; превышение — 429 `rate_limited` с `Retry-After` и без выполнения инструмента. Если Redis недоступен, лимитер работает fail-open: вызов пропускается, в лог пишется предупреждение.
- Публичные REST-эндпоинты (`/stats`, `/feed`, `/leaderboard`, `/ws`) MCP-токен не требуют.

## Ошибки и подтверждения

- Ошибка инструмента приходит как `ToolError` с JSON: `{"error":{"code","message","details"}}`; коды те же, что у REST: `validation_failed`, `not_found`, `unauthorized`, `forbidden`, `user_blocked`, `conflict`, `nickname_taken`, `email_taken`, `invalid_credentials`, `payment_plan_not_found`, `payment_amount_mismatch`, `payment_return_url_unavailable`, `cms_unavailable`, `cms_unauthorized`, `cms_rate_limited`, `too_many_attempts`, `cms_not_found`, `cms_error`, `payment_failed` (402), `donations_closed` (409), `already_drawn` (409), `confirmation_required`, `rate_limited` (429).
- Разрушительные инструменты (`admin_user_block`, `admin_results_freeze`, `admin_draw`, `backup_restore`) требуют `confirm=true`. Без него возвращают `confirmation_required` и ничего не меняют.
- Каждый вызов инструмента пишет запись в `audit_log`: `actor_type=mcp`, `action=mcp.<имя>`, `payload={"outcome": "ok" | <код ошибки>, "key_prefix": "<первые 8 символов токена>"}`. Полное значение токена в аудит не попадает. Доменные изменения сервисы дополнительно пишут своими действиями (`draw_completed`, `results_frozen`, `config_updated`, `user_registered`, `donation_confirmed` и т.д.).
- Секреты в payload аудита маскируются (`token`, `secret`, `password`, `csrf`).
- Пользователь в инструментах задаётся параметром `contact`: email-зеркало из CMS, ник или публичный ID (`Santa #482`); телефон не используется. Ошибка — `not_found`. Вход и регистрация идут через CMS, visitor-токен CMS наружу не отдаётся.

## Инструменты (27)

Первый вызов — `capabilities`: отдаёт проект, список доступных этому ключу инструментов, включённые модули и состояние сервисов (платежи, фон, лимиты).

| Инструмент | Модуль | Scope | Аргументы | Назначение |
|---|---|---|---|---|
| `capabilities` | ядро | все | — | Возможности сервера, доступные инструменты, модули |
| `auth_register` | accounts | `auth` | `nickname`, `email`, `password` | Регистрация через CMS, локальный профиль с `cms_user_id`; возвращает `user` и `session_token` для MCP |
| `auth_login` | accounts | `auth` | `email`, `password` | Вход через CMS; возвращает `user` и `session_token` для MCP |
| `auth_logout` | accounts | `auth` | `session_token` | Завершение сессии Santa и best-effort CMS logout |
| `me_show` | accounts | `auth` | `contact` | Личный кабинет: уровень, очки, тикеты, шанс, итоги |
| `me_donations` | donations | `auth` | `contact`, `cursor?`, `limit?` (1..100, 20) | Донаты пользователя с подарками |
| `me_gifts_received` | donations | `auth` | `contact`, `cursor?`, `limit?` (1..100, 20) | Полученные подарки; даритель скрыт до `reveal_at` |
| `donations_create` | donations | `payments.write` | `contact`, `amount_minor`, `message?` (≤500) | Создаёт подписку на план-номинал CMS от имени владельца (`contact` резолвит локального пользователя и его сессию CMS) и локальный платёж `pending`; возвращает `redirect_url`; донат, подарок и очки — только после статуса CMS `succeeded`/`active` |
| `stats_show` | atmosphere | `content.read` | — | Сборы, цель, атмосфера, фаза, даты, онлайн |
| `atmosphere_levels` | atmosphere | `content.read` | — | Таблицы глобальных и личных уровней |
| `feed_list` | feed | `content.read` | `cursor?`, `limit?` (1..100, 20) | Публичная лента; получатель скрыт до `reveal_at` |
| `gifts_show` | feed | `content.read` | `gift_id`, `contact` | Подарок дарителю или получателю; чужой — `forbidden` |
| `leaderboard_show` | leaderboard | `content.read` | `board` (`amount`/`count`/`santa_index`), `limit` (1..50, 10) | Топ участников с порогом ≥3 подарка |
| `payouts_list` | prizes | `admin` | — | Розыгрыш и моковые выплаты |
| `admin_users_list` | admin | `admin` | `search?`, `cursor?`, `limit?` (1..100, 20) | Пользователи с поиском по нику, контакту, ID |
| `admin_user_block` | admin | `admin` | `user_id`, `reason`, `confirm=false` | Блокировка: запрет донатов, исключение из получателей, пережеребьёвка |
| `admin_user_unblock` | admin | `admin` | `user_id` | Снятие блокировки, назначение отложенных подарков |
| `admin_donations_list` | admin | `admin` | `cursor?`, `limit?` (1..100, 20) | Все донаты с дарителями и подарками |
| `admin_config_show` | admin | `admin` | — | Даты, доля фонда, цель, минимальный донат |
| `admin_config_update` | admin | `admin` | `donations_start`, `deadline`, `reveal_at`, `draw_at` (ISO 8601 с TZ), `prize_fund_share` (0..1), `goal_minor`, `min_donation_minor` | Правка конфига; даты по порядку старт ≤ дедлайн ≤ раскрытие ≤ розыгрыш |
| `admin_results_freeze` | admin | `admin` | `confirm=false` | Фиксация результатов (идемпотентно) |
| `admin_draw` | admin | `admin` | `confirm=false` | Розыгрыш фонда 40/20/10 и 30%/7; повтор — `already_drawn` |
| `audit_list` | audit | `admin` | `cursor?`, `limit?` (1..100, 20) | Журнал действий, новые первыми |
| `backup_create` | backup | `backup.manage` | — | Зашифрованная копия PostgreSQL (`pg_dump -Fc`) в локальный том и S3; отвечает манифестом |
| `backup_list` | backup | `backup.manage` | — | Копии из локального тома и S3, новые первыми |
| `backup_restore` | backup | `backup.manage` | `name?`, `target_database?`, `confirm=false` | Проверяет манифест и SHA-256, восстанавливает во временную базу или указанную; рабочую — только с `confirm=true` |
| `realtime_status` | realtime | `content.read` | — | Число активных WebSocket-подключений |

## Пример вызова

```bash
curl -s http://localhost:8300/mcp \
  -H "Authorization: Bearer $SANTA_MCP_TOKEN" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"stats_show","arguments":{}}}'
```

Сценарий агента: `auth_register` или `auth_login` → `donations_create` с `contact` → переход пользователя по `redirect_url` и подтверждение статуса CMS (опрос/фоновая сверка) → `me_show` → `feed_list` → `leaderboard_show`; админка: `admin_config_update` → `admin_results_freeze(confirm=true)` → `admin_draw(confirm=true)` → `payouts_list`; проверка: `audit_list`. Отдельного MCP-инструмента подтверждения оплаты нет: статус определяется только CMS.

## Соответствие REST и MCP

| Действие | REST | MCP |
|---|---|---|
| Регистрация / вход / выход | `POST /auth/register`, `/auth/login`, `/auth/logout` | `auth_register`, `auth_login`, `auth_logout` |
| Профиль | `GET /me` | `me_show` |
| Донат | `POST /donations` с `Idempotency-Key` + статус `GET /payments/{public_id}/status` | `donations_create` |
| История | `GET /me/donations`, `GET /me/gifts/received` | `me_donations`, `me_gifts_received` |
| Статистика и уровни | `GET /stats` | `stats_show`, `atmosphere_levels` |
| Лента и подарок | `GET /feed`, `GET /gifts/{id}` | `feed_list`, `gifts_show` |
| Лидерборд | `GET /leaderboard` | `leaderboard_show` |
| Админка | `GET/POST/PUT /admin/*` | `admin_*` |
| Аудит | `GET /admin/audit` | `audit_list` |
| Розыгрыш и выплаты | `POST /admin/draw`, `GET /admin/payouts` | `admin_draw`, `payouts_list` |

WebSocket (`/api/v1/ws`) — транспорт событий, отдельного инструмента не требует; состояние онлайна доступно через `realtime_status` и `stats_show`.

## Тест

`backend/tests/test_mcp.py` поднимает ASGI-приложение и вызывает инструменты через MCP-клиент (`ClientSession` + Streamable HTTP): проверяет 401 без токена и с неверным токеном, список инструментов, `capabilities`, регистрацию и вход через `FakeCmsClient`, донат через подписку CMS, ленту, лидерборд, правку конфига, `confirmation_required` у `admin_results_freeze`/`admin_draw`, розыгрыш, выплаты, `not_found` у `gifts_show`, отсутствие `auth_verify`/`payments_mock_complete` и записи аудита `mcp.*`. `backend/tests/test_mcp_scopes.py` проверяет разбор scopes, скрытие и запрет инструментов вне scope, ротацию `SANTA_MCP_TOKEN`/`SANTA_MCP_TOKEN_PREVIOUS`, префикс токена в аудите и лимит MCP-вызовов.
`backend/tests/test_backup.py` проверяет MCP-вызовы `backup_create`, `backup_list`, `backup_restore` со scope `backup.manage`, `confirmation_required` без `confirm=true` и запись `mcp.backup_create` в аудит.
