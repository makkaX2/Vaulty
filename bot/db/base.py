from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


_engine = None
_sessionmaker: async_sessionmaker[AsyncSession] | None = None


def _ensure_sqlite_dir(database_url: str) -> None:
    marker = "sqlite+aiosqlite:///"
    if database_url.startswith(marker):
        path = database_url[len(marker):]
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)


def setup_engine(database_url: str) -> None:
    global _engine, _sessionmaker
    _ensure_sqlite_dir(database_url)
    _engine = create_async_engine(database_url, echo=False, future=True)
    _sessionmaker = async_sessionmaker(_engine, expire_on_commit=False)


_FTS_STATEMENTS = [
    """
    CREATE VIRTUAL TABLE IF NOT EXISTS saved_items_fts USING fts5(
        text, from_name,
        content='saved_items', content_rowid='id'
    )
    """,
    """
    CREATE TRIGGER IF NOT EXISTS saved_items_ai AFTER INSERT ON saved_items BEGIN
        INSERT INTO saved_items_fts(rowid, text, from_name)
        VALUES (new.id, new.text, new.from_name);
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS saved_items_ad AFTER DELETE ON saved_items BEGIN
        INSERT INTO saved_items_fts(saved_items_fts, rowid, text, from_name)
        VALUES ('delete', old.id, old.text, old.from_name);
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS saved_items_au AFTER UPDATE ON saved_items BEGIN
        INSERT INTO saved_items_fts(saved_items_fts, rowid, text, from_name)
        VALUES ('delete', old.id, old.text, old.from_name);
        INSERT INTO saved_items_fts(rowid, text, from_name)
        VALUES (new.id, new.text, new.from_name);
    END
    """,
]


async def init_db() -> None:
    assert _engine is not None, "setup_engine must be called before init_db"
    from bot.db import models  # noqa: F401

    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        for statement in _FTS_STATEMENTS:
            await conn.execute(text(statement))


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    assert _sessionmaker is not None, "setup_engine must be called before session_scope"
    async with _sessionmaker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    assert _sessionmaker is not None, "setup_engine must be called before get_sessionmaker"
    return _sessionmaker
