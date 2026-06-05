from __future__ import annotations

from aiogram import Bot, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db import repo
from bot.utils.filters import CONTENT_TYPE_LABELS
from bot.utils.text import safe

router = Router(name="search")


@router.message(Command("search"))
async def cmd_search(message: Message, command: CommandObject, bot: Bot, session: AsyncSession) -> None:
    query = (command.args or "").strip()
    if not query:
        await message.answer("Использование: <code>/search текст</code>")
        return

    items = await repo.search_saved(session, message.from_user.id, query, limit=10)
    if not items:
        await message.answer("Ничего не найдено.")
        return

    lines = [f"<b>Найдено: {len(items)}</b>"]
    for item in items:
        label = CONTENT_TYPE_LABELS.get(item.content_type, item.content_type)
        when = item.created_at.strftime("%d.%m.%Y") if item.created_at else ""
        snippet = (item.text or "").replace("\n", " ")[:60]
        flags = " 🗑" if item.is_deleted else ""
        lines.append(f"• {safe(label)} · {when}{flags} — {safe(snippet)}")
    await message.answer("\n".join(lines))

    for item in items:
        if item.archive_chat_id and item.archive_msg_id:
            try:
                await bot.copy_message(
                    chat_id=message.chat.id,
                    from_chat_id=item.archive_chat_id,
                    message_id=item.archive_msg_id,
                )
            except Exception:
                continue
