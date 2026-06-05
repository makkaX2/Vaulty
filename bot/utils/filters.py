from __future__ import annotations

from aiogram.types import Message

CONTENT_TYPE_LABELS = {
    "text": "Текст",
    "photo": "Фото",
    "video": "Видео",
    "video_note": "Кружки",
    "voice": "Голосовые",
    "audio": "Аудио",
    "document": "Документы",
    "sticker": "Стикеры",
    "animation": "GIF",
}


def detect_content_type(message: Message) -> str:
    if message.photo:
        return "photo"
    if message.video:
        return "video"
    if message.video_note:
        return "video_note"
    if message.voice:
        return "voice"
    if message.audio:
        return "audio"
    if message.animation:
        return "animation"
    if message.document:
        return "document"
    if message.sticker:
        return "sticker"
    return "text"


def extract_file_ref(message: Message, content_type: str) -> tuple[str | None, str | None]:
    if content_type == "photo" and message.photo:
        largest = message.photo[-1]
        return largest.file_id, largest.file_unique_id
    obj = getattr(message, content_type, None)
    if obj is None:
        return None, None
    return getattr(obj, "file_id", None), getattr(obj, "file_unique_id", None)


def is_view_once(message: Message) -> bool:
    for attr in ("photo", "video", "video_note", "voice"):
        obj = getattr(message, attr, None)
        if attr == "photo":
            continue
        if obj is not None and getattr(obj, "ttl_seconds", None):
            return True
    return False


def filter_allows(filters: dict, content_type: str) -> bool:
    return bool(filters.get(content_type, True))
