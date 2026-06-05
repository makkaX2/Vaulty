from __future__ import annotations

import os

from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import get_settings
from bot.db import repo


def db_size_bytes() -> int:
    path = get_settings().sqlite_path
    if path and os.path.exists(path):
        return os.path.getsize(path)
    return 0


def human_size(num: int) -> str:
    value = float(num)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


async def owner_stats(session: AsyncSession, owner_tg_id: int) -> dict:
    data = await repo.stats_for_owner(session, owner_tg_id)
    data["db_size"] = db_size_bytes()
    return data


async def global_stats(session: AsyncSession) -> dict:
    data = await repo.stats_global(session)
    data["db_size"] = db_size_bytes()
    return data
