from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import CommandStart
from bot.legacy.game_handlers import cb_age_accept, cmd_start

router = Router()

router.message.register(cmd_start, CommandStart())
router.callback_query.register(cb_age_accept, F.data == "age_accept")
