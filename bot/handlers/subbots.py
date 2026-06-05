from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import get_settings
from bot.db import repo
from bot.services import subbot_manager

router = Router(name="subbots")


@router.message(Command("subbots"))
async def cmd_subbots(message: Message, session: AsyncSession) -> None:
    subs = await repo.list_sub_bots(session, owner_id=message.from_user.id)
    lines = ["<b>Суб-боты</b>", ""]
    if subs:
        for sub in subs:
            state = "вкл" if sub.enabled else "выкл"
            lines.append(f"• @{sub.username} (id {sub.bot_id}) — {state}")
    else:
        lines.append("Пока нет подключённых суб-ботов.")
    lines += [
        "",
        "Добавить: <code>/addbot &lt;token&gt;</code>",
        "Удалить: <code>/delbot &lt;bot_id&gt;</code>",
    ]
    await message.answer("\n".join(lines))


@router.message(Command("addbot"))
async def cmd_addbot(message: Message, command: CommandObject, session: AsyncSession) -> None:
    token = (command.args or "").strip()
    if not token:
        await message.answer("Укажите токен: <code>/addbot &lt;token&gt;</code>")
        return
    ok, text = await subbot_manager.add_sub_bot(
        token=token,
        owner_id=message.from_user.id,
        settings=get_settings(),
        session=session,
    )
    await message.answer(text)


@router.message(Command("delbot"))
async def cmd_delbot(message: Message, command: CommandObject, session: AsyncSession) -> None:
    raw = (command.args or "").strip()
    if not raw.isdigit():
        await message.answer("Укажите id бота: <code>/delbot &lt;bot_id&gt;</code>")
        return
    ok, text = await subbot_manager.remove_sub_bot(int(raw), session)
    await message.answer(text)
