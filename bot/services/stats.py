from __future__ import annotations

import os

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import get_settings
from bot.db import repo


async def db_size_bytes(session: AsyncSession) -> int:
    dialect = session.bind.dialect.name if session.bind is not None else ""
    try:
        if dialect == "sqlite":
            path = get_settings().sqlite_path
            return os.path.getsize(path) if path and os.path.exists(path) else 0
        if dialect in ("postgresql", "postgres"):
            value = await session.scalar(text("SELECT pg_database_size(current_database())"))
            return int(value or 0)
        if dialect in ("mysql", "mariadb"):
            value = await session.scalar(
                text(
                    "SELECT COALESCE(SUM(data_length + index_length), 0) "
                    "FROM information_schema.tables WHERE table_schema = DATABASE()"
                )
            )
            return int(value or 0)
    except Exception:
        return 0
    return 0


def human_size(num: int) -> str:
    value = float(num)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{int(value)} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


async def owner_stats(session: AsyncSession, owner_tg_id: int) -> dict:
    data = await repo.stats_for_owner(session, owner_tg_id)
    data["db_size"] = await db_size_bytes(session)
    return data


async def global_stats(session: AsyncSession) -> dict:
    data = await repo.stats_global(session)
    data["users"] = await repo.count_users(session)
    data["connections"] = await repo.count_connections(session)
    data["db_size"] = await db_size_bytes(session)
    return data
