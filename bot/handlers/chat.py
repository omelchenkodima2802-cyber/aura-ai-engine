from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command

from bot.legacy.game_handlers import (
    MemoryInputStates,
    cb_check_subscription,
    cb_gallery_page,
    cb_gallery_unlock_next,
    cb_help_back_to_chat,
    cb_language_set,
    cb_memory_add,
    cb_memory_back_chat,
    cb_memory_delete,
    cb_memory_edit,
    cb_memory_input_cancel,
    cb_memory_menu_refresh,
    cb_memory_pick,
    cb_memory_pin,
    cb_my_ref_link,
    cb_notebook_back_to_chat,
    cb_notebook_close,
    cb_notebook_discuss,
    cb_notebook_prev,
    cb_reward_ignore,
    cb_reward_payout,
    cmd_help,
    cmd_image,
    cmd_language,
    cmd_memory,
    cmd_notebook,
    on_message,
    on_memory_add_input,
    on_memory_edit_input,
)

router = Router()

router.message.register(cmd_memory, Command("mind", ignore_case=True))
router.message.register(cmd_notebook, Command("secret", ignore_case=True))
router.callback_query.register(cb_notebook_prev, F.data.startswith("notebook_prev:"))
router.callback_query.register(cb_notebook_back_to_chat, F.data == "notebook_back_to_chat")
router.callback_query.register(cb_notebook_close, F.data == "notebook_close")
router.callback_query.register(cb_notebook_discuss, F.data == "notebook_discuss")
router.callback_query.register(cb_memory_menu_refresh, F.data == "memory_menu_refresh")
router.callback_query.register(cb_memory_pin, F.data == "memory_pin")
router.callback_query.register(cb_memory_delete, F.data == "memory_delete")
router.callback_query.register(cb_memory_edit, F.data == "memory_edit")
router.callback_query.register(cb_memory_add, F.data == "memory_add")
router.callback_query.register(cb_memory_pick, F.data.startswith("memory_pick:"))
router.callback_query.register(cb_memory_input_cancel, F.data == "memory_input_cancel")
router.callback_query.register(cb_memory_back_chat, F.data == "memory_back_chat")
router.message.register(on_memory_add_input, MemoryInputStates.adding_fact, F.text)
router.message.register(on_memory_edit_input, MemoryInputStates.editing_fact, F.text)
router.callback_query.register(cb_my_ref_link, F.data == "my_ref_link")
router.callback_query.register(cb_check_subscription, F.data == "check_subscription")
router.message.register(cmd_image, Command("snap", ignore_case=True))
router.callback_query.register(cb_gallery_page, F.data.startswith("gallery_page:"))
router.callback_query.register(cb_gallery_unlock_next, F.data == "gallery_unlock_next")
router.message.register(cmd_language, Command("language"))
router.callback_query.register(cb_language_set, F.data.startswith("lang_set:"))
router.message.register(cmd_help, Command("guide", ignore_case=True))
router.callback_query.register(cb_reward_ignore, F.data == "reward:ignore")
router.callback_query.register(cb_reward_payout, F.data.startswith("reward:"))
router.callback_query.register(cb_help_back_to_chat, F.data == "help_back_to_chat")
router.message.register(on_message, F.text)
