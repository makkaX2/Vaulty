from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.services import stats as stats_service
from bot.utils.filters import CONTENT_TYPE_LABELS

router = Router(name="stats")


@router.message(Command("stats"))
async def cmd_stats(message: Message, session: AsyncSession) -> None:
    data = await stats_service.owner_stats(session, message.from_user.id)
    lines = [
        "<b>📊 Ваша статистика</b>",
        f"Сохранено всего: <b>{data['total']}</b>",
        f"Медиа: <b>{data['media']}</b>",
        f"Удалённых (сохранены копии): <b>{data['deleted']}</b>",
    ]
    by_type = data.get("by_type") or {}
    if by_type:
        lines.append("")
        for ctype, count in sorted(by_type.items(), key=lambda x: -x[1]):
            label = CONTENT_TYPE_LABELS.get(ctype, ctype)
            lines.append(f"• {label}: {count}")
    await message.answer("\n".join(lines))
