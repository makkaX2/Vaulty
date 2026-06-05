from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db import repo
from bot.handlers.onboarding import CHANNEL_PROMPT, Onboarding
from bot.utils.text import safe

router = Router(name="start")

HELP_TEXT = (
    "<b>Business Saver Bot</b>\n\n"
    "Сохраняю контент из личных чатов подключённого бизнес-аккаунта: медиа, "
    "одноразовые фото/видео, правки и удалённые сообщения. Копии — в ваш архив.\n\n"
    "<b>Как подключить:</b>\n"
    "1. В приложении: Настройки → Telegram для бизнеса → Чат-боты → выберите этого бота.\n"
    "2. Выдайте права (чтение и удаление сообщений).\n\n"
    "Команды:\n"
    "/start — настройки / мастер\n"
    "/status — список подключений\n"
    "/setchannel — сохранять в свой канал\n"
    "/usepm — сохранять в личку со мной\n"
    "/search — поиск по архиву\n"
    "/stats — статистика\n"
    "/subbots — суб-боты\n"
    "/help — справка"
)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(HELP_TEXT)


@router.message(Command("status"))
async def cmd_status(message: Message, session: AsyncSession) -> None:
    conns = await repo.list_business_connections(session, message.from_user.id)
    if not conns:
        await message.answer("Нет активных бизнес-подключений. См. /help как подключить.")
        return
    lines = ["<b>Бизнес-подключения:</b>"]
    for conn in conns:
        state = "включено" if conn.is_enabled else "выключено"
        can_read = bool((conn.rights or {}).get("can_read_messages"))
        lines.append(
            f"• <code>{safe(conn.connection_id)}</code> — {state}, "
            f"чтение: {'да' if can_read else 'нет'}"
        )
    await message.answer("\n".join(lines))


@router.message(Command("setchannel"))
async def cmd_setchannel(message: Message, state: FSMContext) -> None:
    await state.set_state(Onboarding.waiting_channel)
    await message.answer(CHANNEL_PROMPT)


@router.message(Command("usepm"))
async def cmd_usepm(message: Message, session: AsyncSession) -> None:
    settings = await repo.get_or_create_settings(session, message.from_user.id)
    settings.destination = "pm"
    await message.answer("Готово. Копии будут приходить в эту личку.")
