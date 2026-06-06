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

_PM_INTRO = (
    "ℹ️ <b>Это ваш личный архив.</b>\n"
    "Медиа из ваших чатов я тихо сохраняю сюда, а текст держу в базе — ищите через /search.\n"
    "Если собеседник удалит сообщение или пришлёт одноразовое — пришлю копию сюда.\n"
    "Чтобы не засорять личку, можно хранить всё в отдельном канале: /setchannel\n"
    "Настройки: /start"
)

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


def _quote(text_value: str) -> str:
    tag = "blockquote expandable" if len(text_value) > 300 else "blockquote"
    return f"<{tag}>{safe(text_value)}</blockquote>"


def _build_caption(message: Message, content_type: str, direction: str, view_once: bool) -> str:
    sender = message.from_user
    if sender:
        name = f'<a href="tg://user?id={sender.id}">{safe(sender.full_name)}</a>'
    else:
        name = "—"
    arrow = "📥" if direction == "incoming" else "📤"
    fire = " 🔥" if view_once else ""
    body_text = message.text or message.caption or ""

    if content_type == "text":
        header = f"{arrow} {name}{fire}"
    else:
        header = f"{arrow} {name} · {safe(CONTENT_TYPE_LABELS.get(content_type, content_type))}{fire}"

    if body_text:
        return f"{header}\n{_quote(body_text)}"[:1024]
    return header[:1024]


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

    quiet = {"disable_notification": True}
    if content_type == "photo":
        return await bot.send_photo(archive_chat_id, data, caption=caption, **quiet)
    if content_type == "video":
        return await bot.send_video(archive_chat_id, data, caption=caption, **quiet)
    if content_type == "video_note":
        sent = await bot.send_video_note(archive_chat_id, data, **quiet)
        await bot.send_message(archive_chat_id, caption, **quiet)
        return sent
    if content_type == "voice":
        return await bot.send_voice(archive_chat_id, data, caption=caption, **quiet)
    if content_type == "audio":
        return await bot.send_audio(archive_chat_id, data, caption=caption, **quiet)
    if content_type == "animation":
        return await bot.send_animation(archive_chat_id, data, caption=caption, **quiet)
    if content_type == "sticker":
        sent = await bot.send_sticker(archive_chat_id, data, **quiet)
        await bot.send_message(archive_chat_id, caption, **quiet)
        return sent
    return await bot.send_document(archive_chat_id, data, caption=caption, **quiet)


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
    if content_type != "text" and file_id is not None:
        try:
            caption = _build_caption(message, content_type, direction, view_once)
            sent = await _reupload_media(bot, archive_chat_id, content_type, file_id, caption)
            if sent is not None:
                archive_msg_id = sent.message_id
        except Exception:
            logger.exception("failed to archive media %s", message.message_id)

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

    if archive_chat_id == user_chat_id and await repo.count_saved_for_owner(session, owner_tg_id) == 0:
        try:
            await bot.send_message(user_chat_id, _PM_INTRO)
        except Exception:
            logger.exception("failed to send intro")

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
    peer_name: str | None = None,
) -> None:
    settings = await repo.get_or_create_settings(session, owner_tg_id)
    if not settings.capture_deleted:
        return

    items = await repo.find_saved_items(session, source_chat_id, message_ids)
    for item in items:
        item.is_deleted = True

    if not settings.notify_on_delete or notify_chat_id is None:
        return

    text_items = [i for i in items if i.content_type == "text" and i.text]
    media_items = [i for i in items if i.content_type != "text" and i.archive_chat_id and i.archive_msg_id]

    where = f" в чате с <b>{safe(peer_name)}</b>" if peer_name else ""
    parts = [f"🗑 Удалено сообщений: <b>{len(message_ids)}</b>{where}"]
    if text_items:
        parts.append("\nУдалённый текст:")
        parts.extend(_quote(i.text) for i in text_items[:10])
    if media_items:
        parts.append(f"\n📎 Сохранённые медиа ниже: {len(media_items)}")
    if not text_items and not media_items:
        parts.append("\nСохранённых копий не нашлось.")

    await bot.send_message(notify_chat_id, "\n".join(parts)[:4096])

    for item in media_items:
        try:
            await bot.copy_message(
                chat_id=notify_chat_id,
                from_chat_id=item.archive_chat_id,
                message_id=item.archive_msg_id,
            )
        except Exception:
            logger.exception("failed to resend archived item %s", item.id)
