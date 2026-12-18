# Spec Delta

## Purpose
Дельта описывает регистрацию и вход Santa через visitor auth headless CMS (email+пароль), локальный профиль участника с привязкой `users.cms_user_id`, cookie-сессию Santa с хранением токена CMS на сервере, проверку сессии через CMS и обработку TTL/401, выход, админскую роль по email и удаление OTP-аутентификации, `ContactSender`, `auth_challenges` и телефона. Требования заменяют `passwordless-auth` из change #85.

## ADDED Requirements

### Requirement: Регистрация через CMS
`POST /api/v1/auth/register` SHALL принимать `{nickname, email, password}` и вызывать CMS `POST /api/v1/auth/register` с `email`, `password` и `name=nickname` server-to-server с `X-Api-Key`. Santa MUST проверять формат ника (2..50 символов без пробелов), email и пароль не короче 8 символов до вызова CMS. После успешного ответа CMS в одной транзакции MUST создаваться/находиться локальный `User` с `cms_user_id = user.id` (`String(64)`), `nickname`, `email`-зеркалом, `public_id` вида `Santa #N`, `avatar_seed`, `is_admin` по `SANTA_ADMIN_CONTACTS`, а также `AuthSession` с зашифрованным токеном CMS и токеном Santa. Уникальность ника проверяется при создании локального профиля: при занятом нике MUST возвращаться 409 `nickname_taken`, локальный профиль и сессия не создаются (учётная запись CMS остаётся). Ответ SHALL быть 200 `{"user": MeView}` с cookie `santa_session` (HttpOnly, SameSite=Lax, Secure по настройке) и `santa_csrf`, без `session_token`. При отказе CMS локальный пользователь и сессия MUST NOT создаваться; занятый email CMS SHALL давать 409 `email_taken`.

#### Scenario: Успешная регистрация
- **WHEN** пользователь отправляет свободные `email` и `nickname`, корректный `password`
- **THEN** CMS создаёт посетителя, Santa создаёт локальный профиль с `cms_user_id`, возвращает 200 с `user`, ставит cookie, пароль и токен CMS локально в открытом виде не сохраняются

#### Scenario: Ник занят
- **WHEN** `nickname` уже занят локальным пользователем (без учёта регистра)
- **THEN** после ответа CMS локальный профиль не создаётся, API возвращает 409 `nickname_taken`; при следующем входе ник подбирается из `name` CMS с суффиксом

#### Scenario: Email уже зарегистрирован в CMS
- **WHEN** CMS отклоняет регистрацию из-за занятого email
- **THEN** API возвращает 409 `email_taken`, локальный профиль и сессия не создаются

#### Scenario: CMS недоступен при регистрации
- **WHEN** CMS отвечает 5xx/таймаутом после ретраев или не настроена
- **THEN** API возвращает 503 `cms_unavailable`, локальный пользователь не создаётся, cookie не выставляются

### Requirement: Вход через CMS
`POST /api/v1/auth/login` SHALL принимать `{email, password}`, вызывать CMS `POST /api/v1/auth/login` и искать локальный профиль по `cms_user_id`, а при отсутствии — по email-зеркалу (если `cms_user_id` пуст или совпадает), обновляя привязку и профиль. Если профиля нет, он SHALL создаваться из данных CMS (`id`, `email`, `name`) с уникальным `nickname` (при коллизии — суффикс из id CMS). Зеркало email и `is_admin` MUST обновляться на каждом входе. Ответ SHALL быть 200 `{"user": MeView}` с cookie `santa_session`/`santa_csrf` и без `session_token`. Неверные данные входа MUST давать 401 `invalid_credentials` без cookie и без раскрытия существования email; `blocked` в CMS — 403 `user_blocked`; недоступность CMS — 503 `cms_unavailable`.

#### Scenario: Вход существующего пользователя
- **WHEN** пользователь с корректными email и паролем вызывает `login`
- **THEN** CMS выдаёт visitor-токен, Santa находит профиль по `cms_user_id` или email, создаёт сессию, ставит cookie и возвращает 200 с `user`

#### Scenario: Неверный пароль
- **WHEN** пользователь передаёт неверный пароль или несуществующий email
- **THEN** API возвращает одинаковый 401 `invalid_credentials` без cookie и без токена

#### Scenario: Профиль отсутствует при входе
- **WHEN** CMS подтверждает вход, но локального профиля с таким `cms_user_id` нет
- **THEN** создаётся локальный профиль с уникальным ником (из `name` CMS или с суффиксом), сессия выдаётся, публичный ID присваивается по порядку

#### Scenario: Старый профиль с тем же email
- **WHEN** локальный пользователь с пустым `cms_user_id` входит через CMS с тем же email
- **THEN** профиль связывается с `cms_user_id`, история донатов и подарков сохраняется

### Requirement: Сессия Santa, CSRF и проверка токена CMS
Сессия Santa SHALL хранить только SHA-256 токена сессии, CSRF-токен, срок `SANTA_SESSION_TTL_DAYS` и зашифрованный Fernet токен посетителя CMS (`auth_sessions.cms_token_encrypted`). Браузер SHALL получать HttpOnly cookie `santa_session` и читаемую `santa_csrf`; мутации с cookie MUST требовать `X-CSRF-Token`, равный `santa_csrf` (сравнение `compare_digest`). Токен CMS MUST NOT передаваться в браузер, в JSON-ответы, в MCP-ответы, в логи и в аудит. Каждый авторизованный запрос SHALL проверять сессию через CMS `GET /api/v1/auth/me`; при 401 CMS сессия Santa MUST удаляться и возвращаться 401 `unauthorized`, при `blocked=true` — 403 `user_blocked`, при ошибке CMS — 503/502 по маппингу. `GET /api/v1/me` SHALL возвращать локальный профиль после этой проверки. Refresh-эндпоинта в CMS нет.

