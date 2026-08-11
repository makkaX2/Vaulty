from __future__ import annotations

from aiogram import F, Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db import repo
from bot.keyboards.inline import (
    TOGGLE_FIELDS,
    back_menu,
    filters_menu,
    main_menu,
)
from bot.utils.filters import CONTENT_TYPE_LABELS
from bot.utils.text import safe

router = Router(name="settings")

DEST_CYCLE = ["channel", "pm"]


@router.callback_query(F.data == "menu:main")
async def open_main(call: CallbackQuery, session: AsyncSession) -> None:
    settings = await repo.get_or_create_settings(session, call.from_user.id)
    await call.message.edit_text("⚙️ Настройки бота:", reply_markup=main_menu(settings))
    await call.answer()


@router.callback_query(F.data.startswith("toggle:"))
async def toggle_field(call: CallbackQuery, session: AsyncSession) -> None:
    field = call.data.split(":", 1)[1]
    settings = await repo.get_or_create_settings(session, call.from_user.id)
    if field in TOGGLE_FIELDS:
        setattr(settings, field, not getattr(settings, field))
        await session.flush()
    await call.message.edit_reply_markup(reply_markup=main_menu(settings))
    await call.answer("Сохранено")


@router.callback_query(F.data == "dest:cycle")
async def cycle_destination(call: CallbackQuery, session: AsyncSession) -> None:
    settings = await repo.get_or_create_settings(session, call.from_user.id)
    idx = DEST_CYCLE.index(settings.destination) if settings.destination in DEST_CYCLE else 0
    settings.destination = DEST_CYCLE[(idx + 1) % len(DEST_CYCLE)]
    await session.flush()
    await call.message.edit_reply_markup(reply_markup=main_menu(settings))
    await call.answer(f"Назначение: {settings.destination}")


@router.callback_query(F.data == "filters:open")
async def open_filters(call: CallbackQuery, session: AsyncSession) -> None:
    settings = await repo.get_or_create_settings(session, call.from_user.id)
    await call.message.edit_text("🎛 Какие типы контента сохранять:", reply_markup=filters_menu(settings))
    await call.answer()


@router.callback_query(F.data.startswith("filter:"))
async def toggle_filter(call: CallbackQuery, session: AsyncSession) -> None:
    key = call.data.split(":", 1)[1]
    if key not in CONTENT_TYPE_LABELS:
        await call.answer("Неизвестный тип", show_alert=True)
        return
    settings = await repo.get_or_create_settings(session, call.from_user.id)
    filters = dict(settings.content_filters or {})
    filters[key] = not filters.get(key, True)
    settings.content_filters = filters
    await session.flush()
    await call.message.edit_reply_markup(reply_markup=filters_menu(settings))
    await call.answer("Сохранено")


@router.callback_query(F.data == "conns:open")
async def open_connections(call: CallbackQuery, session: AsyncSession) -> None:
    conns = await repo.list_business_connections(session, call.from_user.id)
    if not conns:
        text = "Нет активных бизнес-подключений.\nСм. /help как подключить бота к аккаунту."
    else:
        rows = []
        for conn in conns:
            state = "вкл" if conn.is_enabled else "выкл"
            rows.append(f"• <code>{safe(conn.connection_id)}</code> — {state}")
        text = "🔗 <b>Подключения:</b>\n" + "\n".join(rows)
    await call.message.edit_text(text, reply_markup=back_menu())
    await call.answer()
