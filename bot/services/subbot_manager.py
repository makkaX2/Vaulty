from __future__ import annotations

import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.webhook.aiohttp_server import TokenBasedRequestHandler
from aiohttp import web
from sqlalchemy.ext.asyncio import async_sessionmaker

from bot.config import Settings
from bot.db import repo
from bot.db.base import AsyncSession

logger = logging.getLogger("bot.subbots")

SUBBOT_PATH = "/webhook/{bot_token}"


def _default_props() -> DefaultBotProperties:
    return DefaultBotProperties(parse_mode=ParseMode.HTML)


def register_subbot_handler(dp: Dispatcher, app: web.Application) -> None:
    TokenBasedRequestHandler(
        dispatcher=dp,
        bot_settings={"default": _default_props()},
    ).register(app, path=SUBBOT_PATH)


async def _set_webhook(bot: Bot, settings: Settings) -> None:
    url = settings.webhook_url_for(bot.token)
    await bot.set_webhook(
        url=url,
        secret_token=settings.webhook_secret,
        drop_pending_updates=False,
        allowed_updates=[
            "message",
            "edited_message",
            "callback_query",
            "business_connection",
            "business_message",
            "edited_business_message",
            "deleted_business_messages",
        ],
    )


async def restore_sub_bots(settings: Settings, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
    async with sessionmaker() as session:
        sub_bots = await repo.list_enabled_sub_bots(session)
    for sub in sub_bots:
        bot = Bot(token=sub.token, default=_default_props())
        try:
            await _set_webhook(bot, settings)
            logger.info("restored webhook for sub-bot @%s (%s)", sub.username, sub.bot_id)
        except Exception:
            logger.exception("failed to restore sub-bot %s", sub.bot_id)
        finally:
            await bot.session.close()


async def register_managed_bot(
    token: str,
    bot_id: int,
    username: str | None,
    owner_id: int,
    settings: Settings,
    session: AsyncSession,
) -> None:
    await repo.add_sub_bot(session, bot_id=bot_id, token=token, username=username, owner_id=owner_id)
    if not settings.use_webhook or not settings.webhook_base_url:
        logger.warning("managed bot %s stored, webhook will be set when webhook mode is on", bot_id)
        return
    bot = Bot(token=token, default=_default_props())
    try:
        await _set_webhook(bot, settings)
        logger.info("managed bot @%s (%s) webhook set", username, bot_id)
    finally:
        await bot.session.close()


async def add_sub_bot(
    token: str,
    owner_id: int,
    settings: Settings,
    session: AsyncSession,
) -> tuple[bool, str]:
    if not settings.use_webhook or not settings.webhook_base_url:
        return False, "Суб-боты доступны только в webhook-режиме (USE_WEBHOOK=true, WEBHOOK_BASE_URL)."
    bot = Bot(token=token, default=_default_props())
    try:
        me = await bot.get_me()
        await _set_webhook(bot, settings)
        await repo.add_sub_bot(session, bot_id=me.id, token=token, username=me.username, owner_id=owner_id)
        return True, f"Суб-бот @{me.username} подключён."
    except Exception as exc:
        logger.exception("failed to add sub-bot")
        return False, f"Не удалось подключить суб-бота: {exc}"
    finally:
        await bot.session.close()


async def remove_sub_bot(bot_id: int, session: AsyncSession) -> tuple[bool, str]:
    sub = await repo.remove_sub_bot(session, bot_id)
    if sub is None:
        return False, "Суб-бот не найден."
    bot = Bot(token=sub.token, default=_default_props())
    try:
        await bot.delete_webhook(drop_pending_updates=False)
    except Exception:
        logger.exception("failed to delete webhook for sub-bot %s", bot_id)
    finally:
        await bot.session.close()
    return True, f"Суб-бот {bot_id} отключён."
