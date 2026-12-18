from functools import lru_cache
from typing import Annotated, Any

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_DEV_JWT_FALLBACK = "dev_only_insecure_secret_change_before_production_32b"


class Settings(BaseSettings):
    """Centralized environment-driven application settings."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = Field(default="EVENTRA")
    app_env: str = Field(default="development")
    log_level: str = Field(default="INFO")
    api_prefix: str = Field(default="/api")

    database_url: str = Field(
        default="postgresql+psycopg://eventra:eventra_dev_password_change_me@localhost:5432/eventra_db"
    )
    db_pool_size: int = Field(default=5, ge=1)
    db_max_overflow: int = Field(default=10, ge=0)

    jwt_secret_key: str = Field(default=_DEV_JWT_FALLBACK)
    jwt_algorithm: str = Field(default="HS256")
    access_token_expire_minutes: int = Field(default=15, ge=1)
    refresh_token_expire_days: int = Field(default=7, ge=1)
    refresh_cookie_name: str = Field(default="eventra_refresh_token")
    cookie_secure: bool | None = Field(default=None)
    cookie_domain: str | None = Field(default=None)

    auth_rate_limit_requests: int = Field(default=20, ge=1)
    auth_rate_limit_window_seconds: int = Field(default=60, ge=1)

    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ]
    )

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, value: Any) -> str:
        raw = str(value).strip()
        if raw.startswith("postgres://"):
            return f"postgresql+psycopg://{raw[len('postgres://') :]}"
        if raw.startswith("postgresql://"):
            return f"postgresql+psycopg://{raw[len('postgresql://') :]}"
        return raw

    @staticmethod
    def _parse_str_list(value: Any) -> list[str]:
        if isinstance(value, str):
            trimmed = value.strip()
            if not trimmed:
                return []
            if trimmed.startswith("["):
                import json

                parsed = json.loads(trimmed)
                if isinstance(parsed, list):
                    return [str(item).strip() for item in parsed if str(item).strip()]
            return [item.strip() for item in trimmed.split(",") if item.strip()]
        if isinstance(value, (list, tuple, set)):
            return [str(item).strip() for item in value if str(item).strip()]
        return list(value)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: Any) -> list[str]:
        return cls._parse_str_list(value)

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> "Settings":
        if self.app_env.lower() == "production":
            if (
                self.jwt_secret_key == _DEV_JWT_FALLBACK
                or "change_me" in self.jwt_secret_key.lower()
                or "replace_with" in self.jwt_secret_key.lower()
                or len(self.jwt_secret_key.encode("utf-8")) < 32
            ):
                raise ValueError(
                    "JWT_SECRET_KEY must be set to a strong >=32-byte secret in production."
                )
            if "*" in self.cors_origins:
                raise ValueError(
                    "CORS_ORIGINS must explicitly list trusted origins and "
                    "never use '*' in production."
                )
        return self

    @property
    def is_cookie_secure(self) -> bool:
        """Use Secure cookies in production unless explicitly overridden."""
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.app_env.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
