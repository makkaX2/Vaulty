from __future__ import annotations

import logging

from aiogram import Bot, Router
from aiogram.types import BusinessConnection, BusinessMessagesDeleted, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db import repo
from bot.services import capture

logger = logging.getLogger("bot.business")
router = Router(name="business")


def _rights_to_dict(connection: BusinessConnection) -> dict | None:
    rights = getattr(connection, "rights", None)
    if rights is None:
        return None
    return rights.model_dump(exclude_none=True)


@router.business_connection()
async def on_business_connection(connection: BusinessConnection, session: AsyncSession) -> None:
    await repo.get_or_create_user(session, connection.user.id)
    await repo.upsert_business_connection(
        session,
        connection_id=connection.id,
        owner_tg_id=connection.user.id,
        user_chat_id=connection.user_chat_id,
        is_enabled=connection.is_enabled,
        rights=_rights_to_dict(connection),
    )
    await repo.get_or_create_settings(session, connection.user.id)
    logger.info("business connection updated enabled=%s", connection.is_enabled)


async def _resolve_owner(session: AsyncSession, message: Message) -> tuple[int | None, str, int | None]:
    conn = None
    if message.business_connection_id:
        conn = await repo.get_business_connection(session, message.business_connection_id)
    if conn is None or not conn.is_enabled:
        return None, "incoming", None
    direction = "outgoing" if message.from_user and message.from_user.id == conn.owner_tg_id else "incoming"
    return conn.owner_tg_id, direction, conn.user_chat_id


@router.business_message()
async def on_business_message(message: Message, bot: Bot, session: AsyncSession) -> None:
    owner_id, direction, user_chat_id = await _resolve_owner(session, message)
    if owner_id is None or user_chat_id is None:
        return
    await capture.capture_business_message(
        bot=bot,
        session=session,
        message=message,
        owner_tg_id=owner_id,
        direction=direction,
        user_chat_id=user_chat_id,
    )


@router.edited_business_message()
async def on_edited_business_message(message: Message, bot: Bot, session: AsyncSession) -> None:
    owner_id, direction, user_chat_id = await _resolve_owner(session, message)
    if owner_id is None or user_chat_id is None:
        return
    await capture.capture_business_message(
        bot=bot,
        session=session,
        message=message,
        owner_tg_id=owner_id,
        direction=direction,
        user_chat_id=user_chat_id,
        is_edited=True,
    )


@router.deleted_business_messages()
async def on_deleted_business_messages(
    event: BusinessMessagesDeleted, bot: Bot, session: AsyncSession
) -> None:
    conn = await repo.get_business_connection(session, event.business_connection_id)
    if conn is None or not conn.is_enabled:
        return
    peer_name = event.chat.full_name or event.chat.title or None
    await capture.handle_deleted(
        bot=bot,
        session=session,
        owner_tg_id=conn.owner_tg_id,
        source_chat_id=event.chat.id,
        message_ids=list(event.message_ids),
        notify_chat_id=conn.user_chat_id,
        peer_name=peer_name,
    )
