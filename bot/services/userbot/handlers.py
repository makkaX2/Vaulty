from __future__ import annotations

import logging

from bot.config import Settings

logger = logging.getLogger("bot.userbot")


def register_userbot_handlers(client: "object", settings: Settings) -> None:
    from telethon import events

    archive_chat_id = getattr(settings, "archive_chat_id", None)

    @client.on(events.NewMessage(incoming=True))
    async def _on_new_message(event) -> None:
        message = event.message
        if not message.media:
            return
        ttl = getattr(getattr(message, "media", None), "ttl_seconds", None)
        if ttl is None and not getattr(message, "media_unread", False):
            return
        if archive_chat_id is None:
            return
        try:
            data = await message.download_media(file=bytes)
            await client.send_file(archive_chat_id, data, caption="🔥 userbot: одноразовое медиа")
        except Exception:
            logger.exception("userbot failed to capture media")

    logger.info("userbot handlers registered")
