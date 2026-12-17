# MCP-сервер

MCP-сервер встроен в FastAPI и доступен по Streamable HTTP: `http://localhost:8300/mcp`. Транспорт — официальный пакет `mcp` (FastMCP, `stateless_http=True`). Все инструменты вызывают те же сервисы, что и REST-роуты.

## Доступ

- Заголовок `Authorization: Bearer <SANTA_MCP_TOKEN>` (значение из `.env`, ≥16 символов). Без токена или с неверным токеном — 401 `{"error":{"code":"unauthorized",...}}`. Допускается также `X-API-Key`.
- Проверка Host для MCP включается переменной `SANTA_MCP_ALLOWED_HOSTS` (пусто — выключена).
- Публичные REST-эндпоинты (`/stats`, `/feed`, `/leaderboard`, `/ws`) MCP-токен не требуют.

## Ошибки и подтверждения

- Ошибка инструмента приходит как `ToolError` с JSON: `{"error":{"code","message","details"}}`; коды те же, что у REST: `validation_failed`, `not_found`, `unauthorized`, `forbidden`, `user_blocked`, `conflict`, `contact_taken`, `nickname_taken`, `payment_failed` (402), `donations_closed` (409), `already_drawn` (409), `confirmation_required`, `rate_limited` (429).
- Разрушительные инструменты (`admin_user_block`, `admin_results_freeze`, `admin_draw`) требуют `confirm=true`. Без него возвращают `confirmation_required` и ничего не меняют.
- Каждый вызов инструмента пишет запись в `audit_log`: `actor_type=mcp`, `action=mcp.<имя>`, `payload={"outcome": "ok" | <код ошибки>}`. Доменные изменения сервисы дополнительно пишут своими действиями (`draw_completed`, `results_frozen`, `config_updated`, `user_registered`, `donation_confirmed` и т.д.).
- Секреты в payload аудита маскируются (`token`, `secret`, `password`, `csrf`).
- Пользователь в инструментах задаётся параметром `contact`: email, телефон, ник или публичный ID (`Santa #482`). Ошибка — `not_found`.

## Инструменты (25)

Первый вызов — `capabilities`: отдаёт проект, список доступных инструментов, включённые модули и состояние сервисов (платежи, фон, лимиты).

