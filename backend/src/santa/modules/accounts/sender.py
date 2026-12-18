from typing import Protocol

import httpx
import structlog

from santa.core.errors import AppError
from santa.settings import Settings

logger = structlog.get_logger("santa.accounts.sender")


class ContactSender(Protocol):
    async def send(self, contact: str, code: str) -> None: ...


class LogContactSender:
    def __init__(self) -> None:
        self._codes: dict[str, str] = {}

    async def send(self, contact: str, code: str) -> None:
        self._codes[contact] = code
        logger.info("Код подтверждения контакта", contact=contact, code=code)

    def last_code(self, contact: str) -> str | None:
        return self._codes.get(contact)


class HttpContactSender:
    def __init__(self, url: str) -> None:
        self._url = url

    async def send(self, contact: str, code: str) -> None:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(self._url, json={"contact": contact, "code": code})
                response.raise_for_status()
        except httpx.HTTPError as error:
            raise AppError("contact_sender_failed", "Не удалось отправить код подтверждения", 502) from error


def build_contact_sender(settings: Settings) -> ContactSender | None:
    if settings.env == "dev":
        return LogContactSender()
    if settings.contact_sender_url:
        return HttpContactSender(settings.contact_sender_url)
    return None