#### Scenario: Cookie и CSRF
- **WHEN** пользователь после входа вызывает мутацию с cookie без `X-CSRF-Token` или с неверным заголовком
- **THEN** API отвечает 403, сессия и данные не меняются

#### Scenario: Токен CMS не виден в ответах
- **WHEN** проверяется ответ login/register/me и записи `audit_log`
- **THEN** значения visitor-токена CMS нет ни в JSON, ни в cookie, ни в аудите; в БД оно лежит только в зашифрованном поле

#### Scenario: Токен CMS истёк
- **WHEN** пользователь с действующей локальной сессией обращается к `/me`, донату или статусу, а CMS отвечает 401
- **THEN** сессия Santa удаляется, API отвечает 401 `unauthorized`, донат не создаётся; повторный вход создаёт новую сессию

#### Scenario: Пользователь заблокирован в CMS
- **WHEN** CMS возвращает `blocked=true` при проверке сессии или входе
- **THEN** API отвечает 403 `user_blocked`, админские и платёжные действия недоступны

### Requirement: Выход
`POST /api/v1/auth/logout` SHALL требовать авторизованную сессию, удалять её строку и очищать cookie `santa_session`/`santa_csrf`, а также best-effort вызывать CMS `POST /api/v1/auth/logout` с токеном этой сессии. Ошибка CMS MUST NOT мешать локальному выходу. Ответ — 204 (для MCP `auth_logout` — 200 `{"logged_out": true}`); повторный запрос с удалённым токеном MUST давать 401.

#### Scenario: Успешный выход
- **WHEN** пользователь вызывает `logout`
- **THEN** локальная сессия удалена, cookie очищены, CMS получил запрос выхода; повторный запрос с прежней cookie даёт 401

#### Scenario: CMS недоступен при выходе
- **WHEN** CMS отвечает ошибкой на `POST /api/v1/auth/logout`
- **THEN** локальная сессия всё равно удалена, cookie очищены, пользователь получает 204

### Requirement: Локальный профиль и привязка к CMS
Santa SHALL хранить локальный профиль участника: `users.cms_user_id` (`String(64)`, уникальный, nullable для исторических записей), `nickname` (уникальный по `lower`), `email`-зеркало из CMS, `public_id`, `avatar_seed`, `is_admin`, `is_blocked`, очки, уровни и служебные времена. Пароль, OTP, телефон и `contact_verified_at` MUST NOT храниться локально. Старые пользователи без `cms_user_id` SHALL сохраняться для истории донатов и подарков и могут связаться при входе через CMS с тем же email, если `cms_user_id` пуст; новый вход и регистрация MUST использовать только CMS. Уникальность `cms_user_id` MUST исключать два локальных профиля на одного посетителя CMS.

#### Scenario: Повторный вход не дублирует профиль
- **WHEN** один и тот же посетитель CMS входит несколько раз
- **THEN** используется один и тот же локальный `User` с тем же `cms_user_id`, публичный ID и история сохраняются

#### Scenario: Старый профиль без CMS
- **WHEN** в БД есть пользователь с `cms_user_id IS NULL` и его email входит через CMS
- **THEN** профиль связывается с `cms_user_id`, донаты и подарки остаются за ним; при другом `cms_user_id` связывание не выполняется

### Requirement: Администратор по email
Роль `is_admin` SHALL оставаться локальным флагом и выдаваться только пользователю, чей локальный email-адрес входит в `SANTA_ADMIN_CONTACTS`; сравнение SHALL выполняться без учёта регистра. Сверка MUST выполняться при старте, а также при регистрации и входе по email-зеркалу CMS; у остальных пользователей флаг MUST сниматься. Записи без `@` (в том числе телефоны) MUST игнорироваться. Админские эндпоинты и MCP-инструменты MUST отвечать 403 пользователю без `is_admin`.

#### Scenario: Email в списке админов
- **WHEN** пользователь входит с email из `SANTA_ADMIN_CONTACTS`
- **THEN** его локальный профиль получает `is_admin=true`, админские ручки доступны

#### Scenario: Email не в списке
- **WHEN** пользователь входит с email, отсутствующим в `SANTA_ADMIN_CONTACTS`
- **THEN** `is_admin=false`, админские ручки отвечают 403

### Requirement: Удаление passwordless-аутентификации
Система MUST удалить `POST /api/v1/auth/verify`, `GET /api/v1/auth/dev/code`, таблицу и модель `auth_challenges`, `ContactSender`/`LogContactSender`/SMTP/SMS-отправители, настройки OTP, поле `users.phone` и `users.contact_verified_at`. Фоновая задача `cleanup_expired_auth` SHALL удалять только истёкшие `auth_sessions` и MUST не падать при отсутствии `auth_challenges`. MCP `auth_verify` MUST быть удалён; `auth_register`, `auth_login`, `auth_logout` работают через CMS, session token выдаётся только MCP-клиенту.

#### Scenario: Старые OTP-маршруты удалены
- **WHEN** клиент вызывает `POST /api/v1/auth/verify` или `GET /api/v1/auth/dev/code`
- **THEN** API отвечает 404, запись `auth_challenges` не создаётся

#### Scenario: OTP-настройки не действуют
- **WHEN** в окружении заданы старые переменные OTP или отправителя кодов
- **THEN** настройки игнорируются или отвергаются валидацией, коды подтверждения не отправляются

#### Scenario: Чистка сессий
- **WHEN** фоновая задача отрабатывает при наличии просроченных `auth_sessions`
- **THEN** просроченные сессии удалены, действующие сохранены, повторный запуск идемпотентен
