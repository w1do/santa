import ipaddress
import re
from typing import Annotated, Any, Literal, Self

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy.engine import make_url

from santa.core.scopes import ALL_SCOPES, normalize_scopes, parse_token_entries
from santa.modules import AVAILABLE_MODULES

SCHEDULE_PATTERN = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


class BackupSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SANTA_BACKUP_", env_file=".env", extra="ignore")

    enabled: bool = Field(default=False, description="Включить резервное копирование и проверку ключа в prod")
    dir: str = Field(default="backups", description="Каталог локального тома для копий")
    key: SecretStr | None = Field(default=None, description="Ключ шифрования копий")
    keep_daily: int = Field(default=7, ge=1, description="Сколько последних дней хранить")
    keep_weekly: int = Field(default=4, ge=1, description="Сколько последних недель хранить")
    keep_monthly: int = Field(default=12, ge=1, description="Сколько последних месяцев хранить")
    schedule: str = Field(default="03:30", description="Время ежедневной копии в UTC, HH:MM")
    s3_endpoint: str | None = Field(default=None, description="S3-совместимый endpoint")
    s3_bucket: str | None = Field(default=None, description="S3 bucket")
    s3_access_key: SecretStr | None = Field(default=None, description="S3 access key")
    s3_secret_key: SecretStr | None = Field(default=None, description="S3 secret key")
    s3_region: str = Field(default="us-east-1", description="S3 region")

    @field_validator("s3_endpoint", "s3_bucket", mode="before")
    @classmethod
    def clean_optional_text(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value

    @field_validator("key", "s3_access_key", "s3_secret_key", mode="before")
    @classmethod
    def clean_optional_secret(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("schedule")
    @classmethod
    def check_schedule(cls, value: str) -> str:
        cleaned = value.strip()
        if not SCHEDULE_PATTERN.match(cleaned):
            raise ValueError("SANTA_BACKUP_SCHEDULE: ожидается время UTC в формате HH:MM")
        return cleaned

    @model_validator(mode="after")
    def check_s3_configuration(self) -> Self:
        fields = (self.s3_endpoint, self.s3_bucket, self.s3_access_key, self.s3_secret_key)
        if any(item is not None for item in fields):
            if any(item is None for item in fields):
                raise ValueError(
                    "SANTA_BACKUP_S3_*: задайте SANTA_BACKUP_S3_ENDPOINT, SANTA_BACKUP_S3_BUCKET, "
                    "SANTA_BACKUP_S3_ACCESS_KEY и SANTA_BACKUP_S3_SECRET_KEY одновременно"
                )
        return self


def is_weak_backup_key(value: str) -> bool:
    cleaned = value.strip()
    if len(cleaned) < 32:
        return True
    lowered = cleaned.lower()
    if "change-me" in lowered or "changeme" in lowered or "santa" in lowered:
        return True
    return len(set(cleaned)) < 10


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SANTA_", env_file=".env", extra="ignore")

    env: Literal["dev", "prod"] = Field(default="prod", description="Окружение: dev или prod")
    database_url: str = Field(
        default="postgresql+asyncpg://santa:santa@localhost:5440/santa",
        description="Строка подключения SQLAlchemy async",
    )
    database_echo: bool = Field(default=False, description="Печатать SQL-запросы в лог")
    mcp_token: SecretStr | None = Field(
        default=None,
        min_length=16,
        description="Bearer-токен доступа к MCP-серверу с полными правами",
    )
    mcp_token_previous: SecretStr | None = Field(
        default=None,
        min_length=16,
        description="Предыдущий MCP-токен на время ротации",
    )
    mcp_tokens: Annotated[list[str], NoDecode] = Field(
        default_factory=list,
        description="MCP-токены со scope в формате токен:scope[,..] через точку с запятой",
    )
    mcp_scopes: Annotated[list[str], NoDecode] = Field(
        default_factory=list,
        description="Разрешённые MCP scopes через запятую; пусто — все, в prod список обязателен",
    )
    enabled_modules: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: list(AVAILABLE_MODULES),
        description="Модули, которые включаются при старте",
    )
    admin_contacts: Annotated[list[str], NoDecode] = Field(
        default_factory=list,
        description="Контакты администраторов через запятую; пользователи с ними получают роль Admin",
    )
    demo_admin_contact: str | None = Field(
        default=None,
        description="Контакт администратора для dev-демо и сида; задаётся явно",
    )
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3300"],
        description="Домены фронтенда для CORS",
    )
    mcp_allowed_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=list,
        description="Домены MCP для проверки Host; пусто — проверка выключена",
    )
    trusted_proxies: Annotated[list[str], NoDecode] = Field(
        default_factory=list,
        description="Адреса и сети доверенных прокси через запятую; пусто — X-Forwarded-For не доверяется",
    )
    redis_url: str | None = Field(
        default=None,
        description="URL Redis для общего rate limiter; пусто — лимитер в памяти процесса (только dev)",
    )
    docs_enabled: bool = Field(
        default=False,
        description="Открывать /docs, /redoc и /openapi.json; в prod запрещено",
    )
    session_ttl_days: int = Field(default=30, ge=1, description="Срок жизни сессии в днях")
    cookie_secure: bool = Field(default=False, description="Ставить cookie с флагом Secure")
    hsts: bool = Field(default=False, description="Отдавать Strict-Transport-Security, включать при работе за HTTPS")
    rate_limit_auth_per_minute: int = Field(
        default=30, ge=1, description="Лимит запросов входа и регистрации с адреса в минуту"
    )
    rate_limit_donations_per_hour: int = Field(default=10, ge=1, description="Лимит создания донатов с аккаунта в час")
    rate_limit_public_per_minute: int = Field(
        default=120, ge=1, description="Лимит публичных ручек /feed, /stats, /leaderboard с адреса в минуту"
    )
    rate_limit_mcp_per_minute: int = Field(default=120, ge=1, description="Лимит MCP-вызовов с токена в минуту")
    max_body_bytes: int = Field(default=65536, ge=1, description="Максимальный размер тела HTTP-запроса в байтах")
    ws_max_message_bytes: int = Field(default=4096, ge=1, description="Максимальный размер входящего WS-сообщения")
    ws_max_total_connections: int = Field(default=1000, ge=1, description="Максимум одновременных WebSocket-соединений")
    ws_max_connections_per_ip: int = Field(
        default=10, ge=1, description="Максимум одновременных WebSocket-соединений с одного адреса"
    )
    ws_max_connections: int | None = Field(default=None, ge=1, description="Синоним SANTA_WS_MAX_TOTAL_CONNECTIONS")
    ws_max_per_ip: int | None = Field(default=None, ge=1, description="Синоним SANTA_WS_MAX_CONNECTIONS_PER_IP")
    auth_cleanup_interval_seconds: float = Field(
        default=3600.0, ge=0, description="Период фоновой чистки истёкших сессий"
    )
    cms_api: str | None = Field(
        default=None,
        validation_alias=AliasChoices("CMS_API", "SANTA_CMS_API"),
        description="Базовый адрес headless CMS API",
    )
    cms_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("CMS_ID", "SANTA_CMS_ID"),
        description="Идентификатор проекта в CMS",
    )
    cms_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("CMS_API_KEY", "SANTA_CMS_API_KEY"),
        description="Ключ проекта CMS для заголовка X-Api-Key",
    )
    cms_token_key: SecretStr | None = Field(
        default=None,
        description="Ключ Fernet для шифрования токена посетителя CMS в auth_sessions",
    )
    cms_fake: bool = Field(
        default=False,
        description="Встроенная fake CMS для dev/e2e; в prod запрещена",
    )
    cms_session_cache_seconds: float = Field(
        default=30.0,
        ge=0,
        description="TTL in-memory кэша проверки сессии CMS в секундах; 0 — выключен",
    )
    cms_timeout_seconds: float = Field(default=5.0, gt=0, description="Таймаут запроса к CMS в секундах")
    cms_retry_attempts: int = Field(default=4, ge=1, description="Попыток запроса к CMS при 429, 5xx и сбоях сети")
    cms_retry_base_seconds: float = Field(
        default=0.2, ge=0, description="Базовая пауза экспоненциального backoff к CMS"
    )
    cms_retry_max_seconds: float = Field(default=3.0, ge=0, description="Максимальная пауза backoff к CMS")
    payment_ttl_seconds: int = Field(
        default=86400, ge=1, description="Через сколько секунд pending-платёж считать истёкшим"
    )
    payment_return_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("SANTA_PAYMENT_RETURN_URL", "PAYMENT_RETURN_URL"),
        description="URL возврата посетителя после оплаты на сайте проекта",
    )
    background_enabled: bool = Field(default=True, description="Запускать фоновую фиксацию и розыгрыш")
    background_interval_seconds: float = Field(
        default=15.0, ge=0.1, description="Как часто фоновая задача проверяет даты"
    )
    log_level: str = Field(default="INFO", description="Уровень JSON-логов")
    backup: BackupSettings = Field(default_factory=BackupSettings, description="Резервное копирование")

    @model_validator(mode="before")
    @classmethod
    def apply_env_defaults(cls, values: Any) -> Any:
        if not isinstance(values, dict):
            return values
        data = dict(values)
        is_prod = data.get("env", "prod") == "prod"
        data.setdefault("cookie_secure", is_prod)
        data.setdefault("hsts", is_prod)
        if not is_prod:
            data.setdefault("payment_return_url", "http://localhost:3300/")
        return data

    @field_validator(
        "enabled_modules",
        "admin_contacts",
        "cors_origins",
        "mcp_allowed_hosts",
        "trusted_proxies",
        mode="before",
    )
    @classmethod
    def split_comma_separated(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("mcp_scopes", mode="before")
    @classmethod
    def parse_mcp_scopes(cls, value: object) -> object:
        if value is None:
            return []
        items = value.split(",") if isinstance(value, str) else value
        if not isinstance(items, (list, tuple, set, frozenset)):
            return value
        return sorted(normalize_scopes([str(item) for item in items]))

    @field_validator("mcp_tokens", mode="before")
    @classmethod
    def parse_mcp_tokens(cls, value: object) -> object:
        if value is None:
            return []
        raw = [value] if isinstance(value, str) else value
        if not isinstance(raw, (list, tuple)):
            return value
        parsed = parse_token_entries([str(item) for item in raw])
        return [f"{token}:{','.join(sorted(scopes))}" for token, scopes in parsed.items()]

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

    @field_validator("trusted_proxies")
    @classmethod
    def check_trusted_proxies(cls, value: list[str]) -> list[str]:
        invalid: list[str] = []
        for item in value:
            try:
                ipaddress.ip_network(item, strict=False)
            except ValueError:
                invalid.append(item)
        if invalid:
            raise ValueError(f"некорректные адреса доверенных прокси: {', '.join(invalid)}")
        return value

    @field_validator("cms_api", "cms_id", "payment_return_url", mode="before")
    @classmethod
    def clean_optional_text(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value

    @field_validator("redis_url", mode="before")
    @classmethod
    def clean_redis_url(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value

    @model_validator(mode="after")
    def check_prod_configuration(self) -> Self:
        if self.mcp_token is None and not self.mcp_tokens:
            raise ValueError("нужен SANTA_MCP_TOKEN или SANTA_MCP_TOKENS")
        if self.env != "prod":
            if not self.payment_return_url:
                self.payment_return_url = "http://localhost:3300/donate/return"
            return self
        unsafe: list[str] = []
        if not self.cookie_secure:
            unsafe.append("SANTA_COOKIE_SECURE=true")
        if not self.hsts:
            unsafe.append("SANTA_HSTS=true")
        if not self.cors_origins:
            unsafe.append("SANTA_CORS_ORIGINS")
        if not self.trusted_proxies:
            unsafe.append("SANTA_TRUSTED_PROXIES")
        if not self.mcp_allowed_hosts:
            unsafe.append("SANTA_MCP_ALLOWED_HOSTS")
        if not self.mcp_scopes:
            unsafe.append("SANTA_MCP_SCOPES")
        if not self.redis_url:
            unsafe.append("SANTA_REDIS_URL")
        if not self.cms_api:
            unsafe.append("CMS_API")
        if not self.cms_id:
            unsafe.append("CMS_ID")
        if self.cms_api_key is None or not self.cms_api_key.get_secret_value():
            unsafe.append("CMS_API_KEY")
        if self.cms_token_key is None or not self.cms_token_key.get_secret_value():
            unsafe.append("SANTA_CMS_TOKEN_KEY")
        if not self.payment_return_url:
            unsafe.append("SANTA_PAYMENT_RETURN_URL")
        if self.cms_fake:
            unsafe.append("SANTA_CMS_FAKE=false")
        if self.docs_enabled:
            unsafe.append("SANTA_DOCS_ENABLED=false")
        if _database_password(self.database_url) in (None, "", "santa"):
            unsafe.append("пароль в SANTA_DATABASE_URL")
        if self.backup.enabled:
            key = self.backup.key.get_secret_value() if self.backup.key is not None else ""
            if is_weak_backup_key(key):
                unsafe.append("SANTA_BACKUP_KEY (не короче 32 случайных символов)")
        if unsafe:
            raise ValueError("небезопасная prod-конфигурация: " + ", ".join(unsafe))
        return self

    @property
    def ws_total_connections(self) -> int:
        return self.ws_max_connections if self.ws_max_connections is not None else self.ws_max_total_connections

    @property
    def ws_connections_per_ip(self) -> int:
        return self.ws_max_per_ip if self.ws_max_per_ip is not None else self.ws_max_connections_per_ip

    def mcp_credentials(self) -> list[tuple[str, frozenset[str]]]:
        combined: dict[str, frozenset[str]] = {}
        raw_tokens = [self.mcp_tokens] if isinstance(self.mcp_tokens, str) else list(self.mcp_tokens)
        for token, scopes in parse_token_entries(raw_tokens).items():
            combined[token] = scopes
        for secret in (self.mcp_token, self.mcp_token_previous):
            if secret is not None:
                value = secret.get_secret_value() if isinstance(secret, SecretStr) else str(secret)
                combined[value] = ALL_SCOPES
        raw_scopes = self.mcp_scopes.split(",") if isinstance(self.mcp_scopes, str) else list(self.mcp_scopes)
        allowed = normalize_scopes(raw_scopes) if raw_scopes else ALL_SCOPES
        return [(token, scopes & allowed) for token, scopes in combined.items()]


def _database_password(database_url: str) -> str | None:
    try:
        password = make_url(database_url).password
    except Exception:
        return None
    return str(password) if password is not None else None
