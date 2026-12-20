import re
import time
from collections.abc import Callable
from datetime import UTC, datetime
from datetime import time as datetime_time
from pathlib import Path

import structlog

from santa.backup.errors import BackupError
from santa.backup.service import BackupService
from santa.core.errors import AppError
from santa.settings import Settings

logger = structlog.get_logger("santa.backup.schedule")

SCHEDULE_PATTERN = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
HEARTBEAT_FILE = ".heartbeat"
STATE_FILE = ".schedule-state"
HEARTBEAT_INTERVAL_SECONDS = 30.0
HEARTBEAT_MAX_AGE_SECONDS = 120.0
TICK_SECONDS = 5.0


def parse_schedule(value: str) -> datetime_time:
    match = SCHEDULE_PATTERN.match(value.strip())
    if match is None:
        raise ValueError("SANTA_BACKUP_SCHEDULE: ожидается время UTC в формате HH:MM")
    return datetime_time(int(match.group(1)), int(match.group(2)), tzinfo=UTC)


def is_due(now: datetime, schedule: datetime_time, last_run_date: str | None) -> bool:
    current = now.astimezone(UTC)
    if last_run_date == current.date().isoformat():
        return False
    return (current.hour, current.minute) >= (schedule.hour, schedule.minute)


def heartbeat_path(directory: str | Path) -> Path:
    return Path(directory) / HEARTBEAT_FILE


def state_path(directory: str | Path) -> Path:
    return Path(directory) / STATE_FILE


def touch_heartbeat(directory: str | Path) -> None:
    path = heartbeat_path(directory)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.write_text(datetime.now(UTC).isoformat(), encoding="utf-8")


def heartbeat_fresh(directory: str | Path, max_age_seconds: float = HEARTBEAT_MAX_AGE_SECONDS) -> bool:
    path = heartbeat_path(directory)
    if not path.is_file():
        return False
    return time.time() - path.stat().st_mtime <= max_age_seconds


def read_last_run(directory: str | Path) -> str | None:
    path = state_path(directory)
    if not path.is_file():
        return None
    value = path.read_text(encoding="utf-8").strip()
    return value or None


def write_last_run(directory: str | Path, day: str) -> None:
    path = state_path(directory)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.write_text(day, encoding="utf-8")


def run_daemon(
    settings: Settings,
    *,
    service: BackupService | None = None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    iterations: int | None = None,
) -> None:
    if not settings.backup.enabled:
        raise BackupError("backup_disabled", "SANTA_BACKUP_ENABLED=false: сервис резервного копирования выключен", 503)
    backup_service = service if service is not None else BackupService(settings)
    schedule = parse_schedule(settings.backup.schedule)
    directory = Path(settings.backup.dir)
    touch_heartbeat(directory)
    last_heartbeat = time.monotonic()
    completed = 0
    while iterations is None or completed < iterations:
        now = clock()
        if time.monotonic() - last_heartbeat >= HEARTBEAT_INTERVAL_SECONDS:
            touch_heartbeat(directory)
            last_heartbeat = time.monotonic()
        if is_due(now, schedule, read_last_run(directory)):
            try:
                manifest = backup_service.create()
                backup_service.rotate()
                logger.info("backup_schedule_done", name=manifest.name)
            except AppError as error:
                logger.error("backup_schedule_failed", code=error.code, message=error.message)
            except Exception as error:
                logger.exception("backup_schedule_failed", error_type=type(error).__name__)
            write_last_run(directory, now.astimezone(UTC).date().isoformat())
        completed += 1
        if iterations is None or completed < iterations:
            sleep(TICK_SECONDS)
