import math
from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = structlog.get_logger("santa.errors")


class AppError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details


def error_payload(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details}}


NOT_FOUND_CODE = "not_found"
VALIDATION_CODE = "validation_failed"
INTERNAL_CODE = "internal"


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        headers: dict[str, str] = {}
        if exc.code == "rate_limited" and exc.details:
            window_seconds = exc.details.get("window_seconds")
            if isinstance(window_seconds, (int, float)):
                headers["Retry-After"] = str(max(1, math.ceil(window_seconds)))
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(exc.code, exc.message, exc.details),
            headers=headers or None,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {"loc": list(error.get("loc", ())), "msg": error.get("msg", ""), "type": error.get("type", "")}
            for error in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=error_payload(VALIDATION_CODE, "Некорректные данные запроса", {"errors": errors}),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 404:
            code = NOT_FOUND_CODE
        elif exc.status_code == 401:
            code = "unauthorized"
        elif exc.status_code == 403:
            code = "forbidden"
        elif exc.status_code < 500:
            code = VALIDATION_CODE
        else:
            code = INTERNAL_CODE
        details = {"status": exc.status_code} if exc.status_code != 404 else None
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(code, str(exc.detail), details),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Необработанная ошибка", error_type=type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content=error_payload(INTERNAL_CODE, "Внутренняя ошибка сервиса", None),
        )
