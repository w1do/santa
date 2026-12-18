# Spec Delta

## Purpose
Дельта описывает серверный клиент headless CMS w1do: единую точку запросов с проектным ключом и visitor-токеном, хранение токена посетителя на сервере, таймауты, ретраи и обработку 429/401/5xx, маппинг ошибок CMS в доменные ошибки Santa и тестовую подмену через `FakeCmsClient`. Браузер с CMS не общается.

## ADDED Requirements

### Requirement: Серверный клиент CMS и конфигурация
Система SHALL иметь пакет `backend/src/santa/modules/cms/` с протоколом `CmsClient`, реализацией `HttpCmsClient` на `httpx`, `NullCmsClient` и фабрикой `build_cms_client`, передаваемыми через `AppContext.cms`. Все запросы к CMS MUST идти на `CMS_API` + `/api/v1/...` с заголовком `X-Api-Key: CMS_API_KEY`; visitor-запросы MUST дополнительно передавать `Authorization: Bearer <токен посетителя>`; запросы подписки и отмены MUST передавать `Idempotency-Key`. `CMS_API`, `CMS_ID`, `CMS_API_KEY` MAY задаваться также как `SANTA_CMS_API`, `SANTA_CMS_ID`, `SANTA_CMS_API_KEY`; в prod они обязательны, а без корректной конфигурации в dev используется `NullCmsClient`, и вызовы дают 503 `cms_unavailable`. `CMS_API_KEY` и токен посетителя MUST NOT попадать в браузер, ответы API, логи и `audit_log`. Браузер MUST NOT обращаться к CMS, CORS для CMS MUST NOT использоваться.

#### Scenario: Запросы к CMS идут только с backend
- **WHEN** пользователь регистрируется, входит или создаёт донат
- **THEN** браузер обращается только к API Santa, а backend вызывает CMS server-to-server с `X-Api-Key` и, где требуется, visitor Bearer; в ответах и логах нет ключа и токена

#### Scenario: CMS не настроена
- **WHEN** в dev не заданы `CMS_API`/`CMS_API_KEY`
- **THEN** backend стартует с `NullCmsClient`, а регистрация/вход/платёж отвечают 503 `cms_unavailable`; в prod такой старт запрещён валидацией `Settings`

#### Scenario: Секреты не утекают
- **WHEN** CMS возвращает ошибку с телом запроса или заголовками
- **THEN** в логах и аудите нет `X-Api-Key`, visitor-токена, пароля и полного тела ответа с секретами

### Requirement: Шифрование токена посетителя
Токен посетителя CMS SHALL храниться только на сервере Santa в `auth_sessions.cms_token_encrypted` (`Text`) в зашифрованном виде (`CmsTokenCipher` на Fernet, ключ `SANTA_CMS_TOKEN_KEY`; при невалидной Fernet-строке ключ выводится из её SHA-256). Расшифровка SHALL выполняться только для вызова CMS от имени владельца сессии. Браузер MUST получать только `santa_session` (HttpOnly) и `santa_csrf`; токен CMS MUST NOT возвращаться в JSON, cookie и MCP-ответах.

#### Scenario: Токен сохранён и не виден клиенту
- **WHEN** вход или регистрация через CMS прошли успешно
- **THEN** в `auth_sessions.cms_token_encrypted` лежит шифротекст, в ответе и cookie его нет, расшифровка даёт исходный токен

#### Scenario: Ключ шифрования не задан в prod
- **WHEN** сервис стартует в prod с пустым `SANTA_CMS_TOKEN_KEY`
- **THEN** старт падает с ошибкой настроек; сессии с токеном CMS не создаются

