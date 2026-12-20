import hashlib
import json
import re
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from santa.backup.errors import BackupError

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
DATA_SUFFIX = ".dump.enc"
MANIFEST_SUFFIX = ".manifest.json"


def validate_backup_name(name: str) -> str:
    if not NAME_PATTERN.match(name) or ".." in name:
        raise BackupError("validation_failed", "Некорректное имя резервной копии", 422, {"backup": name})
    return name


def backup_name(now: datetime) -> str:
    return f"santa-{now.astimezone(UTC).strftime('%Y%m%dT%H%M%SZ')}"


def data_filename(name: str) -> str:
    return f"{name}{DATA_SUFFIX}"


def manifest_filename(name: str) -> str:
    return f"{name}{MANIFEST_SUFFIX}"


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class BackupManifest(BaseModel):
    name: str = Field(description="Имя копии без расширения")
    created_at: datetime = Field(description="Время создания в UTC")
    data_file: str = Field(description="Имя файла с зашифрованным дампом")
    manifest_file: str = Field(description="Имя файла манифеста")
    encrypted_sha256: str = Field(description="SHA-256 зашифрованного файла")
    plaintext_sha256: str = Field(description="SHA-256 дампа до шифрования")
    size_bytes: int = Field(ge=0, description="Размер дампа в байтах")
    encrypted_size_bytes: int = Field(ge=0, description="Размер зашифрованного файла в байтах")
    format: Literal["pg_dump_custom"] = Field(default="pg_dump_custom", description="Формат дампа")
    encryption: Literal["fernet"] = Field(default="fernet", description="Алгоритм шифрования")
    database: str = Field(description="Имя исходной базы")

    @field_validator("name")
    @classmethod
    def check_name(cls, value: str) -> str:
        try:
            return validate_backup_name(value)
        except BackupError as error:
            raise ValueError("некорректное имя резервной копии") from error

    @field_validator("encrypted_sha256", "plaintext_sha256")
    @classmethod
    def check_sha256(cls, value: str) -> str:
        if not SHA256_PATTERN.match(value):
            raise ValueError("ожидается SHA-256 в hex")
        return value

    @field_validator("data_file", "manifest_file")
    @classmethod
    def check_file_name(cls, value: str) -> str:
        if "/" in value or "\\" in value or ".." in value:
            raise ValueError("некорректное имя файла")
        return value

    @field_validator("created_at")
    @classmethod
    def check_created_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("created_at должен содержать часовой пояс")
        return value.astimezone(UTC)

    def to_json(self) -> bytes:
        return json.dumps(self.model_dump(mode="json"), ensure_ascii=False, sort_keys=True).encode("utf-8")

    @classmethod
    def from_json(cls, raw: bytes | str) -> "BackupManifest":
        try:
            return cls.model_validate_json(raw)
        except ValueError as error:
            raise BackupError("backup_corrupted", "Манифест резервной копии повреждён", 422) from error
