# Spec Delta

## Purpose
Дельта описывает защиту периметра: доверенные прокси и корректный клиентский адрес для rate limit, общий Redis-лимитер, CSP/HSTS фронтенда, проверку Origin и лимиты WebSocket, лимиты публичных ручек, размера тела запроса, а также scopes, ротацию токена и Host-проверку MCP.

## ADDED Requirements

### Requirement: Rate limit за Next-прокси и доверенные прокси
Next-прокси `frontend/src/app/api/v1/[...path]/route.ts` SHALL выставлять `X-Forwarded-For` из адреса клиента и MUST не пробрасывать клиентский заголовок. Backend `client_key` MUST учитывать `X-Forwarded-For` только если `request.client.host` входит в `SANTA_TRUSTED_PROXIES`, выбирая первый недоверенный адрес при обходе справа налево; при недоверенном пире заголовок MUST игнорироваться. В `SANTA_ENV=prod` пустой `SANTA_TRUSTED_PROXIES` MUST запрещать старт.

#### Scenario: Клиент за доверенным прокси
- **WHEN** запрос проходит TLS-прокси и Next-прокси, а `request.client.host` входит в `SANTA_TRUSTED_PROXIES`
- **THEN** лимит считается по реальному адресу клиента из `X-Forwarded-For`, подменённый клиентом левый адрес игнорируется

#### Scenario: Недоверенный пир
- **WHEN** запрос приходит не от адреса из `SANTA_TRUSTED_PROXIES` с поддельным `X-Forwarded-For`
- **THEN** ключ лимита строится по адресу соединения, заголовок не влияет на лимит

#### Scenario: Разные клиенты за прокси не делят лимит
- **WHEN** два клиента с разными адресами за одним прокси превышают лимит вместе, но порознь не превышают
- **THEN** оба получают успешные ответы, а третий запрос сверх лимита одного клиента получает 429

### Requirement: Общий Redis rate limiter
`RateLimiter` SHALL использовать Redis при заданном `SANTA_REDIS_URL` и выполнять проверку атомарным Lua-скриптом скользящего окна с истечением ключа. При `SANTA_ENV=prod` `SANTA_REDIS_URL` MUST быть обязателен; в `dev` без него SHALL использоваться in-memory лимитер с предупреждением в лог. Лимиты MUST действовать для входа и регистрации, донатов, `/feed`, `/stats`, `/leaderboard` (на IP), вебхука и dev-мока (на IP) и MCP (на токен). Превышение MUST отвечать 429 `rate_limited` с `Retry-After`.

#### Scenario: Лимит общий для двух воркеров
- **WHEN** два процесса backend с одним `SANTA_REDIS_URL` обрабатывают запросы одного клиента
- **THEN** после исчерпания лимита в одном процессе запросы отклоняются в обоих, счётчик общий

#### Scenario: Fallback только в dev
- **WHEN** в `SANTA_ENV=dev` не задан `SANTA_REDIS_URL`
- **THEN** лимитер работает в памяти и пишет предупреждение, а в `SANTA_ENV=prod` без Redis сервис не стартует

#### Scenario: Лимит публичной ленты
- **WHEN** IP превышает `SANTA_RATE_LIMIT_PUBLIC_PER_MINUTE` на `GET /api/v1/feed`
- **THEN** ответ 429 `rate_limited`, в заголовке `Retry-After` указано окно ожидания

### Requirement: Лимит размера тела запроса
Middleware MUST отклонять запрос, у которого `Content-Length` или фактически прочитанное тело больше `SANTA_MAX_BODY_BYTES` (по умолчанию 65536), ответом 413 `payload_too_large` до разбора JSON и до записи в БД. Для вебхука подпись MUST считаться по прочитанным байтам в пределах лимита.

#### Scenario: Большое тело
- **WHEN** клиент отправляет `POST /api/v1/donations` с телом больше лимита
- **THEN** API отвечает 413, платёж не создаётся

#### Scenario: Тело в пределах лимита
- **WHEN** тело запроса меньше или равно `SANTA_MAX_BODY_BYTES`
- **THEN** запрос обрабатывается штатно, подпись вебхука проверяется по исходным байтам

