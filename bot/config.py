from __future__ import annotations

from functools import lru_cache
from urllib.parse import urlparse

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    bot_token: SecretStr = Field(min_length=1)

    database_url: str = Field(default="sqlite+aiosqlite:///data/bot.db", repr=False)

    use_webhook: bool = False
    webhook_base_url: str | None = None
    webhook_secret: SecretStr | None = None
    webhook_port: int = Field(default=8080, ge=1, le=65535)
    webhook_host: str = "0.0.0.0"

    log_level: str = "INFO"

    @field_validator("webhook_base_url", "webhook_secret", mode="before")
    @classmethod
    def _empty_to_none(cls, value: object) -> object:
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        url = value.strip()
        if not url:
            raise ValueError("DATABASE_URL must not be empty")
        if url.startswith("postgres://"):
            return "postgresql+asyncpg://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            return "postgresql+asyncpg://" + url[len("postgresql://") :]
        return url

    @field_validator("log_level")
    @classmethod
    def _normalize_log_level(cls, value: str) -> str:
        level = value.strip().upper()
        allowed = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}
        if level not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of: {', '.join(sorted(allowed))}")
        return level

    @model_validator(mode="after")
    def _validate_webhook(self) -> Settings:
        if not self.use_webhook:
            return self
        if not self.webhook_base_url:
            raise ValueError("WEBHOOK_BASE_URL is required when USE_WEBHOOK=true")
        parsed = urlparse(self.webhook_base_url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("WEBHOOK_BASE_URL must be a public HTTPS URL")
        if parsed.username or parsed.password:
            raise ValueError("WEBHOOK_BASE_URL must not contain credentials")
        if parsed.params or parsed.query or parsed.fragment:
            raise ValueError("WEBHOOK_BASE_URL must not contain params, a query, or a fragment")
        secret = self.webhook_secret_value
        if not secret:
            raise ValueError("WEBHOOK_SECRET is required when USE_WEBHOOK=true")
        if not (1 <= len(secret) <= 256) or not all(
            char.isascii() and (char.isalnum() or char in "_-") for char in secret
        ):
            raise ValueError(
                "WEBHOOK_SECRET must contain 1-256 ASCII letters, digits, underscores, or hyphens"
            )
        return self

    @property
    def bot_token_value(self) -> str:
        return self.bot_token.get_secret_value()

    @property
    def webhook_secret_value(self) -> str | None:
        return self.webhook_secret.get_secret_value() if self.webhook_secret else None

    @property
    def main_webhook_path(self) -> str:
        return "/webhook/main"

    @property
    def main_webhook_url(self) -> str:
        base = (self.webhook_base_url or "").rstrip("/")
        return f"{base}{self.main_webhook_path}"

    def subbot_webhook_url(self, bot_id: int) -> str:
        base = (self.webhook_base_url or "").rstrip("/")
        return f"{base}/webhook/subbot/{bot_id}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
