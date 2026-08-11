from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import case, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import DEFAULT_FILTERS, BotSettings, BusinessConn, SavedItem, SubBot, User


async def get_or_create_user(session: AsyncSession, tg_id: int) -> User:
    user = await session.get(User, tg_id)
    if user is None:
        user = User(tg_id=tg_id)
        session.add(user)
        await session.flush()
    return user


async def get_or_create_settings(session: AsyncSession, owner_tg_id: int) -> BotSettings:
    settings = await session.get(BotSettings, owner_tg_id)
    if settings is None:
        settings = BotSettings(owner_tg_id=owner_tg_id, content_filters=dict(DEFAULT_FILTERS))
        session.add(settings)
        await session.flush()
    return settings


async def upsert_business_connection(
    session: AsyncSession,
    connection_id: str,
    owner_tg_id: int,
    user_chat_id: int,
    is_enabled: bool,
    rights: dict | None,
) -> BusinessConn:
    conn = await session.get(BusinessConn, connection_id)
    if conn is None:
        conn = BusinessConn(
            connection_id=connection_id,
            owner_tg_id=owner_tg_id,
            user_chat_id=user_chat_id,
            is_enabled=is_enabled,
            rights=rights,
        )
        session.add(conn)
    else:
        conn.owner_tg_id = owner_tg_id
        conn.user_chat_id = user_chat_id
        conn.is_enabled = is_enabled
        conn.rights = rights
    await session.flush()
    return conn


async def get_business_connection(session: AsyncSession, connection_id: str) -> BusinessConn | None:
    return await session.get(BusinessConn, connection_id)


async def list_business_connections(session: AsyncSession, owner_tg_id: int) -> list[BusinessConn]:
    result = await session.scalars(select(BusinessConn).where(BusinessConn.owner_tg_id == owner_tg_id))
    return list(result)


async def add_saved_item(session: AsyncSession, **kwargs) -> SavedItem:
    item = SavedItem(**kwargs)
    session.add(item)
    await session.flush()
    return item


async def count_saved_for_owner(session: AsyncSession, owner_tg_id: int) -> int:
    value = await session.scalar(
        select(func.count()).select_from(SavedItem).where(SavedItem.owner_tg_id == owner_tg_id)
    )
    return int(value or 0)


async def get_saved_item_by_source(
    session: AsyncSession,
    owner_tg_id: int,
    source_chat_id: int,
    source_msg_id: int,
) -> SavedItem | None:
    return await session.scalar(
        select(SavedItem)
        .where(
            SavedItem.owner_tg_id == owner_tg_id,
            SavedItem.source_chat_id == source_chat_id,
            SavedItem.source_msg_id == source_msg_id,
        )
        .limit(1)
    )


async def find_archived_media(
    session: AsyncSession, owner_tg_id: int, file_unique_id: str
) -> SavedItem | None:
    return await session.scalar(
        select(SavedItem)
        .where(
            SavedItem.owner_tg_id == owner_tg_id,
            SavedItem.file_unique_id == file_unique_id,
            SavedItem.archive_chat_id.is_not(None),
            SavedItem.archive_msg_id.is_not(None),
        )
        .order_by(SavedItem.id.desc())
        .limit(1)
    )


async def set_consent(session: AsyncSession, tg_id: int) -> None:
    user = await get_or_create_user(session, tg_id)
    user.consented = True
    user.consented_at = datetime.now(timezone.utc).replace(tzinfo=None)


async def has_consent(session: AsyncSession, tg_id: int) -> bool:
    user = await session.get(User, tg_id)
    return bool(user and user.consented)


async def search_saved(
    session: AsyncSession, owner_tg_id: int, query: str, limit: int = 20
) -> list[SavedItem]:
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = f"%{escaped}%"
    result = await session.scalars(
        select(SavedItem)
        .where(
            SavedItem.owner_tg_id == owner_tg_id,
            or_(
                SavedItem.text.ilike(pattern, escape="\\"),
                SavedItem.from_name.ilike(pattern, escape="\\"),
            ),
        )
        .order_by(SavedItem.id.desc())
        .limit(limit)
    )
    return list(result)


async def stats_for_owner(session: AsyncSession, owner_tg_id: int) -> dict:
    return await _stats(session, owner_tg_id)


async def _stats(session: AsyncSession, owner_tg_id: int) -> dict:
    summary_stmt = select(
        func.count(SavedItem.id),
        func.coalesce(func.sum(case((SavedItem.content_type != "text", 1), else_=0)), 0),
        func.coalesce(func.sum(case((SavedItem.is_deleted.is_(True), 1), else_=0)), 0),
    ).where(SavedItem.owner_tg_id == owner_tg_id)
    total, media_count, deleted_count = (await session.execute(summary_stmt)).one()

    by_type_stmt = (
        select(SavedItem.content_type, func.count())
        .where(SavedItem.owner_tg_id == owner_tg_id)
        .group_by(SavedItem.content_type)
    )
    by_type_rows = await session.execute(by_type_stmt)
    by_type = {row[0]: row[1] for row in by_type_rows}

    return {
        "total": int(total or 0),
        "media": int(media_count or 0),
        "deleted": int(deleted_count or 0),
        "by_type": by_type,
    }


async def find_saved_items(
    session: AsyncSession,
    owner_tg_id: int,
    source_chat_id: int,
    message_ids: list[int],
) -> list[SavedItem]:
    if not message_ids:
        return []
    result = await session.scalars(
        select(SavedItem).where(
            SavedItem.owner_tg_id == owner_tg_id,
            SavedItem.source_chat_id == source_chat_id,
            SavedItem.source_msg_id.in_(message_ids),
        )
    )
    return list(result)


async def list_sub_bots(session: AsyncSession, owner_id: int | None = None) -> list[SubBot]:
    stmt = select(SubBot)
    if owner_id is not None:
        stmt = stmt.where(SubBot.owner_id == owner_id)
    result = await session.scalars(stmt)
    return list(result)


async def list_enabled_sub_bots(session: AsyncSession) -> list[SubBot]:
    result = await session.scalars(select(SubBot).where(SubBot.enabled.is_(True)))
    return list(result)


async def get_enabled_sub_bot(session: AsyncSession, bot_id: int) -> SubBot | None:
    return await session.scalar(select(SubBot).where(SubBot.bot_id == bot_id, SubBot.enabled.is_(True)))


async def purge_legacy_sub_bot_tokens(session: AsyncSession) -> int:
    result = await session.execute(update(SubBot).where(SubBot.token != "").values(token=""))
    return int(result.rowcount or 0)


async def add_sub_bot(session: AsyncSession, bot_id: int, username: str | None, owner_id: int) -> SubBot:
    sub = await session.get(SubBot, bot_id)
    if sub is None:
        sub = SubBot(bot_id=bot_id, token="", username=username, owner_id=owner_id, enabled=True)
        session.add(sub)
    else:
        sub.token = ""
        sub.username = username
        sub.owner_id = owner_id
        sub.enabled = True
    await session.flush()
    return sub


async def remove_sub_bot(session: AsyncSession, bot_id: int, owner_id: int) -> SubBot | None:
    sub = await session.scalar(select(SubBot).where(SubBot.bot_id == bot_id, SubBot.owner_id == owner_id))
    if sub is not None:
        await session.delete(sub)
    return sub
