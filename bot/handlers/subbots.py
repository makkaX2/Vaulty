from __future__ import annotations

import logging
import secrets

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ManagedBotUpdated,
    Message,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import get_settings
from bot.db import repo
from bot.services import subbot_manager
from bot.utils.text import safe

logger = logging.getLogger("bot.subbots")
router = Router(name="subbots")


def _is_manager_bot(bot: Bot) -> bool:
    return secrets.compare_digest(bot.token, get_settings().bot_token_value)


def _suggested_username(manager: str) -> str:
    base = (manager or "vaulty").lower().removesuffix("bot")[:12]
    return f"{base}sub{secrets.token_hex(2)}bot"


def _subbots_text(subs) -> str:
    lines = ["<b>🤖 Суб-боты</b>", ""]
    if subs:
        for sub in subs:
            state = "вкл" if sub.enabled else "выкл"
            lines.append(f"• @{safe(sub.username)} (id <code>{sub.bot_id}</code>) — {state}")
    else:
        lines.append("Пока нет суб-ботов.")
    lines += [
        "",
        "Нажмите «Создать» — Telegram откроет диалог создания бота под моим управлением. "
        "Токен я получу сам, копировать ничего не нужно.",
        "Удалить: <code>/delbot &lt;bot_id&gt;</code>",
    ]
    return "\n".join(lines)


def _subbots_kb(manager_username: str) -> InlineKeyboardMarkup:
    suggested = _suggested_username(manager_username)
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text="➕ Создать суб-бота",
            url=f"https://t.me/newbot/{manager_username}/{suggested}",
        )
    )
    builder.row(InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:main"))
    return builder.as_markup()


@router.message(Command("subbots"))
async def cmd_subbots(message: Message, bot: Bot, session: AsyncSession) -> None:
    if not _is_manager_bot(bot):
        await message.answer("Управление суб-ботами доступно только в основном боте Vaulty.")
        return
    subs = await repo.list_sub_bots(session, owner_id=message.from_user.id)
    me = await bot.me()
    await message.answer(_subbots_text(subs), reply_markup=_subbots_kb(me.username))


@router.callback_query(F.data == "subbots:open")
async def cb_subbots_open(call: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    if not _is_manager_bot(bot):
        await call.answer("Откройте основной бот Vaulty", show_alert=True)
        return
    subs = await repo.list_sub_bots(session, owner_id=call.from_user.id)
    me = await bot.me()
    await call.message.edit_text(_subbots_text(subs), reply_markup=_subbots_kb(me.username))
    await call.answer()


@router.managed_bot()
async def on_managed_bot(event: ManagedBotUpdated, bot: Bot, session: AsyncSession) -> None:
    managed = event.bot_user
    owner_id = event.user.id
    try:
        token = await bot.get_managed_bot_token(user_id=managed.id)
    except Exception:
        logger.exception("failed to get managed bot token for %s", managed.id)
        return
    await subbot_manager.register_managed_bot(
        token=token,
        bot_id=managed.id,
        username=managed.username,
        owner_id=owner_id,
        settings=get_settings(),
        session=session,
    )
    try:
        await bot.send_message(owner_id, f"✅ Суб-бот @{safe(managed.username)} создан и подключён.")
    except Exception:
        logger.exception("failed to notify owner about managed bot")


@router.message(Command("delbot"))
async def cmd_delbot(
    message: Message,
    command: CommandObject,
    bot: Bot,
    session: AsyncSession,
) -> None:
    if not _is_manager_bot(bot):
        await message.answer("Управление суб-ботами доступно только в основном боте Vaulty.")
        return
    raw = (command.args or "").strip()
    if not raw.isdigit():
        await message.answer("Укажите id бота: <code>/delbot &lt;bot_id&gt;</code>")
        return
    ok, text = await subbot_manager.remove_sub_bot(
        int(raw), owner_id=message.from_user.id, manager_bot=bot, session=session
    )
    await message.answer(text)
