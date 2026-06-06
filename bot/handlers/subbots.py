from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import get_settings
from bot.db import repo
from bot.services import subbot_manager
from bot.utils.text import safe

router = Router(name="subbots")


class SubBotForm(StatesGroup):
    waiting_token = State()


def _subbots_text(subs) -> str:
    lines = ["<b>🤖 Суб-боты</b>", ""]
    if subs:
        for sub in subs:
            state = "вкл" if sub.enabled else "выкл"
            lines.append(f"• @{safe(sub.username)} (id <code>{sub.bot_id}</code>) — {state}")
    else:
        lines.append("Пока нет подключённых суб-ботов.")
    lines += ["", "Удалить: <code>/delbot &lt;bot_id&gt;</code>"]
    return "\n".join(lines)


def _subbots_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="➕ Добавить суб-бота", callback_data="subbots:add"))
    builder.row(InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:main"))
    return builder.as_markup()


@router.message(Command("subbots"))
async def cmd_subbots(message: Message, session: AsyncSession) -> None:
    subs = await repo.list_sub_bots(session, owner_id=message.from_user.id)
    await message.answer(_subbots_text(subs), reply_markup=_subbots_kb())


@router.callback_query(F.data == "subbots:open")
async def cb_subbots_open(call: CallbackQuery, session: AsyncSession) -> None:
    subs = await repo.list_sub_bots(session, owner_id=call.from_user.id)
    await call.message.edit_text(_subbots_text(subs), reply_markup=_subbots_kb())
    await call.answer()


@router.callback_query(F.data == "subbots:add")
async def cb_subbots_add(call: CallbackQuery, state: FSMContext) -> None:
    settings = get_settings()
    if not settings.use_webhook or not settings.webhook_base_url:
        await call.answer("Суб-боты доступны только в webhook-режиме.", show_alert=True)
        return
    await state.set_state(SubBotForm.waiting_token)
    await call.message.edit_text(
        "Пришлите токен суб-бота от @BotFather.\nОтмена: /subbots"
    )
    await call.answer()


@router.message(SubBotForm.waiting_token)
async def receive_token(message: Message, session: AsyncSession, state: FSMContext) -> None:
    await state.clear()
    token = (message.text or "").strip()
    if ":" not in token:
        await message.answer("Это не похоже на токен. Отменено. Откройте /subbots и попробуйте снова.")
        return
    ok, text = await subbot_manager.add_sub_bot(
        token=token,
        owner_id=message.from_user.id,
        settings=get_settings(),
        session=session,
    )
    await message.answer(text)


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
