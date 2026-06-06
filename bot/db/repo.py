from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import DEFAULT_FILTERS, BotSettings, BusinessConn, SavedItem, SubBot, User


async def get_or_create_user(session: AsyncSession, tg_id: int, is_owner: bool = False) -> User:
    user = await session.get(User, tg_id)
    if user is None:
        user = User(tg_id=tg_id, is_owner=is_owner)
        session.add(user)
        await session.flush()
    elif is_owner and not user.is_owner:
        user.is_owner = True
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
    result = await session.scalars(
        select(BusinessConn).where(BusinessConn.owner_tg_id == owner_tg_id)
    )
    return list(result)


async def add_saved_item(session: AsyncSession, **kwargs) -> SavedItem:
    item = SavedItem(**kwargs)
    session.add(item)
    await session.flush()
    return item


async def count_users(session: AsyncSession) -> int:
    value = await session.scalar(select(func.count()).select_from(User))
    return int(value or 0)


async def count_connections(session: AsyncSession) -> int:
    value = await session.scalar(select(func.count()).select_from(BusinessConn))
    return int(value or 0)


async def count_saved_for_owner(session: AsyncSession, owner_tg_id: int) -> int:
    value = await session.scalar(
        select(func.count()).select_from(SavedItem).where(SavedItem.owner_tg_id == owner_tg_id)
    )
    return int(value or 0)


async def saved_item_exists(session: AsyncSession, owner_tg_id: int, file_unique_id: str) -> bool:
    result = await session.scalar(
        select(SavedItem.id).where(
            SavedItem.owner_tg_id == owner_tg_id,
            SavedItem.file_unique_id == file_unique_id,
        ).limit(1)
    )
    return result is not None


async def set_consent(session: AsyncSession, tg_id: int) -> None:
    user = await get_or_create_user(session, tg_id)
    user.consented = True
    user.consented_at = datetime.now(timezone.utc).replace(tzinfo=None)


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


async def stats_global(session: AsyncSession) -> dict:
    return await _stats(session, None)


async def _stats(session: AsyncSession, owner_tg_id: int | None) -> dict:
    base = select(func.count()).select_from(SavedItem)
    if owner_tg_id is not None:
        base = base.where(SavedItem.owner_tg_id == owner_tg_id)
    total = await session.scalar(base) or 0

    media = base.where(SavedItem.content_type != "text")
    media_count = await session.scalar(media) or 0

    by_type_stmt = select(SavedItem.content_type, func.count()).group_by(SavedItem.content_type)
    if owner_tg_id is not None:
        by_type_stmt = by_type_stmt.where(SavedItem.owner_tg_id == owner_tg_id)
    by_type_rows = await session.execute(by_type_stmt)
    by_type = {row[0]: row[1] for row in by_type_rows}

    deleted = base.where(SavedItem.is_deleted.is_(True))
    deleted_count = await session.scalar(deleted) or 0

    return {
        "total": total,
        "media": media_count,
        "deleted": deleted_count,
        "by_type": by_type,
    }


async def find_saved_items(
    session: AsyncSession, source_chat_id: int, message_ids: list[int]
) -> list[SavedItem]:
    if not message_ids:
        return []
    result = await session.scalars(
        select(SavedItem).where(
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


async def add_sub_bot(
    session: AsyncSession, bot_id: int, token: str, username: str | None, owner_id: int
) -> SubBot:
    sub = await session.get(SubBot, bot_id)
    if sub is None:
        sub = SubBot(bot_id=bot_id, token=token, username=username, owner_id=owner_id, enabled=True)
        session.add(sub)
    else:
        sub.token = token
        sub.username = username
        sub.owner_id = owner_id
        sub.enabled = True
    await session.flush()
    return sub


async def remove_sub_bot(session: AsyncSession, bot_id: int) -> SubBot | None:
    sub = await session.get(SubBot, bot_id)
    if sub is not None:
        await session.delete(sub)
    return sub
