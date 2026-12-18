import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from santa.core.queries import normalize_email, normalize_phone
from santa.core.schemas import MeView

NICKNAME_PATTERN = re.compile(r"^\S{2,50}$")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
PHONE_PATTERN = re.compile(r"^\+?[0-9]{10,15}$")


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


def clean_phone(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = normalize_phone(value)
    if not cleaned:
        return None
    if not PHONE_PATTERN.match(cleaned):
        raise ValueError("Некорректный телефон")
    return cleaned


def clean_contact(value: str) -> str:
    cleaned = value.strip()
    if "@" in cleaned:
        email = clean_email(cleaned)
        if email is None:
            raise ValueError("Некорректный email")
        return email
    phone = clean_phone(cleaned)
    if phone is None:
        raise ValueError("Некорректный телефон")
    return phone


class RegisterRequest(BaseModel):
    nickname: str = Field(min_length=2, max_length=50, description="Уникальный ник участника")
    email: str | None = Field(default=None, max_length=255, description="Email; нужен email или телефон")
    phone: str | None = Field(default=None, max_length=20, description="Телефон; нужен email или телефон")

    @field_validator("nickname")
    @classmethod
    def validate_nickname(cls, value: str) -> str:
        return clean_nickname(value)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str | None) -> str | None:
        return clean_email(value)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        return clean_phone(value)

    @model_validator(mode="after")
    def require_contact(self) -> "RegisterRequest":
        if self.email is None and self.phone is None:
            raise ValueError("Нужен email или телефон")
        return self


class LoginRequest(BaseModel):
    email: str | None = Field(default=None, max_length=255, description="Email участника")
    phone: str | None = Field(default=None, max_length=20, description="Телефон участника")

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str | None) -> str | None:
        return clean_email(value)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        return clean_phone(value)

    @model_validator(mode="after")
    def require_contact(self) -> "LoginRequest":
        if self.email is None and self.phone is None:
            raise ValueError("Нужен email или телефон")
        return self


class VerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contact: str = Field(max_length=255, description="Email или телефон, на который отправлен код")
    code: str = Field(pattern=r"^\d{6}$", description="Шестизначный код подтверждения")

    @field_validator("contact")
    @classmethod
    def validate_contact(cls, value: str) -> str:
        return clean_contact(value)


class CodeSentResponse(BaseModel):
    status: Literal["code_sent"] = Field(description="Код подтверждения отправлен на контакт")


class AuthResponse(BaseModel):
    user: MeView = Field(description="Профиль участника")
