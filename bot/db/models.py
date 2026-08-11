from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from bot.db.base import Base

DEFAULT_FILTERS = {
    "text": True,
    "photo": True,
    "video": True,
    "video_note": True,
    "voice": True,
    "audio": True,
    "document": True,
    "sticker": True,
    "animation": True,
}


class User(Base):
    __tablename__ = "users"

    tg_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    # Legacy schema field retained so existing databases can still insert new users.
    is_owner: Mapped[bool] = mapped_column(Boolean, default=False)
    consented: Mapped[bool] = mapped_column(Boolean, default=False)
    consented_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class BusinessConn(Base):
    __tablename__ = "business_connections"

    connection_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    owner_tg_id: Mapped[int] = mapped_column(BigInteger, index=True)
    user_chat_id: Mapped[int] = mapped_column(BigInteger)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    rights: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class BotSettings(Base):
    __tablename__ = "bot_settings"

    owner_tg_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)

    save_messages: Mapped[bool] = mapped_column(Boolean, default=True)
    save_media: Mapped[bool] = mapped_column(Boolean, default=True)
    capture_edited: Mapped[bool] = mapped_column(Boolean, default=True)
    capture_deleted: Mapped[bool] = mapped_column(Boolean, default=True)
    # Legacy schema field; current Bot API does not expose a reliable direct view-once flag.
    download_view_once: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_on_delete: Mapped[bool] = mapped_column(Boolean, default=True)

    onboarding_done: Mapped[bool] = mapped_column(Boolean, default=False)

    destination: Mapped[str] = mapped_column(String(16), default="pm")
    archive_chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    content_filters: Mapped[dict] = mapped_column(JSON, default=lambda: dict(DEFAULT_FILTERS))

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class SavedItem(Base):
    __tablename__ = "saved_items"
    __table_args__ = (Index("ix_saved_items_owner_source", "owner_tg_id", "source_chat_id", "source_msg_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    business_connection_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    owner_tg_id: Mapped[int] = mapped_column(BigInteger, index=True)

    source_chat_id: Mapped[int] = mapped_column(BigInteger, index=True)
    source_msg_id: Mapped[int] = mapped_column(BigInteger, index=True)
    from_user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    from_name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    direction: Mapped[str] = mapped_column(String(8), default="incoming")

    content_type: Mapped[str] = mapped_column(String(32), default="text")
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_unique_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    archive_chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    archive_msg_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    is_view_once: Mapped[bool] = mapped_column(Boolean, default=False)
    is_edited: Mapped[bool] = mapped_column(Boolean, default=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class SubBot(Base):
    __tablename__ = "sub_bots"

    bot_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    # Kept for compatibility with existing databases; managed tokens are never persisted.
    token: Mapped[str] = mapped_column(String(128), default="")
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    owner_id: Mapped[int] = mapped_column(BigInteger, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
