from __future__ import annotations

import time
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject
from sqlalchemy import select

from bot.common import format_text
from bot.data.strings import tr
from bot.db.models import User

processing_users: set[int] = set()
notice_ts: dict[int, float] = {}


class DbSessionMiddleware(BaseMiddleware):
    def __init__(self, session_pool):
        super().__init__()
        self.session_pool = session_pool

    async def __call__(self, handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]], event: TelegramObject, data: dict[str, Any]) -> Any:
        async with self.session_pool() as session:
            data["session"] = session
            data["db_session"] = session
            return await handler(event, data)


class LockMiddleware(BaseMiddleware):
    def __init__(self, session_pool):
        super().__init__()
        self.session_pool = session_pool

    async def __call__(self, handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]], event: TelegramObject, data: dict[str, Any]) -> Any:
        user_obj = getattr(event, "from_user", None)
        tg_id = getattr(user_obj, "id", None)
        if tg_id is None:
            return await handler(event, data)
        if tg_id in processing_users:
            lang = "ru"
            async with self.session_pool() as session:
                result = await session.execute(select(User).where(User.tg_id == tg_id))
                user = result.scalar_one_or_none()
                if user:
                    lang = user.language or "ru"
            text = format_text(tr(lang, "request_in_progress"))
            if isinstance(event, CallbackQuery):
                await event.answer(text, show_alert=True)
            elif isinstance(event, Message):
                now = time.monotonic()
                if now - notice_ts.get(tg_id, 0.0) >= 3:
                    notice_ts[tg_id] = now
                    await event.answer(text)
            return None
        processing_users.add(tg_id)
        try:
            return await handler(event, data)
        finally:
            processing_users.discard(tg_id)
