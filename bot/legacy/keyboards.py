from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from bot.legacy.utils import tr, get_lang_code

def build_inline_keyboard(rows: list[list[InlineKeyboardButton]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=rows)

def build_reply_keyboard(
    rows: list[list[KeyboardButton]],
    resize_keyboard: bool = True,
    one_time_keyboard: bool = True
) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=resize_keyboard,
        one_time_keyboard=one_time_keyboard,
    )

def kb_age_check() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Продолжить", callback_data="age_ok")]
    ])

def kb_limit_menu(user_or_lang="ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"🚀 {tr(user_or_lang, 'upgrade_plan')}", callback_data="upgrade")],
        [InlineKeyboardButton(text=tr(user_or_lang, "buy_tokens_messages"), callback_data="buy_menu")],
        [
            InlineKeyboardButton(text=tr(user_or_lang, "refund"), callback_data="refund"),
            InlineKeyboardButton(text=tr(user_or_lang, "tasks"), callback_data="tasks"),
        ],
        [InlineKeyboardButton(text=tr(user_or_lang, "close_menu"), callback_data="close_menu")],
    ])

def kb_upgrade(user_or_lang="ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Купить «Start» — 700 ⭐️", callback_data="buy:flirt")],
        [InlineKeyboardButton(text="Купить «Plus» — 1300 ⭐️", callback_data="buy:azart")],
        [InlineKeyboardButton(text="Купить «Pro» — 2600 ⭐️", callback_data="buy:soblazn")],
        [InlineKeyboardButton(text="Купить «Ultra» — 7500 ⭐️", callback_data="buy:owner")],
        [InlineKeyboardButton(text=tr(user_or_lang, "back"), callback_data="back_to_limit")],
    ])

def kb_buy_menu(user_or_lang="ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(user_or_lang, "buy_tokens_btn"), callback_data="buy_tokens")],
        [InlineKeyboardButton(text=tr(user_or_lang, "buy_messages_btn"), callback_data="buy_messages")],
        [InlineKeyboardButton(text=tr(user_or_lang, "back"), callback_data="back_to_limit")],
    ])

def kb_buy_tokens(user_or_lang="ru") -> InlineKeyboardMarkup:
    unit = tr(user_or_lang, "tokens_unit")
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=tr(user_or_lang, "pack_button", qty=25, unit=unit, price=99), callback_data="buy_tokens_25"),
            InlineKeyboardButton(text=tr(user_or_lang, "pack_button", qty=60, unit=unit, price=189), callback_data="buy_tokens_55"),
        ],
        [
            InlineKeyboardButton(text=tr(user_or_lang, "pack_button", qty=100, unit=unit, price=319), callback_data="buy_tokens_100"),
            InlineKeyboardButton(text=tr(user_or_lang, "pack_button", qty=220, unit=unit, price=579), callback_data="buy_tokens_220"),
        ],
        [InlineKeyboardButton(text=tr(user_or_lang, "pack_button", qty=550, unit=unit, price=999), callback_data="buy_tokens_550")],
        [InlineKeyboardButton(text=tr(user_or_lang, "back"), callback_data="buy_menu")],
    ])

def kb_buy_messages(user_or_lang="ru") -> InlineKeyboardMarkup:
    unit = tr(user_or_lang, "messages_unit")
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=tr(user_or_lang, "pack_button", qty=20, unit=unit, price=25), callback_data="buy_msg_20"),
            InlineKeyboardButton(text=tr(user_or_lang, "pack_button", qty=50, unit=unit, price=55), callback_data="buy_msg_50"),
        ],
        [
            InlineKeyboardButton(text=tr(user_or_lang, "pack_button", qty=100, unit=unit, price=90), callback_data="buy_msg_100"),
            InlineKeyboardButton(text=tr(user_or_lang, "pack_button", qty=200, unit=unit, price=170), callback_data="buy_msg_200"),
        ],
        [InlineKeyboardButton(text=tr(user_or_lang, "pack_button", qty=500, unit=unit, price=390), callback_data="buy_msg_500")],
        [InlineKeyboardButton(text=tr(user_or_lang, "back"), callback_data="buy_menu")],
    ])

