from __future__ import annotations

import logging

from bot.config import Settings

logger = logging.getLogger("bot.userbot")


async def start_userbot(settings: Settings) -> "object | None":
    if not settings.userbot_enabled:
        return None
    if not (settings.tg_api_id and settings.tg_api_hash and settings.userbot_session):
        logger.warning("userbot enabled but TG_API_ID/TG_API_HASH/USERBOT_SESSION missing")
        return None

    from telethon import TelegramClient
    from telethon.sessions import StringSession

    from bot.services.userbot.handlers import register_userbot_handlers

    client = TelegramClient(
        StringSession(settings.userbot_session),
        settings.tg_api_id,
        settings.tg_api_hash,
    )
    await client.start()
    register_userbot_handlers(client, settings)
    logger.info("userbot started")
    return client
