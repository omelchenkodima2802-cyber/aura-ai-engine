from __future__ import annotations

from aiogram.types import InlineKeyboardButton, KeyboardButton

from bot.common import inline_kb, reply_kb
from bot.data.scenarios import SCENARIOS, normalize_scenario_key, scenario_text
from bot.data.strings import tr


def language_kb() -> object:
    return inline_kb(
        [
            [InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang:ru")],
            [InlineKeyboardButton(text="🇺🇦 Українська", callback_data="lang:uk")],
            [InlineKeyboardButton(text="🇺🇸 English", callback_data="lang:en")],
        ]
    )


def roles_kb(lang: str) -> object:
    rows: list[list[InlineKeyboardButton]] = []
    for key in SCENARIOS:
        rows.append([InlineKeyboardButton(text=scenario_text(key, "name", lang), callback_data=f"role:open:{key}")])
    rows.append([InlineKeyboardButton(text=tr(lang, "change_lang"), callback_data="start:language")])
    return inline_kb(rows)


def scenario_preview_kb(lang: str, key: str, price: int) -> object:
    action = InlineKeyboardButton(
        text=tr(lang, "confirm") if price <= 0 else f"{tr(lang, 'buy_tokens_btn')} {price}",
        callback_data=f"role:start:{normalize_scenario_key(key)}",
    )
    return inline_kb([[action], [InlineKeyboardButton(text=tr(lang, "back"), callback_data="role:back")]])


def chats_kb(sessions: list[tuple[int, str]]) -> object:
    rows = [[InlineKeyboardButton(text=label, callback_data=f"chat:switch:{session_id}")] for session_id, label in sessions]
    return inline_kb(rows)


def status_menu_kb(lang: str) -> object:
    return inline_kb(
        [
            [InlineKeyboardButton(text=tr(lang, "buy_tariffs_btn"), callback_data="status:tariffs")],
            [InlineKeyboardButton(text=tr(lang, "buy_tokens_btn"), callback_data="status:tokens")],
            [InlineKeyboardButton(text=tr(lang, "buy_messages_btn"), callback_data="status:messages")],
        ]
    )


def pack_kb(back_callback: str, options: list[tuple[str, str]]) -> object:
    rows = [[InlineKeyboardButton(text=label, callback_data=callback)] for callback, label in options]
    rows.append([InlineKeyboardButton(text="⬅️", callback_data=back_callback)])
    return inline_kb(rows)


def gifts_kb(lang: str, gifts: list[dict]) -> object:
    rows = [
        [InlineKeyboardButton(text=f"{gift['emoji']} {gift['name'].get(lang) or gift['name']['ru']} ({gift['price']})", callback_data=f"gift:{gift['id']}")]
        for gift in gifts
    ]
    rows.append([InlineKeyboardButton(text=tr(lang, "mind_back"), callback_data="chat:resume")])
    return inline_kb(rows)


def memory_menu_kb(lang: str) -> object:
    return inline_kb(
        [
            [
                InlineKeyboardButton(text=tr(lang, "mind_edit"), callback_data="mind:edit"),
                InlineKeyboardButton(text=tr(lang, "mind_pin"), callback_data="mind:pin"),
                InlineKeyboardButton(text=tr(lang, "mind_delete"), callback_data="mind:delete"),
            ],
            [InlineKeyboardButton(text=tr(lang, "mind_add"), callback_data="mind:add")],
            [InlineKeyboardButton(text=tr(lang, "mind_back"), callback_data="chat:resume")],
        ]
    )


def memory_pick_kb(action: str, count: int, lang: str) -> object:
    rows: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for idx in range(1, count + 1):
        row.append(InlineKeyboardButton(text=str(idx), callback_data=f"mind:pick:{action}:{idx}"))
        if len(row) == 5:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text=tr(lang, "back"), callback_data="mind:refresh")])
    return inline_kb(rows)


def cancel_memory_input_kb(lang: str) -> object:
    return inline_kb([[InlineKeyboardButton(text=tr(lang, "back"), callback_data="mind:refresh")]])


def notebook_kb(lang: str, offset: int, total: int) -> object:
    row = []
    if offset + 1 < total:
        row.append(InlineKeyboardButton(text="⬅️", callback_data=f"secret:page:{offset + 1}"))
    row.append(InlineKeyboardButton(text=tr(lang, "secret_back"), callback_data="chat:resume"))
    return inline_kb([[InlineKeyboardButton(text=tr(lang, "secret_discuss"), callback_data="secret:discuss")], row])


def admin_moderation_kb(scenario_id: int, lang: str) -> object:
    return inline_kb(
        [
            [InlineKeyboardButton(text=tr(lang, "admin_approve"), callback_data=f"moderate:approve:{scenario_id}")],
            [InlineKeyboardButton(text=tr(lang, "admin_delete"), callback_data=f"moderate:delete:{scenario_id}")],
        ]
    )


def answers_reply_kb(options: list[str]) -> object:
    rows = [[KeyboardButton(text=option)] for option in options[:3]]
    return reply_kb(rows)