| Инструмент | Модуль | Аргументы | Назначение |
|---|---|---|---|
| `capabilities` | ядро | — | Возможности сервера, инструменты, модули |
| `auth_register` | accounts | `nickname`, `email?`, `phone?` | Регистрация в один клик, возвращает `user` и `session_token` |
| `auth_login` | accounts | `email?`, `phone?` | Вход по контакту без верификации |
| `auth_logout` | accounts | `session_token` | Завершение сессии |
| `me_show` | accounts | `contact` | Личный кабинет: уровень, очки, тикеты, шанс, итоги |
| `me_donations` | donations | `contact`, `cursor?`, `limit?` (1..100, 20) | Донаты пользователя с подарками |
| `me_gifts_received` | donations | `contact`, `cursor?`, `limit?` (1..100, 20) | Полученные подарки; даритель скрыт до `reveal_at` |
| `donations_create` | donations | `contact`, `amount_minor`, `message?` (≤500), `outcome?` (`success`/`fail`) | Создаёт моковый платёж; донат и подарок — после подтверждения |
| `payments_confirm` | payments | `contact`, `payment_id` | Подтверждает платёж, создаёт донат, подарок и очки |
| `stats_show` | atmosphere | — | Сборы, цель, атмосфера, фаза, даты, онлайн |
| `atmosphere_levels` | atmosphere | — | Таблицы глобальных и личных уровней |
| `feed_list` | feed | `cursor?`, `limit?` (1..100, 20) | Публичная лента; получатель скрыт до `reveal_at` |
| `gifts_show` | feed | `gift_id`, `contact` | Подарок дарителю или получателю; чужой — `forbidden` |
| `leaderboard_show` | leaderboard | `board` (`amount`/`count`/`santa_index`), `limit` (1..50, 10) | Топ участников с порогом ≥3 подарка |
| `payouts_list` | prizes | — | Розыгрыш и моковые выплаты |
| `admin_users_list` | admin | `search?`, `cursor?`, `limit?` (1..100, 20) | Пользователи с поиском по нику, контакту, ID |
| `admin_user_block` | admin | `user_id`, `reason`, `confirm=false` | Блокировка: запрет донатов, исключение из получателей, пережеребьёвка |
| `admin_user_unblock` | admin | `user_id` | Снятие блокировки, назначение отложенных подарков |
| `admin_donations_list` | admin | `cursor?`, `limit?` (1..100, 20) | Все донаты с дарителями и подарками |
| `admin_config_show` | admin | — | Даты, доля фонда, цель, минимальный донат |
| `admin_config_update` | admin | `donations_start`, `deadline`, `reveal_at`, `draw_at` (ISO 8601 с TZ), `prize_fund_share` (0..1), `goal_minor`, `min_donation_minor` | Правка конфига; даты по порядку старт ≤ дедлайн ≤ раскрытие ≤ розыгрыш |
| `admin_results_freeze` | admin | `confirm=false` | Фиксация результатов (идемпотентно) |
| `admin_draw` | admin | `confirm=false` | Розыгрыш фонда 40/20/10 и 30%/7; повтор — `already_drawn` |
| `audit_list` | audit | `cursor?`, `limit?` (1..100, 20) | Журнал действий, новые первыми |
| `realtime_status` | realtime | — | Число активных WebSocket-подключений |

## Пример вызова

```bash
curl -s http://localhost:8300/mcp \
  -H "Authorization: Bearer $SANTA_MCP_TOKEN" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"stats_show","arguments":{}}}'
```

Сценарий агента: `auth_register` → `donations_create` → `payments_confirm` → `me_show` → `feed_list` → `leaderboard_show`; админка: `admin_config_update` → `admin_results_freeze(confirm=true)` → `admin_draw(confirm=true)` → `payouts_list`; проверка: `audit_list`.

## Соответствие REST и MCP

| Действие | REST | MCP |
|---|---|---|
| Регистрация / вход / выход | `POST /auth/register`, `/auth/login`, `/auth/logout` | `auth_register`, `auth_login`, `auth_logout` |
| Профиль | `GET /me` | `me_show` |
| Донат | `POST /donations` + `POST /payments/{id}/confirm` | `donations_create` + `payments_confirm` |
| История | `GET /me/donations`, `GET /me/gifts/received` | `me_donations`, `me_gifts_received` |
| Статистика и уровни | `GET /stats` | `stats_show`, `atmosphere_levels` |
| Лента и подарок | `GET /feed`, `GET /gifts/{id}` | `feed_list`, `gifts_show` |
| Лидерборд | `GET /leaderboard` | `leaderboard_show` |
| Админка | `GET/POST/PUT /admin/*` | `admin_*` |
| Аудит | `GET /admin/audit` | `audit_list` |
| Розыгрыш и выплаты | `POST /admin/draw`, `GET /admin/payouts` | `admin_draw`, `payouts_list` |

WebSocket (`/api/v1/ws`) — транспорт событий, отдельного инструмента не требует; состояние онлайна доступно через `realtime_status` и `stats_show`.

## Тест

`backend/tests/test_mcp.py` поднимает ASGI-приложение и вызывает инструменты через MCP-клиент (`ClientSession` + Streamable HTTP): проверяет 401 без токена и с неверным токеном, список инструментов, `capabilities`, регистрацию, донат, подтверждение, ленту, лидерборд, правку конфига, `confirmation_required` у `admin_results_freeze`/`admin_draw`, розыгрыш, выплаты, `not_found` у `gifts_show` и записи аудита `mcp.*`.
