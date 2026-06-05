from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message


class OwnerOnlyMiddleware(BaseMiddleware):
    def __init__(self, owner_ids: set[int]) -> None:
        self.owner_ids = owner_ids

    async def __call__(
        self,
        handler: Callable[[Any, dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if user is not None and user.id not in self.owner_ids:
            if isinstance(event, CallbackQuery):
                await event.answer("Доступ только для владельца.", show_alert=True)
            elif isinstance(event, Message):
                await event.answer("Доступ только для владельца.")
            return None
        return await handler(event, data)
