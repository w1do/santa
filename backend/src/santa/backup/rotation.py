from collections.abc import Callable, Iterable
from datetime import UTC, datetime

from santa.backup.manifest import BackupManifest


def _day_key(value: datetime) -> str:
    return value.astimezone(UTC).date().isoformat()


def _week_key(value: datetime) -> str:
    iso = value.astimezone(UTC).isocalendar()
    return f"{iso.year}-{iso.week:02d}"


def _month_key(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m")


def rotation_plan(
    manifests: Iterable[BackupManifest],
    keep_daily: int,
    keep_weekly: int,
    keep_monthly: int,
) -> tuple[list[BackupManifest], list[BackupManifest]]:
    ordered = sorted(manifests, key=lambda item: (item.created_at, item.name), reverse=True)
    kept_names: set[str] = set()
    buckets: tuple[tuple[int, Callable[[datetime], str]], ...] = (
        (keep_daily, _day_key),
        (keep_weekly, _week_key),
        (keep_monthly, _month_key),
    )
    for limit, key_fn in buckets:
        if limit <= 0:
            continue
        seen: set[str] = set()
        for manifest in ordered:
            key = key_fn(manifest.created_at)
            if key in seen:
                continue
            seen.add(key)
            if len(seen) <= limit:
                kept_names.add(manifest.name)
    kept = [manifest for manifest in ordered if manifest.name in kept_names]
    removed = [manifest for manifest in ordered if manifest.name not in kept_names]
    return kept, removed
