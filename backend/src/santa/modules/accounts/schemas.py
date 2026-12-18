import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

from santa.core.queries import normalize_email
from santa.core.schemas import MeView

NICKNAME_PATTERN = re.compile(r"^\S{2,50}$")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


def clean_nickname(value: str) -> str:
    cleaned = value.strip()
    if not NICKNAME_PATTERN.match(cleaned):
        raise ValueError("Ник — от 2 до 50 символов без пробелов")
    return cleaned


def clean_email(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = normalize_email(value)
    if not cleaned:
        return None
    if not EMAIL_PATTERN.match(cleaned):
        raise ValueError("Некорректный email")
    return cleaned


def clean_password(value: str) -> str:
    if len(value) < 8:
        raise ValueError("Пароль — не короче 8 символов")
    return value


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nickname: str = Field(min_length=2, max_length=50, description="Уникальный ник участника на сайте")
    email: str = Field(max_length=255, description="Email участника")
    password: str = Field(min_length=8, max_length=255, description="Пароль, не короче 8 символов")

    @field_validator("nickname")
    @classmethod
    def validate_nickname(cls, value: str) -> str:
        return clean_nickname(value)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = clean_email(value)
        if cleaned is None:
            raise ValueError("Некорректный email")
        return cleaned


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(max_length=255, description="Email участника")
    password: str = Field(min_length=1, max_length=255, description="Пароль участника")

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = clean_email(value)
        if cleaned is None:
            raise ValueError("Некорректный email")
        return cleaned


class AuthResponse(BaseModel):
    user: MeView = Field(description="Профиль участника")
