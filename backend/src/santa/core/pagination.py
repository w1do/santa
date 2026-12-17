from santa.core.errors import AppError


def parse_cursor(cursor: str | None) -> int | None:
    if cursor is None or cursor == "":
        return None
    if not cursor.isdigit():
        raise AppError("validation_failed", "Некорректный курсор", 422)
    return int(cursor)
