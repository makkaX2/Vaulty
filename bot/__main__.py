from __future__ import annotations

import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

from bot.config import get_settings
from bot.db.base import get_sessionmaker, init_db, setup_engine
from bot.handlers import build_router
from bot.middlewares.db import DbSessionMiddleware
from bot.middlewares.logging import LoggingMiddleware
from bot.services import stats as stats_service
from bot.services import subbot_manager
from bot.services.userbot.client import start_userbot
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


async def _stats_endpoint(request: web.Request) -> web.Response:
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as session:
        data = await stats_service.global_stats(session)
    return web.json_response(
        {
            "users_total": data["users"],
            "connections_total": data["connections"],
            "saved_total": data["total"],
            "media_total": data["media"],
            "deleted_total": data["deleted"],
            "db_size_bytes": data["db_size"],
            "db_size_human": stats_service.human_size(data["db_size"]),
        }
    )


def _setup_web_extras(app: web.Application) -> None:
    app.router.add_get("/api/stats", _stats_endpoint)
    static_dir = get_settings().web_static_dir
    if not static_dir or not os.path.isdir(static_dir):
        logger.warning("web static dir not found: %s", static_dir)
        return
    index = os.path.join(static_dir, "index.html")

    if os.path.isfile(index):
        async def _index(_request: web.Request) -> web.StreamResponse:
            return web.FileResponse(index)

        app.router.add_get("/", _index)
    app.router.add_static("/", static_dir, show_index=False)
    logger.info("serving static site from %s", os.path.abspath(static_dir))


async def _run_webhook(bot: Bot, dp: Dispatcher) -> None:
    settings = get_settings()
    app = web.Application()
    SimpleRequestHandler(
        dispatcher=dp,
        bot=bot,
        secret_token=settings.webhook_secret,
    ).register(app, path=settings.main_webhook_path)
    subbot_manager.register_subbot_handler(dp, app)
    setup_application(app, dp, bot=bot)
    if settings.web_enabled:
        _setup_web_extras(app)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host=settings.webhook_host, port=settings.webhook_port)
    await site.start()

    await bot.set_webhook(
        url=settings.webhook_url_for(bot.token),
        secret_token=settings.webhook_secret,
        drop_pending_updates=False,
        allowed_updates=dp.resolve_used_update_types(),
    )
    await subbot_manager.restore_sub_bots(settings, get_sessionmaker())
    logger.info("webhook server started on %s:%s", settings.webhook_host, settings.webhook_port)

    await asyncio.Event().wait()


async def _run_polling(bot: Bot, dp: Dispatcher) -> None:
    await bot.delete_webhook(drop_pending_updates=False)
    logger.info("starting polling")
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


async def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    setup_engine(settings.database_url)
    await init_db()

    bot = Bot(token=settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = build_dispatcher()

    await bot.set_my_commands(COMMANDS)
    userbot_client = await start_userbot(settings)

    try:
        if settings.use_webhook:
            await _run_webhook(bot, dp)
        else:
            await _run_polling(bot, dp)
    finally:
        if userbot_client is not None:
            await userbot_client.disconnect()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("shutdown")
