# Spec Delta

## Purpose
Дельта фиксирует удаление capability `passwordless-auth` из change #85: вход и регистрация по одноразовому коду, `auth_challenges`, `ContactSender`, подтверждение контакта, dev-код, телефон и роль админа по подтверждённому контакту заменены на `cms-visitor-auth` (email+пароль и visitor-токен CMS, локальный профиль с `users.cms_user_id`).

## REMOVED Requirements

### Requirement: Подтверждение контакта одноразовым кодом
**Reason**: Вход и регистрация переведены в headless CMS (visitor auth по email и паролю); локальные OTP, `auth_challenges` и отправители кода удаляются.
**Migration**: Регистрация и вход выполняются через `cms-visitor-auth`; поля OTP и `auth_challenges` удаляются миграцией.

### Requirement: Регистрация с подтверждением контакта
**Reason**: Пользователь создаётся в CMS по email и паролю; Santa создаёт локальный профиль с `users.cms_user_id`, ник хранится локально.
**Migration**: `POST /api/v1/auth/register {nickname,email,password}` вызывает CMS и создаёт локальный профиль; `POST /api/v1/auth/verify` удалён.

### Requirement: Вход по коду и единые ответы
**Reason**: Вход идёт через CMS `POST /api/v1/auth/login`; локальные челленджи и `POST /auth/verify` не нужны, сессия Santa по-прежнему выдаётся только cookie.
**Migration**: Ответы входа/регистрации описаны в `cms-visitor-auth`; неверные данные CMS дают 401 `invalid_credentials`.

### Requirement: Отправитель кода ContactSender
**Reason**: Коды подтверждения больше не отправляются; `ContactSender`, SMTP/SMS-адаптеры, `SANTA_CONTACT_SENDER_URL` и dev-эндпоинт кода удаляются.
**Migration**: Удалить `GET /api/v1/auth/dev/code` и настройки отправителя; e2e и smoke перевести на CMS или `FakeCmsClient`.

### Requirement: Роль администратора только подтверждённому контакту
**Reason**: Подтверждения контакта в Santa больше нет; `is_admin` — локальный флаг, назначаемый по email из `SANTA_ADMIN_CONTACTS`, который приходит из CMS и хранится как зеркало.
**Migration**: Сверка `ensure_admins` выполняется по email на старте, регистрации и входе; телефон в списке админов не используется.

### Requirement: Безопасный сид только в dev
**Reason**: Требование сохраняется в силе, но в тексте остаются ссылки на OTP/подтверждённый контакт; сид не создаёт CMS-учётки и телефоны.
**Migration**: Сид остаётся dev-only и не даёт входа в CMS; проверка запуска сида в prod сохраняется.

### Requirement: Чистка истёкших сессий и челленджей
**Reason**: Таблица `auth_challenges` удалена; чистка нужна только для истёкших `auth_sessions`.
**Migration**: Фоновая задача удаляет только просроченные сессии с периодом `SANTA_AUTH_CLEANUP_INTERVAL_SECONDS`.
