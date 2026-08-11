from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from aiogram import Dispatcher

from bot.services.subbot_manager import SubBotRequestHandler


@pytest.mark.asyncio
async def test_subbot_webhook_rejects_bad_secret_before_database_or_api_access() -> None:
    sessionmaker = Mock()
    manager_bot = AsyncMock()
    handler = SubBotRequestHandler(Dispatcher(), sessionmaker, "expected-secret", manager_bot)
    request = SimpleNamespace(headers={}, match_info={"bot_id": "123"})

    response = await handler.handle(request)

    assert response.status == 401
    sessionmaker.assert_not_called()
    manager_bot.get_managed_bot_token.assert_not_awaited()
