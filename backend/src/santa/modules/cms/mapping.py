from santa.core.errors import AppError
from santa.modules.cms.client import (
    CmsError,
    CmsRateLimitedError,
    CmsUnauthorizedError,
    CmsUnavailableError,
    CmsValidationError,
)


def to_app_error(error: CmsError, *, auth_action: str | None = None) -> AppError:
    if isinstance(error, CmsRateLimitedError):
        if auth_action is not None:
            return AppError("too_many_attempts", "Слишком много попыток входа", 429)
        return AppError("cms_rate_limited", "CMS временно ограничила запросы", 429)
    if auth_action == "login" and isinstance(error, (CmsUnauthorizedError, CmsValidationError)):
        return AppError("invalid_credentials", "Неверный email или пароль", 401)
    if auth_action == "register" and isinstance(error, CmsValidationError):
        details = str(error.details).lower() if error.details is not None else ""
        if "email" in details:
            return AppError("email_taken", "Email уже зарегистрирован", 409)
        return AppError("validation_failed", "CMS отклонила данные регистрации", 422, {"details": error.details})
    if isinstance(error, CmsValidationError):
        return AppError("validation_failed", "CMS отклонила данные запроса", 422, {"details": error.details})
    if isinstance(error, CmsUnauthorizedError):
        if auth_action is not None:
            return AppError("unauthorized", "Требуется вход", 401)
        return AppError("cms_unauthorized", "Сессия CMS недействительна", 401)
    if isinstance(error, CmsUnavailableError):
        return AppError("cms_unavailable", "Сервис авторизации временно недоступен", 503)
    return AppError("cms_error", "Ошибка headless CMS", 502)
