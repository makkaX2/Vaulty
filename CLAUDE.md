# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Что это

Публичный мультиарендный Telegram **Business**-бот (Vaultly, `@vaultlyrobot`): сохраняет
медиа/сообщения из личных чатов подключённого аккаунта, ловит view-once и удаления. Ядро —
официальный Bot API через Business connection (без userbot), `aiogram` 3.x.

## Команды

```bash
# Локальная разработка
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env            # заполнить BOT_TOKEN; для локалки можно DATABASE_URL=sqlite+aiosqlite:///data/bot.db
.venv/bin/python -m bot

# Docker (БД внешняя, задаётся через DATABASE_URL)
docker compose up --build
```

Автотестов нет. Проверка — разовыми smoke-скриптами против SQLite, например:

```bash
BOT_TOKEN=dummy OWNER_IDS=1 .venv/bin/python -c "
import asyncio
from bot.db.base import setup_engine, init_db, get_sessionmaker
from bot.db import repo
async def main():
    setup_engine('sqlite+aiosqlite:///data/t.db'); await init_db()
    async with get_sessionmaker()() as s:
        ...  # вызвать функции repo/capture и проверить результат
asyncio.run(main())
"
```

## Архитектура (большая картина)

- **Точка входа `bot/__main__.py`** выбирает режим по `USE_WEBHOOK`:
  - `false` — polling, **только основной бот** (суб-боты и веб недоступны).
  - `true` — aiohttp-сервер: webhook основного бота, `TokenBasedRequestHandler` для раздачи
    апдейтов суб-ботов, и (если `WEB_ENABLED`) статика `web/` на `/` + `GET /api/stats`.
- **Суб-боты — нативные Managed Bots (Bot API 9.6).** Юзер создаёт бота по deep-link
  `t.me/newbot/{manager}/{suggested}`; приходит апдейт `managed_bot` (`ManagedBotUpdated`:
  `user`+`bot_user`), токен берётся через `bot.get_managed_bot_token(user_id=bot_user.id)` и
  бот сам ставит ему webhook (`handlers/subbots.py` + `services/subbot_manager.register_managed_bot`).
  Требует у @BotFather **Bot Management Mode** на главном боте. `/addbot <token>` — ручной фолбэк.
- **Захват контента** — весь смысл проекта в `bot/handlers/business.py` (4 апдейта:
  `business_connection`, `business_message`, `edited_business_message`,
  `deleted_business_messages`) → `bot/services/capture.py`.
- **Модель хранения (важно):** медиа НЕ хранится на сервере. Байты качаются в память и
  перезаливаются в **архив пользователя** (его личка с ботом или его канал). В БД — только
  указатели/метаданные (`SavedItem`). Текст в архив НЕ пересылается — лежит только в БД
  (ищется через `/search`, восстанавливается при удалении). Дедуп медиа по `file_unique_id`.
- **View-once** ловится двумя путями: немедленным скачиванием при получении и через
  `reply_to_message` (ответ на одноразовое содержит медиа).
- **Мультиаренда:** настройки и архив per-user, ключ — `tg_id` владельца подключения
  (`BotSettings.owner_tg_id`). `OWNER_IDS` — только служебные/админские команды, не ограничение.
  `BusinessConn` связывает `business_connection_id` → владелец и `user_chat_id`.
- **Слои:** `handlers/` (роутеры, собираются в `handlers/__init__.build_router`),
  `services/` (логика: `capture`, `subbot_manager`, `stats`, `userbot`),
  `db/` (`base` — движок/`init_db`, `models`, `repo` — все запросы),
  `middlewares/` (`db` — сессия на апдейт + commit, `logging`), `keyboards/`, `utils/`.
- **Онбординг** — FSM-мастер в `handlers/onboarding.py` (`/start`): согласие → что сохранять →
  куда → готово, с «Назад». Флаг завершения — `BotSettings.onboarding_done`.

## Гнущиеся места / гочи

- **Миграций нет.** `init_db()` делает только `create_all` — НОВЫЕ КОЛОНКИ в существующих
  таблицах не применятся к уже развёрнутой БД. При изменении схемы либо пересоздавай БД, либо
  добавляй ручной `ALTER TABLE` (учитывай Postgres и SQLite).
- **БД абстрагирована (Postgres на Dokploy / SQLite локально).** `DATABASE_URL` нормализуется
  в `config.py`: `postgres://` и `postgresql://` → `postgresql+asyncpg://`. Не использовать
  SQLite-специфику (был FTS5 — заменён на кросс-СУБД `ILIKE` в `repo.search_saved`).
- **Datetime — naive UTC.** Колонки `TIMESTAMP WITHOUT TIME ZONE`; tz-aware значение роняет
  asyncpg. Сохранять `datetime.now(timezone.utc).replace(tzinfo=None)`.
- **Конфиг:** пустые строки опциональных env (`TG_API_ID`, `WEBHOOK_SECRET` и др.) → `None`
  (валидатор `_empty_to_none`), иначе падает на старте. `OWNER_IDS` — CSV. Инфраструктура —
  в env (один раз), всё пользовательское — в БД (без редеплоя).
- **Polling = один инстанс на токен.** Два процесса с одним `BOT_TOKEN` дают
  `TelegramConflictError`. У @BotFather должен быть включён **Business Mode**, иначе
  бизнес-апдейты не приходят.
- **`/api/stats`** отдаёт только агрегаты (без ID/имён); `users_total`, `saved_total`,
  `media_total`, `deleted_total`, `db_size_*`. Сайт `web/` потребляет их (`data-stat` атрибуты).
- **Userbot** (`services/userbot/`) — отложенный опциональный модуль (Telethon), по умолчанию
  выключен (`USERBOT_ENABLED=false`).
