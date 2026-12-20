from santa.core.errors import AppError


class BackupError(AppError):
    pass


def backup_not_found(name: str) -> BackupError:
    return BackupError("not_found", f"Резервная копия {name} не найдена", 404, {"backup": name})


def backup_failed(message: str, details: dict[str, object] | None = None) -> BackupError:
    return BackupError("backup_failed", message, 500, details)