### Requirement: CSP и HSTS фронтенда
`frontend/src/proxy.ts` SHALL формировать CSP с nonce на каждый запрос (`default-src 'self'`, `script-src` с nonce и `'strict-dynamic'`, `style-src 'self' 'unsafe-inline'`, `img-src 'self' data:`, `font-src 'self'`, `connect-src 'self' wss:`, `frame-ancestors 'none'`, `base-uri 'self'`, `form-action 'self'`, `object-src 'none'`) и передавать nonce в запрос через `x-nonce`. `frontend/next.config.ts` SHALL в production отдавать `Strict-Transport-Security: max-age=31536000; includeSubDomains`, а также заголовки `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`, `Permissions-Policy`; в development HSTS MUST не добавляться.

#### Scenario: Prod-ответ фронтенда
- **WHEN** страница отдаётся production-сборкой Next.js
- **THEN** в ответе есть HSTS и CSP, включая `frame-ancestors 'none'` и `object-src 'none'`

#### Scenario: Dev-ответ фронтенда
- **WHEN** запущен `next dev`
- **THEN** CSP и заголовки безопасности присутствуют, HSTS не выставляется

### Requirement: Защита WebSocket
WebSocket `/api/v1/ws` SHALL принимать подключение только при Origin из `SANTA_CORS_ORIGINS`; при ином Origin MUST закрывать соединение кодом 1008 до `accept`. Хаб MUST ограничивать число соединений с адреса (`SANTA_WS_MAX_CONNECTIONS_PER_IP`, 10) и всего (`SANTA_WS_MAX_TOTAL_CONNECTIONS`, 1000), размер сообщения (`SANTA_WS_MAX_MESSAGE_BYTES`, 4096, иначе close 1009) и частоту сообщений (не более 10 в секунду, иначе close 1008). Невалидный JSON MUST игнорироваться с ограничением частоты.

#### Scenario: Чужой Origin
- **WHEN** клиент открывает WebSocket с Origin не из `SANTA_CORS_ORIGINS`
- **THEN** соединение закрывается кодом 1008 без добавления в хаб и без рассылки `online`

#### Scenario: Слишком большое сообщение
- **WHEN** клиент отправляет кадр больше `SANTA_WS_MAX_MESSAGE_BYTES`
- **THEN** сервер закрывает соединение кодом 1009 и удаляет его из хаба

#### Scenario: Лимит соединений
- **WHEN** с одного адреса открывается больше `SANTA_WS_MAX_CONNECTIONS_PER_IP` соединений
- **THEN** лишние закрываются кодом 1008, уже принятые продолжают получать события

### Requirement: MCP scopes, ротация токена и Host
MCP-инструмент SHALL требовать scope (`content.read`, `content.write`, `payments.write`, `admin`, `auth`); набор задаёт `SANTA_MCP_SCOPES`. Инструмент вне scope скрыт из `tools/list` и `capabilities`, прямой вызов — `forbidden`. Доступ MUST принимать `SANTA_MCP_TOKEN` и `SANTA_MCP_TOKEN_PREVIOUS` через `compare_digest`, аудит пишет только префикс токена. В prod пустой `SANTA_MCP_ALLOWED_HOSTS` MUST запрещать старт; DNS-rebinding включён. Вызовы лимитирует `SANTA_RATE_LIMIT_MCP_PER_MINUTE`.

#### Scenario: Инструмент вне scope
- **WHEN** ключ с `SANTA_MCP_SCOPES=content.read` вызывает `admin_draw`
- **THEN** инструмент не виден в `tools/list` и `capabilities`, прямой вызов возвращает `forbidden`, розыгрыш не запускается, попытка пишется в аудит

#### Scenario: Ротация токена
- **WHEN** оператор задаёт новый `SANTA_MCP_TOKEN` и сохраняет старый в `SANTA_MCP_TOKEN_PREVIOUS`
- **THEN** оба токена проходят аутентификацию; после уборки старого токена старый получает 401, новый продолжает работать

#### Scenario: Пустой Host в prod
- **WHEN** сервис стартует с `SANTA_ENV=prod` и пустым `SANTA_MCP_ALLOWED_HOSTS`
- **THEN** старт завершается ошибкой настроек

#### Scenario: Лимит MCP
- **WHEN** токен превышает `SANTA_RATE_LIMIT_MCP_PER_MINUTE` вызовов
- **THEN** MCP отвечает 429 `rate_limited`, инструменты не выполняются
