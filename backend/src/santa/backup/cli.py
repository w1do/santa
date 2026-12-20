import argparse
import json
import logging
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import structlog
from pydantic import ValidationError

from santa.backup.rotation import rotation_plan
from santa.backup.schedule import heartbeat_fresh, run_daemon
from santa.backup.service import BackupService
from santa.core.errors import AppError
from santa.settings import Settings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m santa.backup", description="Резервное копирование Santa")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("create", help="Создать зашифрованную копию БД")
    commands.add_parser("list", help="Показать копии из локального хранилища и S3")

    restore = commands.add_parser("restore", help="Восстановить копию во временную или указанную БД")
    restore.add_argument("name", nargs="?", default=None, help="Имя копии; без имени — последняя")
    restore.add_argument("--target-db", default=None, help="Целевая база; без значения — временная")
    restore.add_argument("--force", action="store_true", help="Разрешить перезапись рабочей БД")

    verify = commands.add_parser("verify", help="Проверить копию восстановлением во временную БД")
    verify.add_argument("name", nargs="?", default=None, help="Имя копии; без имени — последняя")

    rotate = commands.add_parser("rotate", help="Удалить копии вне окон хранения")
    rotate.add_argument("--dry-run", action="store_true", help="Только показать план без удаления")

    commands.add_parser("daemon", help="Ежедневно создавать копии по SANTA_BACKUP_SCHEDULE")
    commands.add_parser("health", help="Проверить свежесть heartbeat демона")
    return parser


def _print_json(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def configure_cli_logging() -> None:
    structlog.configure(
        processors=[
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(ensure_ascii=False),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        cache_logger_on_first_use=False,
    )


def main(argv: Sequence[str] | None = None) -> int:
    configure_cli_logging()
    parser = build_parser()
    arguments = parser.parse_args(argv)
    try:
        settings = Settings()
        if arguments.command == "health":
            if not heartbeat_fresh(Path(settings.backup.dir)):
                print("Heartbeat демона резервного копирования устарел", file=sys.stderr)
                return 1
            _print_json({"status": "ok"})
            return 0
        if arguments.command == "daemon":
            run_daemon(settings)
            return 0
        service = BackupService(settings)
        if arguments.command == "create":
            _print_json(service.create().model_dump(mode="json"))
            return 0
        if arguments.command == "list":
            manifests = service.list_backups()
            _print_json({"backups": [manifest.model_dump(mode="json") for manifest in manifests]})
            return 0
        if arguments.command == "restore":
            report = service.restore(arguments.name, arguments.target_db, arguments.force)
            _print_json(report)
            return 0
        if arguments.command == "verify":
            report = service.verify(arguments.name)
            _print_json(report)
            return 0 if report["ok"] else 1
        if arguments.command == "rotate":
            if arguments.dry_run:
                manifests = service.list_backups()
                kept, removed = rotation_plan(
                    manifests,
                    settings.backup.keep_daily,
                    settings.backup.keep_weekly,
                    settings.backup.keep_monthly,
                )
                _print_json(
                    {
                        "kept": [manifest.name for manifest in kept],
                        "removed": [manifest.name for manifest in removed],
                        "dry_run": True,
                    }
                )
                return 0
            _print_json(service.rotate())
            return 0
        return 1
    except ValidationError as error:
        print(f"Ошибка конфигурации: {error}", file=sys.stderr)
        return 1
    except AppError as error:
        print(f"Ошибка: {error.message}", file=sys.stderr)
        return 1
    except ValueError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
