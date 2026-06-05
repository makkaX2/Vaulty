from __future__ import annotations

import logging
from io import BytesIO

from aiogram import Bot
from aiogram.types import BufferedInputFile, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db import repo
from bot.db.models import BotSettings
from bot.utils.filters import (
    CONTENT_TYPE_LABELS,
    detect_content_type,
    extract_file_ref,
    filter_allows,
    is_view_once,
)
from bot.utils.text import safe

logger = logging.getLogger("bot.capture")

_EXTENSIONS = {
    "photo": "jpg",
    "video": "mp4",
    "video_note": "mp4",
    "voice": "ogg",
    "audio": "mp3",
    "animation": "mp4",
    "document": "bin",
    "sticker": "webp",
}


def _resolve_archive(settings: BotSettings, user_chat_id: int) -> int:
    if settings.destination == "channel" and settings.archive_chat_id:
        return settings.archive_chat_id
    return user_chat_id


def _sender_name(message: Message) -> str:
    return message.from_user.full_name if message.from_user else ""


def _build_caption(message: Message, content_type: str, direction: str, view_once: bool) -> str:
    sender = message.from_user
    who = safe(sender.full_name) if sender else "—"
    username = f" @{safe(sender.username)}" if sender and sender.username else ""
    sender_id = sender.id if sender else "—"
    label = safe(CONTENT_TYPE_LABELS.get(content_type, content_type))
    tags = ["📥 входящее" if direction == "incoming" else "📤 исходящее", label]
    if view_once:
        tags.append("🔥 одноразовое")
    header = " · ".join(tags)
    body_text = message.text or message.caption or ""
    body = f"\n\n{safe(body_text)}" if body_text else ""
    return f"{header}\n👤 {who}{username} (id <code>{sender_id}</code>){body}"[:1024]


async def _reupload_media(
    bot: Bot,
    archive_chat_id: int,
    content_type: str,
    file_id: str,
    caption: str,
) -> Message | None:
    buffer = BytesIO()
    await bot.download(file_id, destination=buffer)
    buffer.seek(0)
    ext = _EXTENSIONS.get(content_type, "bin")
    data = BufferedInputFile(buffer.read(), filename=f"{content_type}.{ext}")

    if content_type == "photo":
        return await bot.send_photo(archive_chat_id, data, caption=caption)
    if content_type == "video":
        return await bot.send_video(archive_chat_id, data, caption=caption)
    if content_type == "video_note":
        sent = await bot.send_video_note(archive_chat_id, data)
        await bot.send_message(archive_chat_id, caption)
        return sent
    if content_type == "voice":
        return await bot.send_voice(archive_chat_id, data, caption=caption)
    if content_type == "audio":
        return await bot.send_audio(archive_chat_id, data, caption=caption)
    if content_type == "animation":
        return await bot.send_animation(archive_chat_id, data, caption=caption)
    if content_type == "sticker":
        sent = await bot.send_sticker(archive_chat_id, data)
        await bot.send_message(archive_chat_id, caption)
        return sent
    return await bot.send_document(archive_chat_id, data, caption=caption)


async def _save_one(
    bot: Bot,
    session: AsyncSession,
    settings: BotSettings,
    message: Message,
    owner_tg_id: int,
    direction: str,
    archive_chat_id: int,
    is_edited: bool = False,
    force_view_once: bool = False,
) -> None:
    content_type = detect_content_type(message)
    view_once = force_view_once or is_view_once(message)

    if content_type == "text" and not settings.save_messages:
        return
    if content_type != "text" and not settings.save_media:
        return
    if not filter_allows(settings.content_filters or {}, content_type):
        return

    file_id, file_unique_id = extract_file_ref(message, content_type)

    if file_unique_id and await repo.saved_item_exists(session, owner_tg_id, file_unique_id):
        return

    archive_msg_id: int | None = None
    try:
        caption = _build_caption(message, content_type, direction, view_once)
        if content_type == "text":
            sent = await bot.send_message(archive_chat_id, caption)
        elif file_id is not None:
            sent = await _reupload_media(bot, archive_chat_id, content_type, file_id, caption)
        else:
            sent = await bot.send_message(archive_chat_id, caption)
        if sent is not None:
            archive_msg_id = sent.message_id
    except Exception:
        logger.exception("failed to archive message %s", message.message_id)

    await repo.add_saved_item(
        session,
        business_connection_id=message.business_connection_id,
        owner_tg_id=owner_tg_id,
        source_chat_id=message.chat.id,
        source_msg_id=message.message_id,
        from_user_id=message.from_user.id if message.from_user else None,
        from_name=_sender_name(message),
        direction=direction,
        content_type=content_type,
        text=message.text or message.caption,
        file_id=file_id,
        file_unique_id=file_unique_id,
        archive_chat_id=archive_chat_id,
        archive_msg_id=archive_msg_id,
        is_view_once=view_once,
        is_edited=is_edited,
    )


async def capture_business_message(
    bot: Bot,
    session: AsyncSession,
    message: Message,
    owner_tg_id: int,
    direction: str,
    user_chat_id: int,
    is_edited: bool = False,
) -> None:
    settings = await repo.get_or_create_settings(session, owner_tg_id)
    if is_edited and not settings.capture_edited:
        return
    archive_chat_id = _resolve_archive(settings, user_chat_id)

    await _save_one(
        bot, session, settings, message, owner_tg_id, direction, archive_chat_id, is_edited=is_edited
    )

    reply = message.reply_to_message
    if reply is not None and detect_content_type(reply) != "text":
        await _save_one(
            bot,
            session,
            settings,
            reply,
            owner_tg_id,
            direction,
            archive_chat_id,
            force_view_once=True,
        )


async def handle_deleted(
    bot: Bot,
    session: AsyncSession,
    owner_tg_id: int,
    source_chat_id: int,
    message_ids: list[int],
    notify_chat_id: int | None,
) -> None:
    settings = await repo.get_or_create_settings(session, owner_tg_id)
    if not settings.capture_deleted:
        return

    items = await repo.find_saved_items(session, source_chat_id, message_ids)
    for item in items:
        item.is_deleted = True

    if not settings.notify_on_delete or notify_chat_id is None:
        return

    total = len(message_ids)
    found = len(items)
    text = f"🗑 Удалено сообщений: {total}. Сохранённых копий: {found}."
    await bot.send_message(notify_chat_id, text)
    for item in items:
        if item.archive_chat_id and item.archive_msg_id:
            try:
                await bot.copy_message(
                    chat_id=notify_chat_id,
                    from_chat_id=item.archive_chat_id,
                    message_id=item.archive_msg_id,
                )
            except Exception:
                logger.exception("failed to resend archived item %s", item.id)
