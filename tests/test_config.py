from __future__ import annotations

import pytest
from pydantic import ValidationError

from bot.config import Settings

BOT_TOKEN = "not-a-real-token"


def make_settings(**values: object) -> Settings:
    return Settings(BOT_TOKEN=BOT_TOKEN, _env_file=None, **values)


def test_secrets_are_hidden_and_polling_defaults_to_sqlite() -> None:
    settings = make_settings()

    assert BOT_TOKEN not in repr(settings)
    assert settings.bot_token_value == BOT_TOKEN
    assert settings.database_url == "sqlite+aiosqlite:///data/bot.db"


def test_postgres_urls_are_normalized_for_asyncpg() -> None:
    source_url = "postgresql://user:pass@db.example/vaulty"  # pragma: allowlist secret
    expected_url = "postgresql+asyncpg://user:pass@db.example/vaulty"  # pragma: allowlist secret
    settings = make_settings(DATABASE_URL=source_url)

    assert settings.database_url == expected_url


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"USE_WEBHOOK": True}, "WEBHOOK_BASE_URL"),
        (
            {"USE_WEBHOOK": True, "WEBHOOK_BASE_URL": "http://example.com"},
            "public HTTPS URL",
        ),
        (
            {"USE_WEBHOOK": True, "WEBHOOK_BASE_URL": "https://example.com"},
            "WEBHOOK_SECRET",
        ),
        (
            {
                "USE_WEBHOOK": True,
                "WEBHOOK_BASE_URL": "https://user:pass@example.com",  # pragma: allowlist secret
                "WEBHOOK_SECRET": "",
            },
            "must not contain credentials",
        ),
    ],
)
def test_webhook_configuration_is_fail_closed(values: dict[str, object], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        make_settings(**values)


def test_webhook_urls_never_contain_bot_tokens() -> None:
    settings = make_settings(
        USE_WEBHOOK=True,
        WEBHOOK_BASE_URL="https://bot.example.com/base/",
        WEBHOOK_SECRET="valid_secret-123",  # pragma: allowlist secret
    )

    assert settings.main_webhook_url == "https://bot.example.com/base/webhook/main"
    assert settings.subbot_webhook_url(987654321) == ("https://bot.example.com/base/webhook/subbot/987654321")
    assert BOT_TOKEN not in settings.main_webhook_url
