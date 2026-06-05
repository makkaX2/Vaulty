from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.db.models import BotSettings
from bot.utils.filters import CONTENT_TYPE_LABELS

TOGGLE_FIELDS = {
    "save_messages": "Сохранять текст",
    "save_media": "Сохранять медиа",
    "capture_edited": "Ловить правки",
    "capture_deleted": "Ловить удаления",
    "download_view_once": "Скачивать одноразовые",
    "notify_on_delete": "Уведомлять об удалении",
}


def _mark(value: bool) -> str:
    return "✅" if value else "❌"


def main_menu(settings: BotSettings) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for field, label in TOGGLE_FIELDS.items():
        value = getattr(settings, field)
        builder.row(
            InlineKeyboardButton(
                text=f"{_mark(value)} {label}",
                callback_data=f"toggle:{field}",
            )
        )
    dest_label = {"channel": "Канал-архив", "pm": "В личку боту"}.get(
        settings.destination, settings.destination
    )
    builder.row(
        InlineKeyboardButton(text=f"📦 Куда: {dest_label}", callback_data="dest:cycle")
    )
    builder.row(
        InlineKeyboardButton(text="🎛 Фильтры типов", callback_data="filters:open"),
        InlineKeyboardButton(text="🔗 Подключения", callback_data="conns:open"),
    )
    builder.row(InlineKeyboardButton(text="🤖 Суб-боты", callback_data="subbots:open"))
    builder.row(InlineKeyboardButton(text="🧭 Перенастроить", callback_data="ob:start"))
    return builder.as_markup()


_CANCEL = InlineKeyboardButton(text="✖️ Отмена", callback_data="ob:cancel")


def ob_consent_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="✅ Принять и продолжить", callback_data="ob:consent"))
    builder.row(_CANCEL)
    return builder.as_markup()


def ob_save_kb(settings: BotSettings) -> InlineKeyboardMarkup:
    fields = {
        "save_media": "Медиа",
        "save_messages": "Текст",
        "capture_edited": "Правки",
        "capture_deleted": "Удаления",
        "download_view_once": "Одноразовые",
    }
    builder = InlineKeyboardBuilder()
    for field, label in fields.items():
        value = getattr(settings, field)
        builder.row(
            InlineKeyboardButton(text=f"{_mark(value)} {label}", callback_data=f"ob:toggle:{field}")
        )
    builder.row(
        InlineKeyboardButton(text="⬅️ Назад", callback_data="ob:back:consent"),
        InlineKeyboardButton(text="Далее ▶️", callback_data="ob:to_dest"),
    )
    builder.row(_CANCEL)
    return builder.as_markup()


def ob_dest_kb(settings: BotSettings) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    pm = _mark(settings.destination == "pm")
    ch = _mark(settings.destination == "channel")
    builder.row(InlineKeyboardButton(text=f"{pm} 📥 Личка с ботом", callback_data="ob:dest:pm"))
    builder.row(InlineKeyboardButton(text=f"{ch} 📢 Свой канал", callback_data="ob:dest:channel"))
    builder.row(
        InlineKeyboardButton(text="⬅️ Назад", callback_data="ob:back:save"),
        InlineKeyboardButton(text="Далее ▶️", callback_data="ob:to_finish"),
    )
    builder.row(_CANCEL)
    return builder.as_markup()


def ob_finish_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="✅ Готово", callback_data="ob:finish"))
    builder.row(InlineKeyboardButton(text="⬅️ Назад", callback_data="ob:back:dest"))
    return builder.as_markup()


def filters_menu(settings: BotSettings) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    filters = settings.content_filters or {}
    for key, label in CONTENT_TYPE_LABELS.items():
        value = bool(filters.get(key, True))
        builder.row(
            InlineKeyboardButton(
                text=f"{_mark(value)} {label}",
                callback_data=f"filter:{key}",
            )
        )
    builder.row(InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:main"))
    return builder.as_markup()


def back_menu() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:main"))
    return builder.as_markup()
