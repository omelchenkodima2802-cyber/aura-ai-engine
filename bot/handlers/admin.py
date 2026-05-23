from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command

from bot.legacy.economy_handlers import (
    cb_admin_give50,
    cb_admin_reset_fsm,
    cb_admin_toggle_ban,
    cb_moderate_approve,
    cb_moderate_delete,
    cmd_add_limit,
    cmd_admin_help,
    cmd_ban,
    cmd_broadcast,
    cmd_give,
    cmd_inspect,
    cmd_logs,
    cmd_moderate,
    cmd_promo,
    cmd_reset_fsm,
    cmd_set_plan,
    cmd_stats,
    cmd_support,
    cmd_unban,
    cmd_user_dossier,
)
from bot.legacy.game_handlers import cmd_reset_plan

router = Router()

router.message.register(cmd_stats, Command("stats"))
router.message.register(cmd_inspect, Command("inspect"))
router.message.register(cmd_support, Command("support"))
router.message.register(cmd_moderate, Command("moderate"))
router.message.register(cmd_promo, Command("promo"))
router.message.register(cmd_reset_fsm, Command("reset_fsm"))
router.callback_query.register(cb_moderate_approve, F.data.startswith("moderate_approve:"))
router.callback_query.register(cb_moderate_delete, F.data.startswith("moderate_delete:"))

# Restored staff tools from the last working codebase.
router.message.register(cmd_give, Command("give"))
router.message.register(cmd_add_limit, Command("add_limit"))
router.message.register(cmd_set_plan, Command("set_plan"))
router.message.register(cmd_reset_plan, Command("reset_plan"))
router.message.register(cmd_ban, Command("ban"))
router.message.register(cmd_unban, Command("unban"))
router.message.register(cmd_user_dossier, Command("user"))
router.message.register(cmd_broadcast, Command("broadcast"))
router.message.register(cmd_admin_help, Command("admin_help"))
router.message.register(cmd_logs, Command("logs"))
router.callback_query.register(cb_admin_toggle_ban, F.data.startswith("admin_toggle_ban:"))
router.callback_query.register(cb_admin_give50, F.data.startswith("admin_give50:"))
router.callback_query.register(cb_admin_reset_fsm, F.data.startswith("admin_reset_fsm:"))
