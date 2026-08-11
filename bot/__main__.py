from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

from bot.config import get_settings
from bot.db import repo
from bot.db.base import close_engine, get_sessionmaker, init_db, setup_engine
from bot.handlers import build_router
from bot.middlewares.db import DbSessionMiddleware
from bot.middlewares.logging import LoggingMiddleware
from bot.services import subbot_manager
from bot.utils.logging import setup_logging

logger = logging.getLogger("bot.main")

COMMANDS = [
    BotCommand(command="start", description="Настройки / мастер"),
    BotCommand(command="status", description="Бизнес-подключения"),
    BotCommand(command="setchannel", description="Сохранять в свой канал"),
    BotCommand(command="usepm", description="Сохранять в личку"),
    BotCommand(command="search", description="Поиск по архиву"),
    BotCommand(command="stats", description="Статистика"),
    BotCommand(command="subbots", description="Суб-боты"),
    BotCommand(command="help", description="Справка"),
]


def build_dispatcher() -> Dispatcher:
    sessionmaker = get_sessionmaker()
    dp = Dispatcher()

    dp.update.outer_middleware(LoggingMiddleware())
    dp.update.outer_middleware(DbSessionMiddleware(sessionmaker))

    dp.include_router(build_router())
    return dp


async def _run_webhook(bot: Bot, dp: Dispatcher) -> None:
    settings = get_settings()
    app = web.Application()
    SimpleRequestHandler(
        dispatcher=dp,
        bot=bot,
        secret_token=settings.webhook_secret_value,
    ).register(app, path=settings.main_webhook_path)
    subbot_manager.register_subbot_handler(
        dp,
        app,
        sessionmaker=get_sessionmaker(),
        secret_token=settings.webhook_secret_value,
        manager_bot=bot,
    )
    setup_application(app, dp, bot=bot)

    runner = web.AppRunner(app)
    await runner.setup()
    try:
        site = web.TCPSite(runner, host=settings.webhook_host, port=settings.webhook_port)
        await site.start()
        await bot.set_webhook(
            url=settings.main_webhook_url,
            secret_token=settings.webhook_secret_value,
            drop_pending_updates=False,
            allowed_updates=dp.resolve_used_update_types(),
        )
        await subbot_manager.restore_sub_bots(settings, get_sessionmaker(), bot)
        logger.info("webhook server started on %s:%s", settings.webhook_host, settings.webhook_port)
        await asyncio.Event().wait()
    finally:
        await runner.cleanup()


async def _run_polling(bot: Bot, dp: Dispatcher) -> None:
    await bot.delete_webhook(drop_pending_updates=False)
    logger.info("starting polling")
    await dp.start_polling(
        bot,
        allowed_updates=dp.resolve_used_update_types(),
        close_bot_session=False,
    )


async def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    setup_engine(settings.database_url)
    bot: Bot | None = None
    try:
        await init_db()
        async with get_sessionmaker()() as session:
            purged_tokens = await repo.purge_legacy_sub_bot_tokens(session)
            await session.commit()
        if purged_tokens:
            logger.info("removed %s legacy managed-bot tokens from the database", purged_tokens)
        bot = Bot(
            token=settings.bot_token_value,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        )
        dp = build_dispatcher()
        await bot.set_my_commands(COMMANDS)

        if settings.use_webhook:
            await _run_webhook(bot, dp)
        else:
            await _run_polling(bot, dp)
    finally:
        if bot is not None:
            await bot.session.close()
        await close_engine()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("shutdown")
