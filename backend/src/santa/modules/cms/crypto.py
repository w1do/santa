import base64
import hashlib
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr

from santa.settings import Settings


class CmsTokenCipher:
    def __init__(self, secret: str | SecretStr | None) -> None:
        raw = secret.get_secret_value() if isinstance(secret, SecretStr) else (secret or "")
        raw = raw.strip()
        if not raw:
            raise ValueError("Пустой ключ шифрования токена CMS")
        try:
            self._fernet = Fernet(raw.encode("utf-8"))
        except (ValueError, TypeError):
            derived = base64.urlsafe_b64encode(hashlib.sha256(raw.encode("utf-8")).digest())
            self._fernet = Fernet(derived)

    def encrypt(self, token: str) -> str:
        return self._fernet.encrypt(token.encode("utf-8")).decode("utf-8")

    def decrypt(self, encrypted: str) -> str:
        try:
            return self._fernet.decrypt(encrypted.encode("utf-8")).decode("utf-8")
        except (InvalidToken, ValueError, TypeError) as error:
            raise ValueError("Не удалось расшифровать токен CMS") from error


def build_token_cipher(settings: Settings) -> CmsTokenCipher:
    if settings.cms_token_key is not None and settings.cms_token_key.get_secret_value().strip():
        return CmsTokenCipher(settings.cms_token_key)
    if settings.mcp_token is not None:
        return CmsTokenCipher(settings.mcp_token)
    credentials: Any = settings.mcp_credentials()
    if credentials:
        return CmsTokenCipher(str(credentials[0][0]))
    return CmsTokenCipher("santa-dev-cms-token-key")
