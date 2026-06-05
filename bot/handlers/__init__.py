from __future__ import annotations

from aiogram import Router

from bot.handlers import business, onboarding, search, settings, start, stats, subbots


def build_router() -> Router:
    router = Router(name="root")
    router.include_router(onboarding.router)
    router.include_router(start.router)
    router.include_router(settings.router)
    router.include_router(search.router)
    router.include_router(stats.router)
    router.include_router(subbots.router)
    router.include_router(business.router)
    return router
