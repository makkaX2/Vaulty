from __future__ import annotations

import logging
import secrets

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.webhook.aiohttp_server import BaseRequestHandler
from aiohttp import web
from sqlalchemy.ext.asyncio import async_sessionmaker

from bot.config import Settings
from bot.db import repo
from bot.db.base import AsyncSession

logger = logging.getLogger("bot.subbots")

SUBBOT_PATH = "/webhook/subbot/{bot_id}"
_request_handler: SubBotRequestHandler | None = None


def _default_props() -> DefaultBotProperties:
    return DefaultBotProperties(parse_mode=ParseMode.HTML)


class SubBotRequestHandler(BaseRequestHandler):
    def __init__(
        self,
        dispatcher: Dispatcher,
        sessionmaker: async_sessionmaker[AsyncSession],
        secret_token: str,
        manager_bot: Bot,
    ) -> None:
        super().__init__(dispatcher=dispatcher, handle_in_background=True)
        self.sessionmaker = sessionmaker
        self.secret_token = secret_token
        self.manager_bot = manager_bot
        self.bots: dict[int, Bot] = {}

    def verify_secret(self, telegram_secret_token: str, bot: Bot) -> bool:
        return secrets.compare_digest(telegram_secret_token, self.secret_token)

    async def handle(self, request: web.Request) -> web.Response:
        telegram_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if not secrets.compare_digest(telegram_secret, self.secret_token):
            return web.Response(body="Unauthorized", status=401)
        return await super().handle(request)

    async def resolve_bot(self, request: web.Request) -> Bot:
        try:
            bot_id = int(request.match_info["bot_id"])
        except (KeyError, ValueError):
            raise web.HTTPNotFound() from None

        async with self.sessionmaker() as session:
            sub = await repo.get_enabled_sub_bot(session, bot_id)
        if sub is None:
            raise web.HTTPNotFound()

        cached = self.bots.get(bot_id)
        if cached is None:
            token = await self.manager_bot.get_managed_bot_token(user_id=bot_id)
            cached = await self.set_token(bot_id, token)
        return cached

    async def set_token(self, bot_id: int, token: str) -> Bot:
        cached = self.bots.get(bot_id)
        if cached is not None and cached.token == token:
            return cached
        if cached is not None:
            await cached.session.close()
        bot = Bot(token=token, default=_default_props())
        self.bots[bot_id] = bot
        return bot

    async def drop_bot(self, bot_id: int) -> None:
        cached = self.bots.pop(bot_id, None)
        if cached is not None:
            await cached.session.close()

    async def close(self) -> None:
        for bot in self.bots.values():
            await bot.session.close()
        self.bots.clear()


def register_subbot_handler(
    dp: Dispatcher,
    app: web.Application,
    sessionmaker: async_sessionmaker[AsyncSession],
    secret_token: str | None,
    manager_bot: Bot,
) -> None:
    global _request_handler
    if not secret_token:
        raise RuntimeError("WEBHOOK_SECRET is required for the sub-bot webhook handler")
    _request_handler = SubBotRequestHandler(dp, sessionmaker, secret_token, manager_bot)
    _request_handler.register(app, path=SUBBOT_PATH)


async def _set_webhook(bot: Bot, settings: Settings) -> None:
    url = settings.subbot_webhook_url(bot.id)
    await bot.set_webhook(
        url=url,
        secret_token=settings.webhook_secret_value,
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


async def restore_sub_bots(
    settings: Settings,
    sessionmaker: async_sessionmaker[AsyncSession],
    manager_bot: Bot,
) -> None:
    async with sessionmaker() as session:
        sub_bots = await repo.list_enabled_sub_bots(session)
    for sub in sub_bots:
        bot = None
        try:
            token = await manager_bot.get_managed_bot_token(user_id=sub.bot_id)
            if _request_handler is not None:
                bot = await _request_handler.set_token(sub.bot_id, token)
            else:
                bot = Bot(token=token, default=_default_props())
            await _set_webhook(bot, settings)
            logger.info("restored webhook for sub-bot @%s (%s)", sub.username, sub.bot_id)
        except Exception:
            logger.exception("failed to restore sub-bot %s", sub.bot_id)
        finally:
            if bot is not None and _request_handler is None:
                await bot.session.close()


async def register_managed_bot(
    token: str,
    bot_id: int,
    username: str | None,
    owner_id: int,
    settings: Settings,
    session: AsyncSession,
) -> None:
    await repo.add_sub_bot(session, bot_id=bot_id, username=username, owner_id=owner_id)
    if _request_handler is not None:
        await _request_handler.set_token(bot_id, token)
    if not settings.use_webhook or not settings.webhook_base_url:
        logger.warning("managed bot %s stored, webhook will be set when webhook mode is on", bot_id)
        return
    bot = Bot(token=token, default=_default_props())
    try:
        await _set_webhook(bot, settings)
        logger.info("managed bot @%s (%s) webhook set", username, bot_id)
    finally:
        await bot.session.close()


async def remove_sub_bot(
    bot_id: int,
    owner_id: int,
    manager_bot: Bot,
    session: AsyncSession,
) -> tuple[bool, str]:
    sub = await repo.remove_sub_bot(session, bot_id, owner_id)
    if sub is None:
        return False, "Суб-бот не найден."
    bot = None
    try:
        token = await manager_bot.get_managed_bot_token(user_id=bot_id)
        bot = Bot(token=token, default=_default_props())
        await bot.delete_webhook(drop_pending_updates=False)
    except Exception:
        logger.exception("failed to delete webhook for sub-bot %s", bot_id)
    finally:
        if bot is not None:
            await bot.session.close()
        if _request_handler is not None:
            await _request_handler.drop_bot(bot_id)
    return True, f"Суб-бот {bot_id} отключён."
