from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command

from bot.legacy.economy_handlers import (
    cb_back_to_limit,
    cb_back_to_tasks,
    cb_back_to_upgrade,
    cb_buy_menu,
    cb_buy_messages,
    cb_buy_messages_stars,
    cb_buy_quick5,
    cb_buy_quick5_back,
    cb_buy_quick_dynamic,
    cb_buy_tokens,
    cb_buy_tokens_stars,
    cb_buy_method,
    cb_check_sub,
    cb_close_menu,
    cb_gift,
    cb_gift_back_menu,
    cb_pay_crypto_pack,
    cb_pay_method,
    cb_pay_stars_pack,
    cb_refund,
    cb_show_ref,
    cb_style_set,
    cb_tasks,
    cb_upgrade,
    cb_upgrade_tab,
    cmd_gift,
    cmd_limit,
    pre_checkout_handler,
    successful_payment_handler,
)

router = Router()

router.message.register(cmd_limit, Command("status", ignore_case=True))
router.callback_query.register(cb_back_to_limit, F.data == "back_to_limit")
router.callback_query.register(cb_close_menu, F.data == "close_menu")
router.callback_query.register(cb_upgrade, F.data == "upgrade")
router.callback_query.register(cb_back_to_upgrade, F.data == "back_to_upgrade")
router.callback_query.register(cb_upgrade_tab, F.data.startswith("upgrade_tab:"))
router.callback_query.register(cb_buy_menu, F.data == "buy_menu")
router.callback_query.register(cb_buy_tokens, F.data == "buy_tokens")
router.callback_query.register(cb_buy_messages, F.data == "buy_messages")
router.callback_query.register(cb_buy_tokens_stars, F.data.startswith("buy_tokens_"))
router.callback_query.register(cb_buy_quick5, F.data.startswith("buy_quick5:"))
router.callback_query.register(cb_buy_quick5_back, F.data.startswith("buy_quick5_back:"))
router.callback_query.register(cb_buy_messages_stars, F.data.startswith("buy_msg_"))
router.callback_query.register(cb_pay_stars_pack, F.data.startswith("pay_stars:"))
router.callback_query.register(cb_pay_crypto_pack, F.data.startswith("pay_crypto:"))
router.pre_checkout_query.register(pre_checkout_handler)
router.message.register(successful_payment_handler, F.successful_payment)
router.callback_query.register(cb_pay_method, F.data.startswith("pay:"))
router.callback_query.register(cb_buy_method, F.data.startswith("buy:"))
router.callback_query.register(cb_tasks, F.data == "tasks")
router.callback_query.register(cb_refund, F.data == "refund")
router.callback_query.register(cb_check_sub, F.data == "check_sub")
router.callback_query.register(cb_show_ref, F.data == "show_ref")
router.callback_query.register(cb_back_to_tasks, F.data == "back_to_tasks")
router.message.register(cmd_gift, Command("treat", ignore_case=True))
router.callback_query.register(cb_gift, F.data.startswith("gift:"))
router.callback_query.register(cb_gift_back_menu, F.data == "gift_back_menu")
router.callback_query.register(cb_buy_quick_dynamic, F.data.startswith("buy_quick_dynamic:"))
router.callback_query.register(cb_style_set, F.data.startswith("style:"))
