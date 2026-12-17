from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from santa.modules import AVAILABLE_MODULES


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SANTA_", env_file=".env", extra="ignore")

    database_url: str = Field(
        default="postgresql+asyncpg://santa:santa@localhost:5440/santa",
        description="Строка подключения SQLAlchemy async",
    )
    database_echo: bool = Field(default=False, description="Печатать SQL-запросы в лог")
    mcp_token: SecretStr = Field(min_length=16, description="Bearer-токен доступа к MCP-серверу")
    enabled_modules: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: list(AVAILABLE_MODULES),
        description="Модули, которые включаются при старте",
    )
    admin_contacts: Annotated[list[str], NoDecode] = Field(
        default_factory=list,
        description="Контакты администраторов через запятую; пользователи с ними получают роль Admin",
    )
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3300"],
        description="Домены фронтенда для CORS",
    )
    mcp_allowed_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=list,
        description="Домены MCP для проверки Host; пусто — проверка выключена",
    )
    session_ttl_days: int = Field(default=30, ge=1, description="Срок жизни сессии в днях")
    cookie_secure: bool = Field(default=False, description="Ставить cookie с флагом Secure")
    hsts: bool = Field(default=False, description="Отдавать Strict-Transport-Security, включать при работе за HTTPS")
    rate_limit_auth_per_minute: int = Field(
        default=30, ge=1, description="Лимит запросов входа и регистрации с адреса в минуту"
    )
    rate_limit_donations_per_hour: int = Field(default=10, ge=1, description="Лимит создания донатов с аккаунта в час")
    background_enabled: bool = Field(default=True, description="Запускать фоновую фиксацию и розыгрыш")
    background_interval_seconds: float = Field(
        default=15.0, ge=0.1, description="Как часто фоновая задача проверяет даты"
    )
    log_level: str = Field(default="INFO", description="Уровень JSON-логов")

    @field_validator("enabled_modules", "admin_contacts", "cors_origins", "mcp_allowed_hosts", mode="before")
    @classmethod
    def split_comma_separated(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("enabled_modules")
    @classmethod
    def check_enabled_modules(cls, value: list[str]) -> list[str]:
        unknown = [name for name in value if name not in AVAILABLE_MODULES]
        if unknown:
            raise ValueError(f"неизвестные модули: {', '.join(unknown)}")
        return value

    @field_validator("cors_origins")
    @classmethod
    def check_cors_origins(cls, value: list[str]) -> list[str]:
        if "*" in value:
            raise ValueError("CORS не может разрешать все домены")
        return value
