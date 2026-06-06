from __future__ import annotations

from functools import lru_cache

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    bot_token: str
    owner_ids_raw: str = Field(default="", validation_alias=AliasChoices("OWNER_IDS", "owner_ids"))

    database_url: str = "sqlite+aiosqlite:///data/bot.db"

    web_enabled: bool = True
    web_static_dir: str = "web"

    use_webhook: bool = False
    webhook_base_url: str | None = None
    webhook_secret: str | None = None
    webhook_port: int = 8080
    webhook_host: str = "0.0.0.0"

    userbot_enabled: bool = False
    tg_api_id: int | None = None
    tg_api_hash: str | None = None
    userbot_session: str | None = None

    log_level: str = "INFO"

    download_dir: str = "data/downloads"

    @field_validator("tg_api_id", "webhook_base_url", "webhook_secret", "tg_api_hash", "userbot_session", mode="before")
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
        if url.startswith("postgres://"):
            return "postgresql+asyncpg://" + url[len("postgres://"):]
        if url.startswith("postgresql://"):
            return "postgresql+asyncpg://" + url[len("postgresql://"):]
        return url

    @property
    def owner_ids(self) -> list[int]:
        raw = self.owner_ids_raw.replace(";", ",")
        return [int(part) for part in raw.split(",") if part.strip()]

    @property
    def sqlite_path(self) -> str | None:
        marker = "sqlite+aiosqlite:///"
        if self.database_url.startswith(marker):
            return self.database_url[len(marker):]
        return None

    @property
    def main_webhook_path(self) -> str:
        return f"/webhook/{self.bot_token}"

    def webhook_url_for(self, token: str) -> str:
        base = (self.webhook_base_url or "").rstrip("/")
        return f"{base}/webhook/{token}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
