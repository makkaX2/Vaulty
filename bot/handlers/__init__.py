from __future__ import annotations

from aiogram import F, Router

from bot.handlers import business, onboarding, search, settings, start, stats, subbots


def build_router() -> Router:
    router = Router(name="root")
    private_routers = (
        onboarding.router,
        start.router,
        settings.router,
        search.router,
        stats.router,
        subbots.router,
    )
    for private_router in private_routers:
        private_router.message.filter(F.chat.type == "private")
        private_router.callback_query.filter(F.message.chat.type == "private")
        router.include_router(private_router)
    router.include_router(business.router)
    return router
