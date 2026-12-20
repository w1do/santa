# Резервное копирование

Копии делает `pg_dump -Fc -Z 6` (custom format, сжатие), файл шифруется Fernet: ключ получается из `SANTA_BACKUP_KEY` через SHA-256, поэтому подходит любая длинная случайная строка. Рядом с дампом лежит манифест JSON с UTC-временем, размером, именем базы и SHA-256 дампа до и после шифрования. Имя копии — `santa-YYYYmmddTHHMMSSZ`.

## Настройка

Переменные в `.env` (префикс `SANTA_BACKUP_`):

| Переменная | Что задаёт |
|---|---|
| `SANTA_BACKUP_ENABLED` | Включает проверку ключа в `Settings` в prod и демон `backup`; при `false` демон завершается ошибкой `backup_disabled` |
| `SANTA_BACKUP_DIR` | Каталог копий; в prod-стеке `/backups` на томе `santa_backups` |
| `SANTA_BACKUP_KEY` | Ключ шифрования; в prod обязателен, не короче 32 символов и не из одного повторяющегося символа |
| `SANTA_BACKUP_SCHEDULE` | Время ежедневной копии по UTC, `HH:MM` (по умолчанию `03:30`) |
| `SANTA_BACKUP_KEEP_DAILY`, `SANTA_BACKUP_KEEP_WEEKLY`, `SANTA_BACKUP_KEEP_MONTHLY` | Окна ротации, по умолчанию `7`, `4`, `12` |
| `SANTA_BACKUP_S3_ENDPOINT`, `SANTA_BACKUP_S3_BUCKET`, `SANTA_BACKUP_S3_ACCESS_KEY`, `SANTA_BACKUP_S3_SECRET_KEY`, `SANTA_BACKUP_S3_REGION` | S3-совместимое хранилище вне хоста; четыре обязательных поля задаются вместе |

`make env` генерирует `SANTA_BACKUP_KEY`, если в `.env` пусто. Ключ не попадает в логи, манифест и образ. Хранить его нужно отдельно от копий и от S3: без ключа копии не расшифровать.

В прод-стеке `docker-compose.prod.yml` сервис `backup` собран из того же образа `santa-backend:prod` с `postgresql-client-16`, монтирует том `santa_backups` в `/backups` и запускает `python -m santa.backup daemon`. Тот же том подключён к `backend`, чтобы MCP-инструменты видели те же файлы. Демон проверяет время раз в несколько секунд, раз в сутки делает копию и ротацию, пишет heartbeat для healthcheck. При `SANTA_BACKUP_ENABLED=false` демон не стартует и завершается ошибкой `backup_disabled`.

Для MCP нужен scope `backup.manage` в `SANTA_MCP_SCOPES` и у токена в `SANTA_MCP_TOKENS`. `backup_restore` без `confirm=true` отвечает `confirmation_required` и ничего не меняет.

## S3

S3-совместимое хранилище (MinIO, Selectel, Yandex Object Storage и т.п.) задаётся endpoint, bucket, ключами и регионом. Запросы подписываются AWS Signature V4, используются path-style пути `endpoint/bucket/key`.

Если S3 настроен, каждая копия пишется в локальный том и в S3. Чтение берёт локальный файл, а при его отсутствии — объект из S3. Ротация удаляет копию в обоих местах. Без S3 копии живут только на хосте.

## CLI

Команды выполняются в контейнере, чтобы видеть том и окружение:

```bash
docker compose -f docker-compose.prod.yml run --rm backup python -m santa.backup create
docker compose -f docker-compose.prod.yml run --rm backup python -m santa.backup list
docker compose -f docker-compose.prod.yml run --rm backup python -m santa.backup verify
docker compose -f docker-compose.prod.yml run --rm backup python -m santa.backup verify santa-20261219T033000Z
docker compose -f docker-compose.prod.yml run --rm backup python -m santa.backup restore
docker compose -f docker-compose.prod.yml run --rm backup python -m santa.backup restore --target-db santa --force
docker compose -f docker-compose.prod.yml run --rm backup python -m santa.backup rotate --dry-run
docker compose -f docker-compose.prod.yml run --rm backup python -m santa.backup rotate
```

Те же действия: `make backup`, `make backup-list`, `make backup-verify BACKUP=имя`. Для локальной разработки команду можно запускать из `backend` с `uv run python -m santa.backup ...`, задав `SANTA_DATABASE_URL` на доступную базу, `SANTA_BACKUP_DIR` и `SANTA_BACKUP_KEY`.

`restore` без имени берёт последнюю копию. Без `--target-db` создаётся временная база `santa_restore_...`, в неё восстанавливается дамп, выводится отчёт, затем база удаляется. Рабочая база при этом не меняется. Восстановление в рабочую базу требует явного `--target-db <имя>` и `--force`; без `--force` команда отвечает `confirmation_required`. Имя целевой базы проверяется до выполнения SQL.

## Восстановление пошагово

1. Посмотреть копии: `make backup-list` или команда `list`. Выбрать имя по времени.
2. Проверить копию: `verify <имя>`. Проверяются манифест, SHA-256 зашифрованного файла и дампа, расшифровка, восстановление во временную базу, наличие ключевых таблиц (`users`, `donations`, `gifts`, `payments`, `audit_log` и остальных) и счёт строк по ним.
3. Сделать свежую копию текущего состояния, даже если оно повреждено.
4. Остановить запись: `docker compose -f docker-compose.prod.yml stop backend frontend`.
5. Восстановить в рабочую базу: `docker compose -f docker-compose.prod.yml run --rm backup python -m santa.backup restore <имя> --target-db <имя_базы_из_SANTA_DATABASE_URL> --force`.
6. Поднять сервисы: `docker compose -f docker-compose.prod.yml up -d backend frontend caddy`. Проверить `/ready`, `/stats` и число пользователей/донатов.

Если нужно только посмотреть данные из копии, восстанавливайте без `--target-db`: временная база создаётся и удаляется сама, рабочая не затрагивается.

## Ротация

Хранятся последние копии за `KEEP_DAILY` дней, `KEEP_WEEKLY` недель и `KEEP_MONTHLY` месяцев; наборы объединяются. В каждой группе остаётся самая свежая копия. `rotate --dry-run` показывает план без удаления. Ротация запускается после ежедневной копии и вручную.

## RPO и RTO

RPO при ежедневном расписании — до 24 часов, плюс ручной `create` перед рискованными действиями. При настроенном S3 копия переживает потерю хоста и тома; без S3 потеря тома означает потерю всех копий.

RTO складывается из скачивания копии, расшифровки, `pg_restore` и проверки. Для базы Santa это обычно единицы минут; точное время зависит от размера базы и диска. `verify` заранее проверяет, что копия читается и восстанавливается, поэтому в аварии не тратится время на разбор повреждённого файла.

## Проверки

Unit-тесты покрывают шифрование, манифест, ротацию, локальное и S3-хранилище, CLI, планировщик и запрет восстановления поверх рабочей базы без подтверждения. Интеграционный тест `tests/test_backup_integration.py` делает `create`, `verify`, восстановление во временную базу и сверяет счёт строк; он пропускается с пометкой, если `pg_dump`/`pg_restore`/`psql` недоступны или их мажорная версия не совпадает с сервером. CI ставит `postgresql-client-16` под `postgres:16`.
