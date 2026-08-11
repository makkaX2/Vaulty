# CLAUDE.md

Руководство для работы с репозиторием **Vaulty**.

## Назначение

Vaulty — публичный мультиарендный Telegram Business-бот на `aiogram` 3.x. Он сохраняет сообщения и
медиа из личных чатов подключённого аккаунта, обрабатывает правки и удаления и пересылает медиа в
личный Telegram-архив пользователя. Используется официальный Bot API; userbot-компонентов нет.

## Локальный запуск

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
cp .env.example .env
.venv/bin/python -m bot
```

Минимальная переменная — `BOT_TOKEN`. По умолчанию используется
`sqlite+aiosqlite:///data/bot.db` и polling.

Проверки:

```bash
.venv/bin/python -m ruff check .
.venv/bin/python -m pytest -q
```

## Архитектура

- `bot/__main__.py` — конфигурация Bot/Dispatcher, polling и aiohttp webhook.
- `bot/handlers/` — команды, onboarding и четыре типа Business updates.
- `bot/services/capture.py` — захват, дедупликация пересылок и восстановление удалённого.
- `bot/services/subbot_manager.py` — Telegram Managed Bots и безопасная webhook-маршрутизация по ID.
- `bot/db/models.py`, `bot/db/repo.py` — модели и tenant-scoped запросы.
- `bot/middlewares/` — транзакция БД на update и безопасное журналирование метаданных update.

Polling обслуживает основной бот. Webhook обязателен для Managed Bots. Главный endpoint —
`/webhook/main`, суб-боты — `/webhook/subbot/{bot_id}`; оба проверяют
`X-Telegram-Bot-Api-Secret-Token`.

## Инварианты безопасности

- Никогда не добавлять токены, пароли, приватные URI или содержимое `.env` в Git/логи.
- Не включать bot token в webhook URL. Managed tokens получать через `getManagedBotToken` и не хранить.
- Любой запрос к пользовательским данным обязан фильтровать по `owner_tg_id`/`owner_id`.
- Медиа может находиться только в памяти во время загрузки и пересылки; на диске оно не хранится.
- HTML пользовательского ввода экранировать через `bot.utils.text` и не обрезать готовую HTML-строку.
- Webhook-режим должен fail closed без HTTPS URL и валидного `WEBHOOK_SECRET`.

## Данные

`SavedItem` хранит текст, Telegram file IDs, метаданные и ссылки на сообщения архива. Повторное медиа
переиспользует уже загруженную архивную копию, но получает отдельную запись источника. Datetime в БД —
naive UTC для совместимости с asyncpg.

SQLite используется локально, PostgreSQL — в продакшене. `DATABASE_URL` с `postgres://` или
`postgresql://` нормализуется в `postgresql+asyncpg://`.

Автоматических миграций нет: `init_db()` выполняет только `create_all()`. Изменения схемы существующих
развёртываний требуют явной миграции.
