import os
import re
import secrets
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import structlog
from sqlalchemy.engine import make_url

from santa.backup.crypto import BackupCipher
from santa.backup.errors import BackupError, backup_failed
from santa.backup.manifest import (
    BackupManifest,
    backup_name,
    data_filename,
    manifest_filename,
    sha256_hex,
    validate_backup_name,
)
from santa.backup.rotation import rotation_plan
from santa.backup.storage import BackupStorageSet, build_storage
from santa.settings import Settings

logger = structlog.get_logger("santa.backup")

KEY_TABLES = (
    "users",
    "auth_sessions",
    "payments",
    "donations",
    "gifts",
    "atmosphere_state",
    "app_config",
    "results_snapshots",
    "draws",
    "payouts",
    "audit_log",
)
DATABASE_NAME_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")
OUTPUT_TAIL_LIMIT = 500


@dataclass(frozen=True)
class ConnectionInfo:
    host: str
    port: str
    user: str
    password: str
    database: str


def _tail(raw: bytes) -> str:
    return raw.decode("utf-8", errors="replace")[-OUTPUT_TAIL_LIMIT:].strip()


class BackupService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.config = settings.backup
        self.storage: BackupStorageSet = build_storage(self.config)

    def _connection(self) -> ConnectionInfo:
        try:
            url = make_url(self.settings.database_url)
        except Exception as error:
            raise backup_failed("Некорректный SANTA_DATABASE_URL") from error
        if not url.username or not url.database:
            raise backup_failed("В SANTA_DATABASE_URL не указаны пользователь или база")
        return ConnectionInfo(
            host=url.host or "localhost",
            port=str(url.port or 5432),
            user=url.username,
            password=str(url.password or ""),
            database=url.database,
        )

    def _environment(self, connection: ConnectionInfo) -> dict[str, str]:
        environment = dict(os.environ)
        environment["PGPASSWORD"] = connection.password
        environment["PGCONNECT_TIMEOUT"] = "10"
        return environment

    def _run(self, arguments: list[str], environment: dict[str, str]) -> subprocess.CompletedProcess[bytes]:
        try:
            return subprocess.run(arguments, env=environment, capture_output=True, check=False)
        except OSError as error:
            raise backup_failed("Не удалось запустить клиент PostgreSQL", {"error": type(error).__name__}) from error

    def _cipher(self) -> BackupCipher:
        key = self.config.key
        if key is None or not key.get_secret_value().strip():
            raise BackupError(
                "backup_not_configured",
                "Резервное копирование не настроено: задайте SANTA_BACKUP_KEY",
                503,
            )
        return BackupCipher(key)

    def _dump(self) -> bytes:
        pg_dump = shutil.which("pg_dump")
        if pg_dump is None:
            raise backup_failed("pg_dump не найден: установите postgresql-client")
        connection = self._connection()
        environment = self._environment(connection)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "backup.dump"
            arguments = [
                pg_dump,
                "-Fc",
                "-Z",
                "6",
                "--no-owner",
                "--no-privileges",
                "-h",
                connection.host,
                "-p",
                connection.port,
                "-U",
                connection.user,
                "-d",
                connection.database,
                "-f",
                str(path),
            ]
            result = self._run(arguments, environment)
            if result.returncode != 0 or not path.is_file():
                raise backup_failed(
                    "pg_dump завершился с ошибкой",
                    {"returncode": result.returncode, "stderr": _tail(result.stderr)},
                )
            return path.read_bytes()

    def create(self) -> BackupManifest:
        cipher = self._cipher()
        connection = self._connection()
        plaintext = self._dump()
        encrypted = cipher.encrypt(plaintext)
        now = datetime.now(UTC)
        base_name = backup_name(now)
        name = base_name
        suffix = 1
        while self.storage.exists(name):
            suffix += 1
            name = f"{base_name}-{suffix}"
        manifest = BackupManifest(
            name=name,
            created_at=now,
            data_file=data_filename(name),
            manifest_file=manifest_filename(name),
            encrypted_sha256=sha256_hex(encrypted),
            plaintext_sha256=sha256_hex(plaintext),
            size_bytes=len(plaintext),
            encrypted_size_bytes=len(encrypted),
            database=connection.database,
        )
        self.storage.write(manifest, encrypted)
        logger.info(
            "backup_created",
            name=manifest.name,
            size_bytes=manifest.size_bytes,
            encrypted_size_bytes=manifest.encrypted_size_bytes,
        )
        return manifest

    def list_backups(self) -> list[BackupManifest]:
        return sorted(self.storage.list_manifests(), key=lambda item: (item.created_at, item.name), reverse=True)

    def latest(self) -> BackupManifest:
        manifests = self.list_backups()
        if not manifests:
            raise BackupError("not_found", "Резервные копии не найдены", 404)
        return manifests[0]

    def _resolve_name(self, name: str | None) -> str:
        if name is None:
            return self.latest().name
        return validate_backup_name(name)

    def _load_verified(self, name: str) -> tuple[BackupManifest, bytes]:
        cipher = self._cipher()
        manifest = self.storage.read_manifest(name)
        if (
            manifest.name != name
            or manifest.data_file != data_filename(name)
            or manifest.manifest_file != manifest_filename(name)
        ):
            raise BackupError(
                "backup_corrupted",
                "Манифест не соответствует имени резервной копии",
                422,
                {"backup": name},
            )
        encrypted = self.storage.read_data(name)
        if sha256_hex(encrypted) != manifest.encrypted_sha256:
            raise BackupError(
                "backup_corrupted",
                "SHA-256 зашифрованного файла не совпадает с манифестом",
                422,
                {"backup": name},
            )
        try:
            plaintext = cipher.decrypt(encrypted)
        except ValueError as error:
            raise BackupError(
                "backup_corrupted",
                "Не удалось расшифровать резервную копию",
                422,
                {"backup": name},
            ) from error
        if len(plaintext) != manifest.size_bytes or sha256_hex(plaintext) != manifest.plaintext_sha256:
            raise BackupError(
                "backup_corrupted",
                "SHA-256 дампа не совпадает с манифестом",
                422,
                {"backup": name},
            )
        return manifest, plaintext

    def _psql(self, connection: ConnectionInfo, database: str, sql: str) -> str:
        psql = shutil.which("psql")
        if psql is None:
            raise backup_failed("psql не найден: установите postgresql-client")
        arguments = [
            psql,
            "-X",
            "-q",
            "-t",
            "-A",
            "-v",
            "ON_ERROR_STOP=1",
            "-h",
            connection.host,
            "-p",
            connection.port,
            "-U",
            connection.user,
            "-d",
            database,
            "-c",
            sql,
        ]
        result = self._run(arguments, self._environment(connection))
        if result.returncode != 0:
            raise backup_failed(
                "psql завершился с ошибкой",
                {"returncode": result.returncode, "stderr": _tail(result.stderr)},
            )
        return result.stdout.decode("utf-8", errors="replace")

    def _database_exists(self, connection: ConnectionInfo, database: str) -> bool:
        output = self._psql(
            connection,
            "postgres",
            f"SELECT 1 FROM pg_database WHERE datname = '{database}'",
        )
        return output.strip() == "1"

    def _create_database(self, connection: ConnectionInfo, database: str) -> None:
        self._psql(connection, "postgres", f'CREATE DATABASE "{database}"')

    def _drop_database(self, connection: ConnectionInfo, database: str) -> None:
        self._psql(connection, "postgres", f'DROP DATABASE IF EXISTS "{database}" WITH (FORCE)')

    def _restore_dump(self, connection: ConnectionInfo, target: str, plaintext: bytes) -> None:
        pg_restore = shutil.which("pg_restore")
        if pg_restore is None:
            raise backup_failed("pg_restore не найден: установите postgresql-client")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "restore.dump"
            path.write_bytes(plaintext)
            os.chmod(path, 0o600)
            arguments = [
                pg_restore,
                "--clean",
                "--if-exists",
                "--no-owner",
                "--no-privileges",
                "-h",
                connection.host,
                "-p",
                connection.port,
                "-U",
                connection.user,
                "-d",
                target,
                str(path),
            ]
            result = self._run(arguments, self._environment(connection))
            if result.returncode != 0:
                raise backup_failed(
                    "pg_restore завершился с ошибкой",
                    {"returncode": result.returncode, "stderr": _tail(result.stderr)},
                )

    def _inspect(self, connection: ConnectionInfo, database: str) -> tuple[dict[str, int], list[str]]:
        rows = self._psql(
            connection,
            database,
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_type = 'BASE TABLE'",
        )
        existing = {line.strip() for line in rows.splitlines() if line.strip()}
        present = [table for table in KEY_TABLES if table in existing]
        counts: dict[str, int] = {}
        if present:
            query = " UNION ALL ".join(f"SELECT '{table}', count(*) FROM \"{table}\"" for table in present)
            output = self._psql(connection, database, query)
            for line in output.splitlines():
                parts = line.split("|")
                if len(parts) == 2:
                    counts[parts[0]] = int(parts[1])
        missing = [table for table in KEY_TABLES if table not in existing]
        return counts, missing

    def _restore_to(self, name: str | None, target_database: str | None, force: bool) -> dict[str, Any]:
        resolved = self._resolve_name(name)
        manifest, plaintext = self._load_verified(resolved)
        connection = self._connection()
        temporary = target_database is None
        if target_database is None:
            target = f"santa_restore_{secrets.token_hex(6)}"
        else:
            if not DATABASE_NAME_PATTERN.match(target_database):
                raise BackupError(
                    "validation_failed",
                    "Некорректное имя целевой базы",
                    422,
                    {"database": target_database},
                )
            target = target_database
            if target == connection.database and not force:
                raise BackupError(
                    "confirmation_required",
                    "Восстановление поверх рабочей БД требует --force или confirm=true",
                    400,
                    {"database": target},
                )
        created = False
        try:
            if temporary or not self._database_exists(connection, target):
                self._create_database(connection, target)
                created = True
            self._restore_dump(connection, target, plaintext)
            tables, missing = self._inspect(connection, target)
        finally:
            if temporary and created:
                try:
                    self._drop_database(connection, target)
                except BackupError:
                    logger.warning("backup_temporary_drop_failed", database=target)
        logger.info(
            "backup_restored",
            name=manifest.name,
            target_database=target,
            temporary=temporary,
            missing_tables=missing,
        )
        return {
            "backup": manifest.name,
            "target_database": target,
            "temporary": temporary,
            "tables": tables,
            "missing_tables": missing,
            "rows_total": sum(tables.values()),
            "restored": True,
        }

    def restore(
        self,
        name: str | None = None,
        target_database: str | None = None,
        force: bool = False,
    ) -> dict[str, Any]:
        return self._restore_to(name, target_database, force)

    def verify(self, name: str | None = None) -> dict[str, Any]:
        report = self._restore_to(name, None, False)
        report["ok"] = not report["missing_tables"]
        return report

    def rotate(self) -> dict[str, Any]:
        manifests = self.list_backups()
        kept, removed = rotation_plan(
            manifests,
            self.config.keep_daily,
            self.config.keep_weekly,
            self.config.keep_monthly,
        )
        for manifest in removed:
            self.storage.delete(manifest.name)
        logger.info(
            "backup_rotated",
            kept=[manifest.name for manifest in kept],
            removed=[manifest.name for manifest in removed],
        )
        return {
            "kept": [manifest.name for manifest in kept],
            "removed": [manifest.name for manifest in removed],
        }