def kb_tasks(channel_url: str, user_or_lang="ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(user_or_lang, "tasks_subscribe_btn"), url=channel_url)],
        [InlineKeyboardButton(text=tr(user_or_lang, "tasks_check_btn"), callback_data="check_sub")],
        [InlineKeyboardButton(text=tr(user_or_lang, "tasks_ref_btn"), callback_data="show_ref")],
        [InlineKeyboardButton(text=tr(user_or_lang, "back"), callback_data="back_to_limit")],
    ])

def kb_refund(admin_url: str, user_or_lang="ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(user_or_lang, "contact_admin_btn"), url=admin_url)],
        [InlineKeyboardButton(text=tr(user_or_lang, "back"), callback_data="back_to_limit")],
    ])

def kb_scenario_page(scenario_items: list[tuple[str, str]], page: int, total_pages: int, user_or_lang="ru") -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(scenario_items), 2):
        chunk = scenario_items[i:i + 2]
        rows.append([
            InlineKeyboardButton(text=label, callback_data=f"scenario_select:{key}")
            for key, label in chunk
        ])
    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="⬅️", callback_data=f"scenario_page:{page - 1}"))
    nav.append(InlineKeyboardButton(text=tr(user_or_lang, "back_chat"), callback_data="notebook_back_to_chat"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="➡️", callback_data=f"scenario_page:{page + 1}"))
    rows.append(nav)
    return InlineKeyboardMarkup(inline_keyboard=rows)

def kb_scenario_start(scenario_key: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ начать историю", callback_data=f"scenario_start:{scenario_key}")]
    ])

def kb_scenario_controls(user) -> InlineKeyboardMarkup:
    link_state = tr(user, "link_on_short") if getattr(user, "link_enabled", True) else tr(user, "link_off_short")
    answers_state = tr(user, "answers_on_short") if getattr(user, "answers_enabled", False) else tr(user, "answers_off_short")
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(user, "choose_scenario_btn"), callback_data="scenario_menu")],
        [
            InlineKeyboardButton(text=tr(user, "link_btn", state=link_state), callback_data="toggle_link"),
            InlineKeyboardButton(text=tr(user, "answers_btn", state=answers_state), callback_data="toggle_answers"),
        ],
    ])

def kb_name_choice(user_display_name: str, user_or_lang="ru") -> InlineKeyboardMarkup:
    label = user_display_name
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"✅ {label}", callback_data="scenario:confirm")],
        [InlineKeyboardButton(text=tr(user_or_lang, "name_anonymous"), callback_data="scenario:set_anon")],
        [InlineKeyboardButton(text=tr(user_or_lang, "name_enter"), callback_data="scenario:enter_name")],
        [InlineKeyboardButton(text=tr(user_or_lang, "other_scenario"), callback_data="scenario_menu")],
    ])

def kb_gift(user_or_lang="ru", scenario_key: str = "alley") -> InlineKeyboardMarkup:
    from bot.legacy.game_handlers import get_scenario_gifts

    lang = get_lang_code(user_or_lang)
    gifts = get_scenario_gifts(scenario_key)
    rows: list[list[InlineKeyboardButton]] = []
    for gift in gifts:
        name = gift["name"].get(lang, gift["name"]["ru"])
        price = int(gift["price"])
        rows.append([
            InlineKeyboardButton(
                text=f"{gift['emoji']} {name} ({price} 💜)",
                callback_data=f"gift:{gift['id']}",
            )
        ])
    rows.append([InlineKeyboardButton(text=tr(user_or_lang, "back_chat"), callback_data="notebook_back_to_chat")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

