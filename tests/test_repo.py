from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest
from aiogram.enums import ChatType
from aiogram.types import Chat, Message, User
from sqlalchemy import select

from bot.db import repo
from bot.db.base import close_engine, get_sessionmaker, init_db, setup_engine
from bot.db.models import SavedItem
from bot.services.capture import capture_business_message


@pytest.fixture
async def sessionmaker(tmp_path):
    setup_engine(f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    await init_db()
    yield get_sessionmaker()
    await close_engine()


@pytest.mark.asyncio
async def test_sub_bot_tokens_are_not_persisted_and_deletion_is_owner_scoped(
    sessionmaker,
) -> None:
    async with sessionmaker() as session:
        await repo.add_sub_bot(session, bot_id=100, username="one_bot", owner_id=1)
        await session.commit()

    async with sessionmaker() as session:
        assert await repo.remove_sub_bot(session, bot_id=100, owner_id=2) is None
        sub = await repo.get_enabled_sub_bot(session, 100)
        assert sub is not None
        assert sub.token == ""

        sub.token = "legacy-token"
        await session.flush()
        assert await repo.purge_legacy_sub_bot_tokens(session) == 1
        await session.refresh(sub)
        assert sub.token == ""

        removed = await repo.remove_sub_bot(session, bot_id=100, owner_id=1)
        assert removed is not None


@pytest.mark.asyncio
async def test_saved_items_and_deletions_are_tenant_scoped(sessionmaker) -> None:
    shared = {
        "source_chat_id": 500,
        "source_msg_id": 10,
        "content_type": "text",
        "text": "secret",
    }
    async with sessionmaker() as session:
        await repo.add_saved_item(session, owner_tg_id=1, **shared)
        await repo.add_saved_item(session, owner_tg_id=2, **shared)
        await session.commit()

    async with sessionmaker() as session:
        owner_one = await repo.find_saved_items(session, 1, 500, [10])
        owner_two = await repo.find_saved_items(session, 2, 500, [10])

        assert [item.owner_tg_id for item in owner_one] == [1]
        assert [item.owner_tg_id for item in owner_two] == [2]


@pytest.mark.asyncio
async def test_stats_are_aggregated_for_one_owner(sessionmaker) -> None:
    async with sessionmaker() as session:
        await repo.add_saved_item(
            session,
            owner_tg_id=1,
            source_chat_id=1,
            source_msg_id=1,
            content_type="text",
            is_deleted=True,
        )
        await repo.add_saved_item(
            session,
            owner_tg_id=1,
            source_chat_id=1,
            source_msg_id=2,
            content_type="photo",
        )
        await repo.add_saved_item(
            session,
            owner_tg_id=2,
            source_chat_id=1,
            source_msg_id=3,
            content_type="video",
        )
        await session.commit()

    async with sessionmaker() as session:
        assert await repo.stats_for_owner(session, 1) == {
            "total": 2,
            "media": 1,
            "deleted": 1,
            "by_type": {"photo": 1, "text": 1},
        }


@pytest.mark.asyncio
async def test_message_edits_update_one_source_record(sessionmaker) -> None:
    async with sessionmaker() as session:
        await repo.set_consent(session, 1)
        original = Message(
            message_id=10,
            date=datetime.now(timezone.utc),
            chat=Chat(id=500, type=ChatType.PRIVATE),
            from_user=User(id=2, is_bot=False, first_name="Sender"),
            text="before",
            business_connection_id="connection",
        )
        edited = original.model_copy(update={"text": "after"})
        bot = AsyncMock()

        await capture_business_message(bot, session, original, 1, "incoming", 1)
        await capture_business_message(bot, session, edited, 1, "incoming", 1, is_edited=True)
        items = list(await session.scalars(select(SavedItem)))

        assert len(items) == 1
        assert items[0].text == "after"
        assert items[0].is_edited is True
