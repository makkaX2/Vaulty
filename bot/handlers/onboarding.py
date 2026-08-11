from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db import repo
from bot.keyboards.inline import (
    main_menu,
    ob_consent_kb,
    ob_dest_kb,
    ob_finish_kb,
    ob_save_kb,
)

logger = logging.getLogger("bot.onboarding")
router = Router(name="onboarding")

ONBOARDING_TOGGLE_FIELDS = {
    "save_media",
    "save_messages",
    "capture_edited",
    "capture_deleted",
}

CONSENT_TEXT = (
    "<b>Добро пожаловать!</b>\n\n"
    "Я сохраняю контент из личных чатов вашего бизнес-аккаунта: медиа, одноразовые "
    "фото/видео, правки и удалённые сообщения. Копии складываю в <b>ваш</b> архив "
    "(ваша личка со мной или ваш канал) — на моём сервере сами файлы не хранятся, "
    "только указатели.\n\n"
    "⚠️ Сохраняются и входящие сообщения от собеседников. Ответственность за законность "
    "использования — на вас.\n\n"
    "Нажимая «Принять», вы соглашаетесь с этим."
)

SAVE_TEXT = "<b>Шаг 2/4 — Что сохранять</b>\nВключите нужные типы и нажмите «Далее»."
DEST_TEXT = (
    "<b>Шаг 3/4 — Куда сохранять</b>\n"
    "📥 <b>Личка со мной</b> — по умолчанию, ничего настраивать не нужно.\n"
    "📢 <b>Свой канал</b> — пришлю инструкцию (нужно сделать меня админом канала)."
)
CHANNEL_PROMPT = (
    "Перешлите сюда любое сообщение из вашего канала.\nЯ должен быть <b>администратором</b> этого канала."
)


class Onboarding(StatesGroup):
    waiting_channel = State()


def _finish_text(settings) -> str:
    dest = "ваш канал" if settings.destination == "channel" and settings.archive_chat_id else "личка со мной"
    flags = []
    if settings.save_media:
        flags.append("медиа")
    if settings.save_messages:
        flags.append("текст")
    if settings.capture_edited:
        flags.append("правки")
    if settings.capture_deleted:
        flags.append("удаления")
    return (
        "<b>Шаг 4/4 — Готово</b>\n\n"
        f"Сохраняю: {', '.join(flags) or '—'}\n"
        f"Куда: {dest}\n\n"
        "Дальше подключите меня к аккаунту: Настройки → Telegram для бизнеса → Чат-боты."
    )


@router.message(CommandStart())
async def cmd_start(message: Message, session: AsyncSession, state: FSMContext) -> None:
    await state.clear()
    await repo.get_or_create_user(session, message.from_user.id)
    settings = await repo.get_or_create_settings(session, message.from_user.id)
    if settings.onboarding_done:
        await message.answer("⚙️ Настройки:", reply_markup=main_menu(settings))
    else:
        await message.answer(CONSENT_TEXT, reply_markup=ob_consent_kb())


