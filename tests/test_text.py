from __future__ import annotations

from datetime import datetime, timezone

from aiogram.enums import ChatType
from aiogram.types import Chat, Message, User

from bot.services.capture import _build_caption
from bot.utils.text import safe_limited


def test_safe_limited_never_splits_an_html_entity() -> None:
    escaped = safe_limited("<&" * 100, 24)

    assert len(escaped) <= 24
    assert not escaped.endswith(("&", "&l", "&lt", "&a", "&am", "&amp"))


def test_media_caption_stays_within_telegram_limit_and_closes_markup() -> None:
    message = Message(
        message_id=1,
        date=datetime.now(timezone.utc),
        chat=Chat(id=10, type=ChatType.PRIVATE),
        from_user=User(id=20, is_bot=False, first_name="<" * 128),
        caption="<&" * 1000,
    )

    caption = _build_caption(message, "photo", "incoming", view_once=True)

    assert len(caption) <= 1024
    assert caption.endswith("</blockquote>")
