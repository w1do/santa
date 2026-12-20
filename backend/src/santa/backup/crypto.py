import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr


class BackupCipher:
    def __init__(self, key: str | SecretStr | None) -> None:
        raw = key.get_secret_value() if isinstance(key, SecretStr) else (key or "")
        raw = raw.strip()
        if not raw:
            raise ValueError("SANTA_BACKUP_KEY не задан")
        derived = base64.urlsafe_b64encode(hashlib.sha256(raw.encode("utf-8")).digest())
        self._fernet = Fernet(derived)

    def encrypt(self, data: bytes) -> bytes:
        return self._fernet.encrypt(data)

    def decrypt(self, data: bytes) -> bytes:
        try:
            return self._fernet.decrypt(data)
        except (InvalidToken, ValueError, TypeError) as error:
            raise ValueError("Не удалось расшифровать резервную копию") from error