@router.callback_query(F.data == "ob:start")
async def ob_restart(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await call.message.edit_text(CONSENT_TEXT, reply_markup=ob_consent_kb())
    await call.answer()


@router.callback_query(F.data == "ob:cancel")
async def ob_cancel(call: CallbackQuery, session: AsyncSession, state: FSMContext) -> None:
    await state.clear()
    settings = await repo.get_or_create_settings(session, call.from_user.id)
    await call.message.edit_text("Отменено. ⚙️ Настройки:", reply_markup=main_menu(settings))
    await call.answer()


@router.callback_query(F.data == "ob:consent")
async def ob_consent(call: CallbackQuery, session: AsyncSession) -> None:
    await repo.set_consent(session, call.from_user.id)
    settings = await repo.get_or_create_settings(session, call.from_user.id)
    await call.message.edit_text(SAVE_TEXT, reply_markup=ob_save_kb(settings))
    await call.answer()


@router.callback_query(F.data == "ob:back:consent")
async def ob_back_consent(call: CallbackQuery) -> None:
    await call.message.edit_text(CONSENT_TEXT, reply_markup=ob_consent_kb())
    await call.answer()


@router.callback_query(F.data.startswith("ob:toggle:"))
async def ob_toggle(call: CallbackQuery, session: AsyncSession) -> None:
    field = call.data.split(":", 2)[2]
    settings = await repo.get_or_create_settings(session, call.from_user.id)
    if field in ONBOARDING_TOGGLE_FIELDS:
        setattr(settings, field, not getattr(settings, field))
        await session.flush()
    await call.message.edit_reply_markup(reply_markup=ob_save_kb(settings))
    await call.answer("Сохранено")


@router.callback_query(F.data == "ob:to_dest")
async def ob_to_dest(call: CallbackQuery, session: AsyncSession) -> None:
    settings = await repo.get_or_create_settings(session, call.from_user.id)
    await call.message.edit_text(DEST_TEXT, reply_markup=ob_dest_kb(settings))
    await call.answer()


@router.callback_query(F.data == "ob:back:save")
async def ob_back_save(call: CallbackQuery, session: AsyncSession, state: FSMContext) -> None:
    await state.clear()
    settings = await repo.get_or_create_settings(session, call.from_user.id)
    await call.message.edit_text(SAVE_TEXT, reply_markup=ob_save_kb(settings))
    await call.answer()


@router.callback_query(F.data == "ob:dest:pm")
async def ob_dest_pm(call: CallbackQuery, session: AsyncSession, state: FSMContext) -> None:
    await state.clear()
    settings = await repo.get_or_create_settings(session, call.from_user.id)
    settings.destination = "pm"
    await session.flush()
    await call.message.edit_text(DEST_TEXT, reply_markup=ob_dest_kb(settings))
    await call.answer("Назначение: личка")


@router.callback_query(F.data == "ob:dest:channel")
async def ob_dest_channel(call: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(Onboarding.waiting_channel)
    await call.message.edit_text(CHANNEL_PROMPT)
    await call.answer()


@router.message(Onboarding.waiting_channel)
async def ob_receive_channel(message: Message, bot: Bot, session: AsyncSession, state: FSMContext) -> None:
    chat_id = _extract_forward_chat_id(message)
    if chat_id is None:
        await message.answer("Это не пересланное из канала сообщение. Перешлите пост из вашего канала.")
        return
    try:
        member = await bot.get_chat_member(chat_id, (await bot.me()).id)
        if member.status not in ("administrator", "creator"):
            await message.answer("Я не админ в этом канале. Добавьте меня админом и перешлите снова.")
            return
    except Exception:
        await message.answer("Не удалось проверить канал. Убедитесь, что я добавлен в него админом.")
        return

    settings = await repo.get_or_create_settings(session, message.from_user.id)
    settings.destination = "channel"
    settings.archive_chat_id = chat_id
    await session.flush()
    await state.clear()
    await message.answer("✅ Канал привязан.", reply_markup=ob_dest_kb(settings))


@router.callback_query(F.data == "ob:to_finish")
async def ob_to_finish(call: CallbackQuery, session: AsyncSession, state: FSMContext) -> None:
    await state.clear()
    settings = await repo.get_or_create_settings(session, call.from_user.id)
    await call.message.edit_text(_finish_text(settings), reply_markup=ob_finish_kb())
    await call.answer()


@router.callback_query(F.data == "ob:back:dest")
async def ob_back_dest(call: CallbackQuery, session: AsyncSession) -> None:
    settings = await repo.get_or_create_settings(session, call.from_user.id)
    await call.message.edit_text(DEST_TEXT, reply_markup=ob_dest_kb(settings))
    await call.answer()


@router.callback_query(F.data == "ob:finish")
async def ob_finish(call: CallbackQuery, session: AsyncSession, state: FSMContext) -> None:
    await state.clear()
    settings = await repo.get_or_create_settings(session, call.from_user.id)
    settings.onboarding_done = True
    await session.flush()
    await call.message.edit_text("✅ Настройка завершена.")
    await call.message.answer("⚙️ Настройки:", reply_markup=main_menu(settings))
    await call.answer()


def _extract_forward_chat_id(message: Message) -> int | None:
    origin = getattr(message, "forward_origin", None)
    if origin is not None:
        chat = getattr(origin, "chat", None)
        if chat is not None and chat.type == "channel":
            return chat.id
    if message.forward_from_chat is not None and message.forward_from_chat.type == "channel":
        return message.forward_from_chat.id
    return None