### Requirement: Таймауты, ретраи и 429 CMS
`HttpCmsClient` SHALL применять `SANTA_CMS_TIMEOUT_SECONDS` к каждому запросу и делать не более `SANTA_CMS_RETRY_ATTEMPTS` попыток (включая первую). Повторы MUST выполняться для сетевых ошибок, 5xx и 429 по всем операциям; 401/422/404 MUST NOT повторяться. При 429 с числовым `Retry-After` задержка SHALL следовать заголовку, но не превышать `SANTA_CMS_RETRY_MAX_SECONDS`; без заголовка MUST использоваться задержка `SANTA_CMS_RETRY_BASE_SECONDS × 2^n` с джиттером 0.5..1.5 и верхним лимитом `SANTA_CMS_RETRY_MAX_SECONDS`. После исчерпания попыток: 5xx/сеть/таймаут → 503 `cms_unavailable`; 429 на login/register → 429 `too_many_attempts`; 429 на остальных вызовах → 429 `cms_rate_limited`.

#### Scenario: 429 с Retry-After
- **WHEN** CMS отвечает 429 с `Retry-After: 0.5`
- **THEN** клиент ждёт указанное время (не больше максимума) и повторяет запрос; при исчерпании лимита возвращает доменную ошибку 429

#### Scenario: 429 без Retry-After
- **WHEN** CMS отвечает 429 без `Retry-After`
- **THEN** клиент делает ограниченное число повторов с экспоненциальной задержкой и джиттером, затем возвращает 429 (`too_many_attempts` для входа/регистрации, `cms_rate_limited` иначе)

#### Scenario: CMS недоступна
- **WHEN** запрос к CMS завершается таймаутом, сетевым сбоем или 5xx после всех повторов
- **THEN** API Santa возвращает 503 `cms_unavailable`, локальные данные не искажаются, секреты не логируются

### Requirement: Маппинг ошибок и 401 visitor-токена
Клиент SHALL разбирать конверт ошибки CMS `{"error":{"code","message","details","trace_id"}}` и преобразовывать её в ошибку Santa (`modules/cms/mapping.py`): 401/422 на login MUST давать 401 `invalid_credentials`; 422 регистрации с упоминанием email SHALL давать 409 `email_taken`; прочие 422 SHALL давать 422 `validation_failed`; 401 на visitor-вызове MUST давать 401 `cms_unauthorized`, а после удаления всех отклонённых сессий — 401 `unauthorized`; 404 SHALL давать 404 `cms_not_found`; прочие статусы — `cms_error` с кодом CMS; 5xx и сеть — 503 `cms_unavailable`. Коды `CmsError` не должны раскрывать ключ и токен. Refresh-запрос в CMS MUST NOT выполняться.

#### Scenario: Токен CMS истёк
- **WHEN** CMS отвечает 401 на `GET /api/v1/auth/me` или `GET /api/v1/pay/subscriptions` с токеном сессии
- **THEN** соответствующая `auth_sessions` удаляется, API отвечает 401 `unauthorized` (или `cms_unauthorized` до удаления), другие сессии пользователя остаются; cookie браузера очищаются только при явном выходе

#### Scenario: Неверные данные входа
- **WHEN** CMS отклоняет `POST /api/v1/auth/login` с 401 или 422
- **THEN** Santa отвечает 401 `invalid_credentials` без cookie, не раскрывая, существует ли email

#### Scenario: Проектный ключ не принят CMS
- **WHEN** CMS отвечает 401 на запрос с неверным `X-Api-Key`
- **THEN** API возвращает 401 `cms_unauthorized`/`cms_error` по маппингу, в лог пишется причина без значения ключа, донат и сессия не создаются

### Requirement: Тестовая подмена CMS
`CmsClient` SHALL быть протоколом, подменяемым в тестах `FakeCmsClient` из `backend/tests/fakes.py` через `AppContext.cms`. Тесты MUST NOT выполнять реальные HTTP-запросы к CMS и MUST покрывать заголовки, ретраи, 429, 401, 422, 5xx, таймауты, шифрование токена, `NullCmsClient` и отсутствие секретов в логах/аудите в `backend/tests/test_cms_client.py`.

#### Scenario: Тесты без сети
- **WHEN** запускается backend-тест с `FakeCmsClient`
- **THEN** ответы CMS задаются тестом, реальный `CMS_API` не вызывается, результаты детерминированы

#### Scenario: Проверка ретрая без реального ожидания
- **WHEN** тест эмулирует 429 без `Retry-After`
- **THEN** число попыток и задержки проверяются через подменяемый sleep/часы, тест не ждёт реальные секунды
