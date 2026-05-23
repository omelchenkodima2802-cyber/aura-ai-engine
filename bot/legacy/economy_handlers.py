from bot.legacy import ai_logic
import os
import html
import json
from pathlib import Path
from datetime import datetime, timedelta
from aiogram import Router, F, Bot
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.types import Message, CallbackQuery, FSInputFile, InputMediaPhoto, InlineKeyboardMarkup, InlineKeyboardButton, BufferedInputFile, LabeledPrice, PreCheckoutQuery
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
import aiohttp
try:
    from aiocryptopay import AioCryptoPay, Networks
except Exception:
    AioCryptoPay = None
    Networks = None
from config import Config, FLUX_MODEL
from bot.legacy.models import User, ChatMessage, ReferralBonus, DialogueSession, Promocode, UsedPromo, CustomScenario
from bot.legacy.keyboards import (
    kb_limit_menu, kb_upgrade, kb_buy_menu,
    kb_buy_tokens, kb_buy_messages, kb_tasks, kb_refund, kb_gift
)
from bot.legacy.ai_logic import generate_flux_image, generate_text
from bot.legacy.game_handlers import SCENARIOS, MemoryInputStates, get_scenario_gift_by_id
from bot.legacy.database import get_current_max_limit, ensure_daily_reset, get_or_create_user
from bot.legacy.services import get_interest_level_name, get_current_interest, set_current_interest
from bot.legacy.utils import decode_base64_to_file, format_nastya_text, ADMIN_ID, tr, get_lang_code, get_success_payment_text

router = Router()
processing_callback_users = set()
LIMIT_MAIN_IMG = "limit_main"
LIMIT_UPGRADE_IMG = "limit_upgrade"
LIMIT_SHOP_IMG = "limit_shop"
LIMIT_SHOP_INVOICE_PHOTO_URL = "https://i.ibb.co/7JPSjgmh/Chat-GPT-Image-4-2026-01-51-16.png"
TOKEN_PACKS = {
    "buy_tokens_25": {"stars": 99, "tokens": 25},
    "buy_tokens_55": {"stars": 189, "tokens": 60},
    "buy_tokens_100": {"stars": 319, "tokens": 100},
    "buy_tokens_220": {"stars": 579, "tokens": 220},
    "buy_tokens_550": {"stars": 999, "tokens": 550},
}
MESSAGE_PACKS = {
    "buy_msg_20": {"stars": 25, "messages": 20},
    "buy_msg_50": {"stars": 55, "messages": 50},
    "buy_msg_100": {"stars": 90, "messages": 100},
    "buy_msg_200": {"stars": 170, "messages": 200},
    "buy_msg_500": {"stars": 390, "messages": 500},
}

def _is_staff(tg_id: int) -> bool:
    return tg_id == ADMIN_ID

def _is_admin(tg_id: int) -> bool:
    return tg_id == ADMIN_ID

async def _active_scenario_key(session: AsyncSession, user: User) -> str:
    if user.active_session_id:
        ds = (
            await session.execute(
                select(DialogueSession).where(
                    DialogueSession.id == user.active_session_id,
                    DialogueSession.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if ds and ds.scenario_key:
            return ds.scenario_key
    return user.current_scenario or "alley"

async def _apply_gift_effects(
    session: AsyncSession,
    user: User,
    gift: dict,
    gift_id: str,
    lang: str,
    state: FSMContext | None = None,
) -> str:
    old_val = int(get_current_interest(user))
    old_title = get_interest_level_name(old_val, lang)
    price = int(gift.get("price", 0) or 0)
    user.premium_tokens = int(user.premium_tokens or 0) - price
    delta = int(gift.get("int_delta", 0) or 0)
    if delta:
        cur = get_current_interest(user)
        set_current_interest(user, min(100, cur + delta))
    new_val = int(get_current_interest(user))
    new_title = get_interest_level_name(new_val, lang)

    if user.active_session_id:
        ds = (
            await session.execute(
                select(DialogueSession).where(
                    DialogueSession.id == user.active_session_id,
                    DialogueSession.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if ds:
            gift_name = str((gift.get("name") or {}).get(lang, (gift.get("name") or {}).get("ru", gift_id)))
            mem = f"gift:{gift_id} ({gift_name}, -{price}💜, +{delta} INT)"
            ds.memory = f"{ds.memory.rstrip()}; {mem}" if ds.memory else mem

    txt_raw = str((gift.get("reaction") or {}).get(lang, (gift.get("reaction") or {}).get("ru", tr(user, "gift_thanks"))))
    if gift_id == "memory_fragment" and state is not None:
        await state.set_state(MemoryInputStates.adding_fact)
        await state.update_data(gift_memory_fragment=True)
        memory_prompt = {
            "ru": "Хочешь добавить факт в мою память? Тогда напиши короткую фразу — я сохраню её для этой истории.",
            "uk": "Хочеш додати факт у мою пам'ять? Тоді напиши коротку фразу — я збережу її для цієї історії.",
            "en": "Want to add a fact to my memory? Write a short line — I will save it for this story.",
        }.get(lang, "Хочешь добавить факт в мою память? Тогда напиши короткую фразу — я сохраню её для этой истории.")
        txt_raw += f"\n\n{memory_prompt}"
    if new_title != old_title and new_val > old_val:
        txt_raw += f"\n\n{tr(user, 'gift_relation_up', old=old_title, new=new_title)}"
    return txt_raw

async def _build_user_dossier(session: AsyncSession, target_tg_id: int) -> tuple[str, InlineKeyboardMarkup] | tuple[None, None]:
    res = await session.execute(select(User).where(User.tg_id == target_tg_id))
    user = res.scalar_one_or_none()
    if not user:
        return None, None
    lang = get_lang_code(user)
    text = (
        f"<b>Досье пользователя</b>\n"
        f"ID: <code>{user.tg_id}</code>\n"
        f"Имя: {user.user_name or '-'}\n"
        f"Баланс: 💜 {int(user.premium_tokens or 0)}\n"
        f"Лимит СМС: {int(user.base_daily_limit or 0)}\n"
        f"Язык: {lang}\n"
        f"Текущий сюжет: {user.current_scenario or 'alley'}\n"
        f"Бан: {'да' if bool(user.is_banned) else 'нет'}"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚫 Бан/Разбан", callback_data=f"admin_toggle_ban:{target_tg_id}")],
        [InlineKeyboardButton(text="➕ Дать 50 💜", callback_data=f"admin_give50:{target_tg_id}")],
        [InlineKeyboardButton(text="🔄 Сброс FSM", callback_data=f"admin_reset_fsm:{target_tg_id}")],
    ])
    return text, kb

async def _render_next_moderation(message: Message, session: AsyncSession) -> None:
    scen = (
        await session.execute(
            select(CustomScenario)
            .where(CustomScenario.is_public == True, CustomScenario.is_approved == False)
            .order_by(CustomScenario.created_at.asc(), CustomScenario.id.asc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if not scen:
        await message.answer(format_nastya_text("Очередь модерации пуста."))
        return
    author = (
        await session.execute(select(User).where(User.tg_id == int(scen.author_id)))
    ).scalar_one_or_none()
    if not author:
        author = (await session.execute(select(User).where(User.id == int(scen.author_id)))).scalar_one_or_none()
    author_name = author.user_name if author and author.user_name else str(scen.author_id)
    teaser = (scen.preview or scen.intro_text or "-").strip()
    text = (
        f"<b>Модерация сценария</b>\n"
        f"ID: <code>{scen.id}</code>\n"
        f"Название: {scen.name}\n"
        f"Автор: {author_name}\n"
        f"Тизер: {teaser}"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Одобрить", callback_data=f"moderate_approve:{scen.id}")],
        [InlineKeyboardButton(text="🗑 Удалить", callback_data=f"moderate_delete:{scen.id}")],
    ])
    await message.answer(text, parse_mode="HTML", reply_markup=kb)

def _localized_asset(base_name: str, lang: str, ext: str = "jpg") -> str | None:
    candidates = [
        os.path.join("assets", f"{base_name}_{lang}.{ext}"),
        os.path.join("assets", f"{base_name}_ru.{ext}"),
        os.path.join("assets", f"{base_name}.{ext}"),
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return None

def show_insufficient_tokens(needed: int, current: int, price: int, scen_key: str, user_or_lang: str = "ru") -> tuple[str, InlineKeyboardMarkup]:
    text = format_nastya_text(tr(user_or_lang, "need_tokens_for_purchase", needed=needed, current=current, price=price))
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"{tr(user_or_lang, 'buy')} 💜 5", callback_data=f"buy_quick5:{scen_key}")],
        [
            InlineKeyboardButton(text=f"💜 {tr(user_or_lang, 'buy')}", callback_data="buy_tokens"),
            InlineKeyboardButton(text=tr(user_or_lang, "back"), callback_data="scenario_menu")
        ]
    ])
    return text, kb

def _usd_from_stars(stars: int) -> float:
    return round(float(stars) * 0.02, 2)

def _kb_package_payment(pack_key: str, stars: int, usd: float, is_messages: bool, stars_url: str | None = None) -> InlineKeyboardMarkup:
    back_cb = "buy_messages" if is_messages else "buy_tokens"
    usd_text = f"{usd:.2f}"
    stars_btn = (
        InlineKeyboardButton(text=f"🌟 Оплатить {stars} ⭐️", url=stars_url)
        if stars_url
        else InlineKeyboardButton(text=f"🌟 Оплатить {stars} ⭐️", callback_data=f"pay_stars:{pack_key}")
    )
    return InlineKeyboardMarkup(inline_keyboard=[
        [stars_btn],
        [InlineKeyboardButton(text=f"💎 Оплатить в Крипте (${usd_text})", callback_data=f"pay_crypto:{pack_key}")],
        [InlineKeyboardButton(text="⬅️ Назад к выбору", callback_data=back_cb)],
    ])

def _package_text(quantity: int, is_messages: bool) -> str:
    unit = "сообщений" if is_messages else "жетонов"
    return (
        f"<b>Пакет +{quantity} {unit}</b>\n\n"
        "💎 Настя будет только твоей\n"
        "⚡️ Скорость: 🟣🟣🟣⚪️ Высокая\n"
        "🔥 Больше флирта и контента\n"
        "🎁 Мгновенное зачисление после оплаты"
    )

def _invoice_description(amount: int, is_messages: bool, user_or_lang: str = "ru") -> str:
    if is_messages:
        return tr(user_or_lang, "invoice_desc_messages", amount=amount)
    return tr(user_or_lang, "invoice_desc_tokens", amount=amount)

def _invoice_markup(price: int, usd: float, crypto_url: str, is_messages: bool, user_or_lang: str = "ru") -> InlineKeyboardMarkup:
    back_cb = "buy_messages" if is_messages else "buy_tokens"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"⭐️ {price}", pay=True)],
        [InlineKeyboardButton(text=f"{usd:.2f} USDT ₮", url=crypto_url)],
        [InlineKeyboardButton(text=tr(user_or_lang, "back_to_choose"), callback_data=back_cb)],
    ])

async def _create_cryptobot_invoice(
    pack_key: str,
    usd: float,
    is_messages: bool,
    custom_description: str | None = None,
    user_or_lang: str = "ru",
) -> str | None:
    token = (os.getenv("CRYPTO_PAY_TOKEN", "") or "").strip()
    if not token:
        return None
    description = (custom_description or "").strip()
    if not description:
        msg_pack = MESSAGE_PACKS.get(pack_key)
        token_pack = TOKEN_PACKS.get(pack_key)
        if msg_pack:
            quantity = int(msg_pack.get("messages", 0) or 0)
            description = f"+ {quantity} 💭 {tr(user_or_lang, 'messages_unit').capitalize()}"
        elif token_pack:
            quantity = int(token_pack.get("tokens", 0) or 0)
            description = f"+ {quantity} 💜 {tr(user_or_lang, 'tokens_unit').capitalize()}"
        else:
            description = f"Пакет {'сообщений' if is_messages else 'токенов'}: {pack_key}"
    if AioCryptoPay and Networks:
        try:
            crypto = AioCryptoPay(token=token, network=Networks.MAIN_NET)
            invoice = await crypto.create_invoice(
                asset="USDT",
                amount=usd,
                description=description,
                payload=pack_key,
            )
            try:
                await crypto.close()
            except Exception:
                pass
            return (
                getattr(invoice, "bot_invoice_url", None)
                or getattr(invoice, "pay_url", None)
                or getattr(invoice, "mini_app_invoice_url", None)
            )
        except Exception as e:
            print(f"AIOCRYPTOPAY CREATE INVOICE ERROR: {e}")
    payload = {
        "asset": "USDT",
        "amount": f"{usd:.2f}",
        "description": description,
        "payload": pack_key,
    }
    headers = {"Crypto-Pay-API-Token": token}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as s:
            async with s.post("https://pay.crypt.bot/api/createInvoice", json=payload, headers=headers) as resp:
                data = await resp.json()
                if not data.get("ok"):
                    return None
                result = data.get("result") or {}
                return result.get("bot_invoice_url") or result.get("pay_url") or result.get("mini_app_invoice_url")
    except Exception as e:
        print(f"CRYPTOBOT CREATE INVOICE ERROR: {e}")
        return None

async def _create_stars_invoice_link(bot: Bot, pack_key: str, stars: int, quantity: int, is_messages: bool) -> str | None:
    label = f"Сообщения: +{quantity} 💭" if is_messages else f"Жетоны: +{quantity} 💜"
    prices = [LabeledPrice(label=label, amount=int(stars))]
    invoice_payload = f"stars:{pack_key}:{int(datetime.utcnow().timestamp() * 1000)}"
    try:
        return await bot.create_invoice_link(
            title="Пополнение лимитов Насти",
            description=label,
            payload=invoice_payload,
            currency="XTR",
            prices=prices,
            provider_token="",
        )
    except Exception as e:
        print(f"STARS LINK ERROR: {e}")
        return None

CHANNEL_TAG = "@Nastya_AI_Updates"
CHANNEL_URL = "https://t.me/Nastya_AI_Updates"
ADMIN_URL = "https://t.me/Nastya_Admin_1"
UNLIMITED_DAILY_LIMIT = 10**9
UPGRADE_TABS = ("day", "week", "month", "year")
UPGRADE_PERIOD_BY_TAB = {"day": "daily", "week": "weekly", "month": "monthly", "year": "yearly"}
UPGRADE_TAB_BY_PERIOD = {"daily": "day", "weekly": "week", "monthly": "month", "yearly": "year"}
UPGRADE_PLANS = {
    "daily": {
        "1": {"code": "LIGHT_PASS", "name_key": "tariff_light_pass", "stars": 40, "usd": _usd_from_stars(40), "days": 1, "daily_limit": 100, "speed": "high", "bonus_tokens": 0, "unlock_all": False},
        "2": {"code": "PRIME_PASS", "name_key": "tariff_prime_pass", "stars": 90, "usd": _usd_from_stars(90), "days": 1, "daily_limit": 200, "speed": "high", "bonus_tokens": 0, "unlock_all": False},
    },
    "weekly": {
        "1": {"code": "WEEK_PLUS", "name_key": "tariff_week_plus", "stars": 250, "usd": _usd_from_stars(250), "days": 7, "daily_limit": 150, "speed": "high", "bonus_tokens": 0, "unlock_all": False},
        "2": {"code": "WEEK_ULTRA", "name_key": "tariff_week_ultra", "stars": 500, "usd": _usd_from_stars(500), "days": 7, "daily_limit": 300, "speed": "max", "bonus_tokens": 5, "unlock_all": False},
    },
    "monthly": {
        "1": {"code": "BRONZE_STATUS", "name_key": "tariff_bronze_status", "stars": 700, "usd": _usd_from_stars(700), "days": 30, "daily_limit": 200, "speed": "high", "bonus_tokens": 0, "unlock_all": False},
        "2": {"code": "SILVER_STATUS", "name_key": "tariff_silver_status", "stars": 1300, "usd": _usd_from_stars(1300), "days": 30, "daily_limit": 300, "speed": "max", "bonus_tokens": 15, "unlock_all": False},
        "3": {"code": "GOLD_STATUS", "name_key": "tariff_gold_status", "stars": 2200, "usd": _usd_from_stars(2200), "days": 30, "daily_limit": 400, "speed": "max", "bonus_tokens": 40, "unlock_all": False},
        "4": {"code": "PLATINUM_STATUS", "name_key": "tariff_platinum_status", "stars": 3500, "usd": _usd_from_stars(3500), "days": 30, "daily_limit": UNLIMITED_DAILY_LIMIT, "speed": "max", "bonus_tokens": 70, "unlock_all": False},
    },
    "yearly": {
        "1": {"code": "VIP_STATUS", "name_key": "tariff_vip_status", "stars": 7000, "usd": _usd_from_stars(7000), "days": 365, "daily_limit": UNLIMITED_DAILY_LIMIT, "speed": "max", "bonus_tokens": 200, "unlock_all": True},
    },
}

def _upgrade_tab_text(tab: str, lang: str) -> str:
    period = UPGRADE_PERIOD_BY_TAB.get(tab, "daily")
    plans = UPGRADE_PLANS.get(period, {})
    title = tr(lang, f"tariff_tab_{tab}")
    lines = [f"<b>{title}</b>"]
    for idx in sorted(plans.keys(), key=lambda x: int(x)):
        plan = plans[idx]
        plan_name = tr(lang, plan["name_key"])
        speed_label = tr(lang, "speed_max") if plan["speed"] == "max" else tr(lang, "speed_high")
        if int(plan["daily_limit"]) >= UNLIMITED_DAILY_LIMIT:
            limit_txt = tr(lang, "tariff_limit_unlimited")
        else:
            limit_txt = tr(lang, "tariff_limit_daily", amount=int(plan["daily_limit"]))
        extras: list[str] = []
        if int(plan.get("bonus_tokens", 0) or 0) > 0:
            extras.append(tr(lang, "tariff_bonus_tokens", amount=int(plan["bonus_tokens"])))
        if bool(plan.get("unlock_all")):
            extras.append(tr(lang, "tariff_unlock_all_scenarios"))
        extra_txt = f" • {' • '.join(extras)}" if extras else ""
        lines.append(f"{idx}. {plan_name} — {int(plan['stars'])} ⭐️")
        lines.append(f"   └ {limit_txt} • {tr(lang, 'speed')}: {speed_label}{extra_txt}")
    return "\n".join(lines)

def _kb_upgrade_tabs(tab: str, lang: str) -> InlineKeyboardMarkup:
    period = UPGRADE_PERIOD_BY_TAB.get(tab, "daily")
    plans = UPGRADE_PLANS.get(period, {})
    emoji_by_code = {
        "LIGHT_PASS": "⚡️",
        "PRIME_PASS": "✨",
        "WEEK_PLUS": "💎",
        "WEEK_ULTRA": "💎",
        "BRONZE_STATUS": "🥉",
        "SILVER_STATUS": "🥈",
        "GOLD_STATUS": "🥇",
        "PLATINUM_STATUS": "🏆",
        "VIP_STATUS": "👑",
    }
    tier_rows: list[list[InlineKeyboardButton]] = []
    current_row: list[InlineKeyboardButton] = []
    for idx in sorted(plans.keys(), key=lambda x: int(x)):
        plan = plans[idx]
        plan_name = tr(lang, plan["name_key"])
        emoji = emoji_by_code.get(str(plan.get("code", "")).upper(), "✨")
        current_row.append(
            InlineKeyboardButton(
                text=f"{emoji} {plan_name}",
                callback_data=f"buy:{period}:{idx}",
            )
        )
        if len(current_row) == 2:
            tier_rows.append(current_row)
            current_row = []
    if current_row:
        tier_rows.append(current_row)
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=tr(lang, "tariff_btn_day"), callback_data="upgrade_tab:day"),
            InlineKeyboardButton(text=tr(lang, "tariff_btn_week"), callback_data="upgrade_tab:week"),
            InlineKeyboardButton(text=tr(lang, "tariff_btn_month"), callback_data="upgrade_tab:month"),
            InlineKeyboardButton(text=tr(lang, "tariff_btn_year"), callback_data="upgrade_tab:year"),
        ],
        *tier_rows,
        [InlineKeyboardButton(text=tr(lang, "back"), callback_data="back_to_limit")],
    ])

def _kb_payment_methods(period: str, index: str, stars: int, usd: float, lang: str, crypto_url: str | None = None) -> InlineKeyboardMarkup:
    usd_text = f"{usd:.2f}"
    crypto_btn = (
        InlineKeyboardButton(text=tr(lang, "pay_crypto_btn", usd=usd_text), url=crypto_url)
        if crypto_url
        else InlineKeyboardButton(text=tr(lang, "pay_crypto_btn", usd=usd_text), callback_data=f"pay:crypto:{period}:{index}")
    )
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(lang, "pay_stars_btn", stars=stars), callback_data=f"pay:stars:{period}:{index}")],
        [crypto_btn],
        [InlineKeyboardButton(text=tr(lang, "back_to_choose"), callback_data=f"upgrade_tab:{UPGRADE_TAB_BY_PERIOD.get(period, 'day')}")],
    ])

def _tariff_plan_pretty_desc(plan: dict, lang: str) -> str:
    speed_label = tr(lang, "speed_max") if str(plan.get("speed")) == "max" else tr(lang, "speed_high")
    limit_value = int(plan.get("daily_limit", 0) or 0)
    limit_text = tr(lang, "tariff_limit_unlimited") if limit_value >= UNLIMITED_DAILY_LIMIT else tr(lang, "tariff_limit_daily", amount=limit_value)
    bonuses: list[str] = []
    bonus_tokens = int(plan.get("bonus_tokens", 0) or 0)
    if bonus_tokens > 0:
        bonuses.append(tr(lang, "tariff_bonus_tokens", amount=bonus_tokens))
    if bool(plan.get("unlock_all")):
        bonuses.append(tr(lang, "tariff_unlock_all_scenarios"))
    bonus_text = ", ".join(bonuses) if bonuses else tr(lang, "tariff_bonus_none")
    return (
        f"<b>{tr(lang, 'tariff_plan_limit_label')}:</b> {limit_text}\n"
        f"<b>{tr(lang, 'tariff_plan_speed_label')}:</b> {speed_label}\n"
        f"<b>{tr(lang, 'tariff_plan_bonus_label')}:</b> {bonus_text}"
    )

def _tariff_plan_invoice_desc(plan: dict, lang: str) -> str:
    speed_label = tr(lang, "speed_max") if str(plan.get("speed")) == "max" else tr(lang, "speed_high")
    limit_value = int(plan.get("daily_limit", 0) or 0)
    limit_text = tr(lang, "tariff_limit_unlimited") if limit_value >= UNLIMITED_DAILY_LIMIT else tr(lang, "tariff_limit_daily", amount=limit_value)
    bonuses: list[str] = []
    bonus_tokens = int(plan.get("bonus_tokens", 0) or 0)
    if bonus_tokens > 0:
        bonuses.append(tr(lang, "tariff_bonus_tokens", amount=bonus_tokens))
    if bool(plan.get("unlock_all")):
        bonuses.append(tr(lang, "tariff_unlock_all_scenarios"))
    bonus_text = ", ".join(bonuses) if bonuses else tr(lang, "tariff_bonus_none")
    return tr(
        lang,
        "upgrade_invoice_desc",
        limit=limit_text,
        speed=speed_label,
        bonus=bonus_text,
        stars=int(plan.get("stars", 0)),
        usd=f"{float(plan.get('usd', 0.0)):.2f}",
    )

async def _apply_tariff_plan(session: AsyncSession, user: User, plan: dict) -> None:
    now = datetime.utcnow()
    user.current_tariff = str(plan["code"])
    user.subscription_expiry = now + timedelta(days=int(plan["days"]))
    user.base_daily_limit = int(plan["daily_limit"])
    bonus_tokens = int(plan.get("bonus_tokens", 0) or 0)
    if bonus_tokens > 0:
        user.premium_tokens = int(user.premium_tokens or 0) + bonus_tokens
    if bool(plan.get("unlock_all")):
        unlocked = set()
        try:
            unlocked = set(json.loads(user.unlocked_scenarios or "[]"))
        except Exception:
            unlocked = set()
        unlocked.update(SCENARIOS.keys())
        user.unlocked_scenarios = json.dumps(sorted(unlocked), ensure_ascii=False)
    await session.flush()

PLAN_ALIAS_TO_CODE = {
    "light": "LIGHT_PASS",
    "prime": "PRIME_PASS",
    "week_plus": "WEEK_PLUS",
    "week_ultra": "WEEK_ULTRA",
    "bronze": "BRONZE_STATUS",
    "silver": "SILVER_STATUS",
    "gold": "GOLD_STATUS",
    "platinum": "PLATINUM_STATUS",
    "vip": "VIP_STATUS",
}

def _find_plan_by_code(code: str) -> tuple[str, str, dict] | tuple[None, None, None]:
    target = (code or "").upper()
    for period, plans in UPGRADE_PLANS.items():
        for idx, plan in plans.items():
            if str(plan.get("code", "")).upper() == target:
                return period, idx, plan
    return None, None, None

def _plan_emoji(plan_code: str) -> str:
    code = (plan_code or "").upper()
    return {
        "LIGHT_PASS": "✨",
        "PRIME_PASS": "🔥",
        "WEEK_PLUS": "📅",
        "WEEK_ULTRA": "⚡",
        "BRONZE_STATUS": "🥉",
        "SILVER_STATUS": "🥈",
        "GOLD_STATUS": "🥇",
        "PLATINUM_STATUS": "💎",
        "VIP_STATUS": "👑",
    }.get(code, "✨")

async def _render_upgrade_tab(callback: CallbackQuery, tab: str, lang: str):
    tab_key = tab if tab in UPGRADE_TABS else "day"
    text = _upgrade_tab_text(tab_key, lang)
    kb = _kb_upgrade_tabs(tab_key, lang)
    try:
        if callback.message.photo:
            await callback.message.edit_caption(caption=text, reply_markup=kb, parse_mode="HTML")
        else:
            await callback.message.edit_text(text=text, reply_markup=kb, parse_mode="HTML")
    except Exception as e:
        print(f"UPGRADE TAB SWITCH ERROR: {e}")

async def build_limit_caption(session: AsyncSession, user: User) -> str:
    display_limit = int(getattr(user, "daily_limit_today", user.base_daily_limit) or 0)
    tariff = (user.current_tariff or "FREE").upper()
    lang = get_lang_code(user)
    high_speed_tariffs = {"LIGHT_PASS", "PRIME_PASS", "WEEK_PLUS", "BRONZE_STATUS"}
    max_speed_tariffs = {"WEEK_ULTRA", "SILVER_STATUS", "GOLD_STATUS", "PLATINUM_STATUS", "VIP_STATUS"}
    if tariff in max_speed_tariffs:
        speed = tr(lang, "speed_max")
    elif tariff in high_speed_tariffs:
        speed = tr(lang, "speed_high")
    elif tariff == "FIRST_DAY":
        speed = tr(lang, "speed_medium")
    else:
        speed = tr(lang, "speed_low")
    tariff_name_map = {
        "FIRST_DAY": tr(lang, "tariff_first_day"),
        "FREE": tr(lang, "tariff_free"),
        "LIGHT_PASS": tr(lang, "tariff_light_pass"),
        "PRIME_PASS": tr(lang, "tariff_prime_pass"),
        "WEEK_PLUS": tr(lang, "tariff_week_plus"),
        "WEEK_ULTRA": tr(lang, "tariff_week_ultra"),
        "BRONZE_STATUS": tr(lang, "tariff_bronze_status"),
        "SILVER_STATUS": tr(lang, "tariff_silver_status"),
        "GOLD_STATUS": tr(lang, "tariff_gold_status"),
        "PLATINUM_STATUS": tr(lang, "tariff_platinum_status"),
        "VIP_STATUS": tr(lang, "tariff_vip_status"),
    }
    tariff_name = tariff_name_map.get(tariff, tr(lang, "tariff_free"))
    expiry_date = user.subscription_expiry.strftime("%d.%m.%Y") if user.subscription_expiry else tr(lang, "forever_word")
    limit_display = tr(lang, "tariff_limit_unlimited_short") if display_limit >= UNLIMITED_DAILY_LIMIT else str(display_limit)
    used_display = str(int(user.messages_used_today or 0))
    used_block = f"{used_display}/{limit_display}"
    now = datetime.utcnow()
    res = await session.execute(
        select(ReferralBonus).where(ReferralBonus.referrer_id == user.id, ReferralBonus.expires_at > now)
    )
    ref_count = min(6, len(res.scalars().all()))
    ref_bonus = min(180, ref_count * 30)
    sub_bonus_text = tr(lang, "subscription_bonus_claimed") if user.sub_bonus_claimed else tr(lang, "subscription_bonus_hint")
    bonus_lines = []
    sub_expires_at = getattr(user, "sub_bonus_expires_at", None)
    if sub_expires_at and sub_expires_at > now:
        bonus_lines.append(tr(lang, "bonus_subscription_active", date=sub_expires_at.strftime('%d.%m')))
    ref_expires_at = getattr(user, "ref_bonus_expires_at", None)
    active_referrals = min(6, int(getattr(user, "referral_count", 0) or 0))
    if ref_expires_at and ref_expires_at > now and active_referrals > 0:
        bonus_lines.append(tr(lang, "bonus_ref_active", amount=30 * active_referrals, date=ref_expires_at.strftime('%d.%m')))
    bonus_block = ""
    if bonus_lines:
        bonus_block = "\n" + "\n".join(bonus_lines)
    current_interest = get_current_interest(user)
    interest_name = get_interest_level_name(current_interest, lang)
    caption = (
        f"<b>{tr(lang, 'messages_today')}:</b> {limit_display} ({used_block} {tr(lang, 'used_word')})\n"
        f"<b>{tr(lang, 'current_plan')}:</b> 🎈 {tariff_name} ({tr(lang, 'until_word')} {expiry_date})\n"
        f"<b>{tr(lang, 'speed')}:</b> {speed}\n"
        f"<b>{tr(lang, 'tokens_left')}:</b> 💜 {user.premium_tokens}\n"
        f"• {tr(lang, 'interest').lower()}: ❤️ {current_interest}% ({interest_name})\n"
        f"• {tr(lang, 'invite_bonus')}: +{ref_bonus} ({tr(lang, 'active_friends')}: {ref_count}/6)\n"
        f"• {tr(lang, 'subscription_bonus')}: {sub_bonus_text} (@Nastya_AI_Updates)\n"
        f"{bonus_block}\n"
        f"<b>{tr(lang, 'need_more_messages')}</b>\n"
        f"• {tr(lang, 'invite_cta')}"
    )
    return caption

@router.message(Command(commands=["status"], ignore_case=True))
async def cmd_limit(message: Message, session: AsyncSession, bot: Bot, cfg: Config):
    await message.delete()
    res = await session.execute(select(User).where(User.tg_id == message.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, message.from_user.id)
    ensure_daily_reset(user)
    await session.commit()
    lang = get_lang_code(user)
    text = await build_limit_caption(session, user)
    img = _localized_asset(LIMIT_MAIN_IMG, lang)
    if img and os.path.exists(img):
        await message.answer_photo(FSInputFile(img), caption=format_nastya_text(text), reply_markup=kb_limit_menu(lang), parse_mode="HTML")
    else:
        await message.answer(format_nastya_text(text), reply_markup=kb_limit_menu(lang), parse_mode="HTML")

@router.message(Command("give"))
async def cmd_give(message: Message, session: AsyncSession):
    if not _is_staff(message.from_user.id):
        return await message.answer(
            format_nastya_text("показала язык эй, это только для моего создателя! не лезь не в своё дело.")
        )
    parts = (message.text or "").split()
    amount = 50
    if len(parts) > 1:
        try:
            amount = int(parts[1])
        except Exception:
            amount = 50
    if amount < 0:
        amount = 0
    res = await session.execute(select(User).where(User.tg_id == message.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, message.from_user.id)
    user.premium_tokens = (user.premium_tokens or 0) + amount
    user.base_daily_limit = 9999
    await session.commit()
    reply = (
        "подошла и шепнула на ушко держи свои жетоны, любимый... "
        f"зачислила {amount} 💜. теперь можем ни в чем себе не отказывать) хитро улыбнулась"
    )
    await message.answer(format_nastya_text(reply))

@router.message(Command("add_limit"))
async def cmd_add_limit(message: Message, session: AsyncSession):
    if not _is_staff(message.from_user.id):
        return await message.answer(format_nastya_text("это команда только для администратора"))
    parts = (message.text or "").split()
    if len(parts) < 3:
        return await message.answer(format_nastya_text("используй: /add_limit <tg_id> <количество>"))
    try:
        target_tg_id = int(parts[1])
        amount = int(parts[2])
    except Exception:
        return await message.answer(format_nastya_text("неверный формат. пример: /add_limit 5006997896 500"))
    res = await session.execute(select(User).where(User.tg_id == target_tg_id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, target_tg_id)
    user.base_daily_limit = (user.base_daily_limit or 0) + amount
    await session.commit()
    await message.answer(
        format_nastya_text(f"Готово. Лимит сообщений увеличен на {amount}.")
    )

@router.message(Command("set_plan"))
async def cmd_set_plan(message: Message, session: AsyncSession):
    if not _is_admin(message.from_user.id):
        return
    parts = (message.text or "").split()
    if len(parts) < 2:
        return await message.answer(format_nastya_text("используй: /set_plan <id_пользователя?> <код_тарифа>"))
    target_tg_id = message.from_user.id
    plan_alias = ""
    if len(parts) >= 3:
        try:
            target_tg_id = int(parts[1])
            plan_alias = parts[2].strip().lower()
        except Exception:
            plan_alias = parts[1].strip().lower()
    else:
        plan_alias = parts[1].strip().lower()
    plan_code = PLAN_ALIAS_TO_CODE.get(plan_alias, "")
    _, _, plan = _find_plan_by_code(plan_code)
    if not plan:
        return await message.answer(format_nastya_text("неверный код тарифа. доступны: light, prime, week_plus, week_ultra, bronze, silver, gold, platinum, vip"))
    res = await session.execute(select(User).where(User.tg_id == int(target_tg_id)))
    user = res.scalar_one_or_none() or await get_or_create_user(session, int(target_tg_id))
    await _apply_tariff_plan(session, user, plan)
    await session.commit()
    lang = get_lang_code(user)
    plan_name = tr(lang, plan["name_key"])
    expiry_date = user.subscription_expiry.strftime("%d.%m.%Y %H:%M") if user.subscription_expiry else "-"
    success_text = get_success_payment_text(user, plan_name, expiry_date, emoji=_plan_emoji(plan["code"]))
    try:
        await message.bot.send_message(chat_id=int(target_tg_id), text=format_nastya_text(success_text))
    except Exception:
        pass
    await message.answer(format_nastya_text(f"Готово. Теперь у пользователя статус {plan_name}."))

@router.message(Command("ban"))
async def cmd_ban(message: Message, session: AsyncSession):
    if not _is_staff(message.from_user.id):
        return
    parts = (message.text or "").split()
    if len(parts) < 2:
        return await message.answer(format_nastya_text("напиши id, хозяин"))
    try:
        target_id = int(parts[1])
    except Exception:
        return await message.answer(format_nastya_text("не вижу id, хозяин"))
    if target_id == ADMIN_ID:
        return await message.answer(format_nastya_text("Эй, ты чего? Я не могу забанить своего создателя! закатила глаза"))
    res = await session.execute(select(User).where(User.tg_id == target_id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, target_id)
    user.is_banned = True
    await session.commit()
    await message.answer(format_nastya_text("готово, хозяин. этот тип больше меня не побеспокоит) *хитро улыбнулась*"))

@router.message(Command("unban"))
async def cmd_unban(message: Message, session: AsyncSession):
    if not _is_staff(message.from_user.id):
        return await message.answer(format_nastya_text("*показала язык* эй, это не для тебя! только мой создатель может такое вытворять."))
    parts = (message.text or "").split()
    if len(parts) < 2:
        return await message.answer(format_nastya_text("напиши id, хозяин"))
    try:
        target_id = int(parts[1])
    except Exception:
        return await message.answer(format_nastya_text("не вижу id, хозяин"))
    res = await session.execute(select(User).where(User.tg_id == target_id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, target_id)
    user.is_banned = False
    await session.commit()
    await message.answer(format_nastya_text("ну ладно, выпускаем этого бедолагу на свободу... *нажала пару кнопок и усмехнулась* разбанила его, пусть пишет."))

@router.message(Command("stats"))
async def cmd_stats(message: Message, session: AsyncSession):
    if not _is_staff(message.from_user.id):
        return
    users_total = (await session.execute(select(func.count(User.id)))).scalar() or 0
    sessions_total = (await session.execute(select(func.count(User.id)).where(User.active_session_id.is_not(None)))).scalar() or 0
    msgs_total = (await session.execute(select(func.coalesce(func.sum(User.total_messages_sent), 0)))).scalar() or 0
    top_rows = (
        await session.execute(
            select(DialogueSession.scenario_key, func.count(DialogueSession.id).label("cnt"))
            .group_by(DialogueSession.scenario_key)
            .order_by(func.count(DialogueSession.id).desc())
            .limit(3)
        )
    ).all()
    top_text = "\n".join([f"{idx}. {key} — {cnt}" for idx, (key, cnt) in enumerate(top_rows, start=1)]) if top_rows else "нет данных"
    text = (
        f"<b>Глобальная статистика</b>\n"
        f"Пользователей: <b>{users_total}</b>\n"
        f"Активных сессий: <b>{sessions_total}</b>\n"
        f"Всего отправленных сообщений: <b>{msgs_total}</b>\n\n"
        f"<b>Топ-3 сценария:</b>\n{top_text}"
    )
    await message.answer(text, parse_mode="HTML")

@router.message(Command("user"))
async def cmd_user_dossier(message: Message, session: AsyncSession):
    if not _is_staff(message.from_user.id):
        return
    parts = (message.text or "").split()
    if len(parts) < 2:
        return await message.answer(format_nastya_text("используй: /user <tg_id>"))
    try:
        target_tg_id = int(parts[1])
    except Exception:
        return await message.answer(format_nastya_text("неверный id"))
    text, kb = await _build_user_dossier(session, target_tg_id)
    if not text:
        return await message.answer(format_nastya_text("пользователь не найден"))
    await message.answer(text, reply_markup=kb, parse_mode="HTML")

@router.callback_query(F.data.startswith("admin_toggle_ban:"))
async def cb_admin_toggle_ban(callback: CallbackQuery, session: AsyncSession):
    if not _is_staff(callback.from_user.id):
        return await callback.answer("нет доступа", show_alert=True)
    try:
        target_tg_id = int((callback.data or "").split(":", 1)[1])
    except Exception:
        return await callback.answer("ошибка данных", show_alert=True)
    res = await session.execute(select(User).where(User.tg_id == target_tg_id))
    user = res.scalar_one_or_none()
    if not user:
        return await callback.answer("пользователь не найден", show_alert=True)
    user.is_banned = not bool(user.is_banned)
    await session.commit()
    text, kb = await _build_user_dossier(session, target_tg_id)
    if text:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer("статус обновлен")

@router.callback_query(F.data.startswith("admin_give50:"))
async def cb_admin_give50(callback: CallbackQuery, session: AsyncSession):
    if not _is_staff(callback.from_user.id):
        return await callback.answer("нет доступа", show_alert=True)
    try:
        target_tg_id = int((callback.data or "").split(":", 1)[1])
    except Exception:
        return await callback.answer("ошибка данных", show_alert=True)
    res = await session.execute(select(User).where(User.tg_id == target_tg_id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, target_tg_id)
    user.premium_tokens = int(user.premium_tokens or 0) + 50
    await session.commit()
    text, kb = await _build_user_dossier(session, target_tg_id)
    if text:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer("добавлено +50 💜")

@router.callback_query(F.data.startswith("admin_reset_fsm:"))
async def cb_admin_reset_fsm(callback: CallbackQuery, state: FSMContext):
    if not _is_staff(callback.from_user.id):
        return await callback.answer("нет доступа", show_alert=True)
    try:
        target_tg_id = int((callback.data or "").split(":", 1)[1])
    except Exception:
        return await callback.answer("ошибка данных", show_alert=True)
    key = StorageKey(bot_id=callback.bot.id, chat_id=target_tg_id, user_id=target_tg_id)
    await state.storage.set_state(key=key, state=None)
    await state.storage.set_data(key=key, data={})
    await callback.answer("FSM очищен")

@router.message(Command("reset_fsm"))
async def cmd_reset_fsm(message: Message, state: FSMContext):
    if not _is_staff(message.from_user.id):
        return
    parts = (message.text or "").split()
    if len(parts) < 2:
        return await message.answer(format_nastya_text("используй: /reset_fsm <tg_id>"))
    try:
        target_tg_id = int(parts[1])
    except Exception:
        return await message.answer(format_nastya_text("неверный id"))
    key = StorageKey(bot_id=message.bot.id, chat_id=target_tg_id, user_id=target_tg_id)
    await state.storage.set_state(key=key, state=None)
    await state.storage.set_data(key=key, data={})
    await message.answer(format_nastya_text(f"FSM сброшен для {target_tg_id}"))

@router.message(Command("broadcast"))
async def cmd_broadcast(message: Message, session: AsyncSession):
    if not _is_staff(message.from_user.id):
        return
    raw = (message.text or "").strip()
    parts = raw.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        return await message.answer(format_nastya_text("используй: /broadcast <текст>"))
    text_to_send = parts[1].strip()
    tg_ids = (await session.execute(select(User.tg_id))).scalars().all()
    ok = 0
    err = 0
    for tg_id in tg_ids:
        try:
            await message.bot.send_message(chat_id=int(tg_id), text=text_to_send)
            ok += 1
        except Exception:
            err += 1
    await message.answer(format_nastya_text(f"Рассылка окончена. Успешно: {ok}, Ошибок: {err}"))

@router.message(Command("promo"))
async def cmd_promo(message: Message, session: AsyncSession):
    if not _is_staff(message.from_user.id):
        return
    parts = (message.text or "").split()
    if len(parts) < 4:
        return await message.answer(format_nastya_text("используй: /promo <код> <жетоны> <кол-во>"))
    code = parts[1].strip().upper()
    try:
        reward = int(parts[2])
        uses = int(parts[3])
    except Exception:
        return await message.answer(format_nastya_text("неверный формат чисел"))
    if not code or reward <= 0 or uses <= 0:
        return await message.answer(format_nastya_text("код/награда/кол-во некорректны"))
    res = await session.execute(select(Promocode).where(Promocode.code == code))
    promo = res.scalar_one_or_none()
    if promo:
        promo.reward = reward
        promo.uses_left = uses
    else:
        promo = Promocode(code=code, reward=reward, uses_left=uses)
        session.add(promo)
    await session.commit()
    await message.answer(format_nastya_text(f"Промокод {code} сохранен: {reward} 💜, активаций: {uses}"))

@router.message(Command("admin_help"))
async def cmd_admin_help(message: Message):
    if not _is_staff(message.from_user.id):
        return
    text = (
        "👑 ПАНЕЛЬ УПРАВЛЕНИЯ NASTYA AI\n\n"
        "📊 Аналитика и Данные\n"
        "• /stats — Глобальная статистика (юзеры, сообщения, жетоны).\n"
        "• /user <tg_id> — Досье пользователя: баланс, язык, статус + кнопки управления.\n"
        "• /logs — Просмотр последних 20 строк ошибок из файла bot.log.\n\n"
        "🕵️ Контроль и Поддержка\n"
        "• /inspect <tg_id> — Режим призрака: читать последние 15 сообщений юзера.\n"
        "• /support <tg_id> <текст> — Отправить личное сообщение пользователю от лица Насти.\n"
        "• /moderate — Проверка и одобрение сценариев из \"Сообщества\".\n\n"
        "📢 Маркетинг и Рассылка\n"
        "• /broadcast <текст> — Массовая рассылка сообщения всем пользователям.\n"
        "• /promo <код> <жетоны> <лимит> — Создать промокод на жетоны.\n\n"
        "⚙️ Техническая часть\n"
        "• /reset_fsm <tg_id> — Сброс состояния пользователя (если он застрял в меню/редакторе).\n"
        "• /ban / /unban <tg_id> — Управление черным списком.\n\n"
        "💎 Экономика и Тарифы\n"
        "• /give [amount] — Начислить жетоны самому себе.\n"
        "• /add_limit <tg_id> <количество> — Увеличить дневной лимит сообщений юзеру.\n"
        "• /set_plan <tg_id?> <код_плана> — Выдать любой тариф (light...vip).\n"
        "• /reset_plan <tg_id?> — Сбросить тариф пользователя до бесплатного (FREE)."
    )
    await message.answer(format_nastya_text(text))

@router.message(Command("inspect"))
async def cmd_inspect(message: Message, session: AsyncSession):
    if not _is_admin(message.from_user.id):
        return
    parts = (message.text or "").split()
    if len(parts) < 2:
        return await message.answer(format_nastya_text("используй: /inspect <tg_id>"))
    try:
        target_tg_id = int(parts[1])
    except Exception:
        return await message.answer(format_nastya_text("неверный id"))
    target_user = (await session.execute(select(User).where(User.tg_id == target_tg_id))).scalar_one_or_none()
    if not target_user:
        return await message.answer(format_nastya_text("пользователь не найден"))
    if not target_user.active_session_id:
        return await message.answer(format_nastya_text("У пользователя нет активной сессии"))
    msgs = (
        await session.execute(
            select(ChatMessage)
            .where(ChatMessage.session_id == target_user.active_session_id)
            .order_by(ChatMessage.id.desc())
            .limit(15)
        )
    ).scalars().all()
    if not msgs:
        return await message.answer(format_nastya_text("В активной сессии нет сообщений"))
    lines = [f"[{m.role}]: {m.content}" for m in reversed(msgs)]
    text = "\n\n".join(lines)
    if len(text) > 3900:
        text = text[-3900:]
    await message.answer(format_nastya_text(text))

@router.message(Command("support"))
async def cmd_support(message: Message, session: AsyncSession):
    if not _is_admin(message.from_user.id):
        return
    raw = (message.text or "").strip()
    parts = raw.split(maxsplit=2)
    if len(parts) < 3:
        return await message.answer(format_nastya_text("используй: /support <tg_id> <текст>"))
    try:
        target_tg_id = int(parts[1])
    except Exception:
        return await message.answer(format_nastya_text("неверный id"))
    body = parts[2].strip()
    if not body:
        return await message.answer(format_nastya_text("текст сообщения пуст"))
    support_msg = (
        f"💌 Сообщение от создателя: {body}\n\n"
        f"*Настя лукаво улыбнулась и передала тебе этот конверт*"
    )
    try:
        await message.bot.send_message(chat_id=target_tg_id, text=format_nastya_text(support_msg))
    except Exception as e:
        return await message.answer(format_nastya_text(f"Не удалось доставить сообщение: {e}"))
    await message.answer(format_nastya_text(f"Сообщение успешно доставлено пользователю {target_tg_id}"))

@router.message(Command("moderate"))
async def cmd_moderate(message: Message, session: AsyncSession):
    if not _is_admin(message.from_user.id):
        return
    await _render_next_moderation(message, session)

@router.callback_query(F.data.startswith("moderate_approve:"))
async def cb_moderate_approve(callback: CallbackQuery, session: AsyncSession):
    if not _is_admin(callback.from_user.id):
        return await callback.answer("нет доступа", show_alert=True)
    try:
        scen_id = int((callback.data or "").split(":", 1)[1])
    except Exception:
        return await callback.answer("ошибка данных", show_alert=True)
    scen = (await session.execute(select(CustomScenario).where(CustomScenario.id == scen_id))).scalar_one_or_none()
    if not scen:
        await callback.answer("сценарий не найден", show_alert=True)
    else:
        scen.is_approved = True
        await session.commit()
        await callback.answer("Сценарий одобрен")
    try:
        await callback.message.delete()
    except Exception:
        pass
    await _render_next_moderation(callback.message, session)

@router.callback_query(F.data.startswith("moderate_delete:"))
async def cb_moderate_delete(callback: CallbackQuery, session: AsyncSession):
    if not _is_admin(callback.from_user.id):
        return await callback.answer("нет доступа", show_alert=True)
    try:
        scen_id = int((callback.data or "").split(":", 1)[1])
    except Exception:
        return await callback.answer("ошибка данных", show_alert=True)
    scen = (await session.execute(select(CustomScenario).where(CustomScenario.id == scen_id))).scalar_one_or_none()
    if not scen:
        await callback.answer("сценарий не найден", show_alert=True)
    else:
        await session.delete(scen)
        await session.commit()
        await callback.answer("Сценарий удален")
    try:
        await callback.message.delete()
    except Exception:
        pass
    await _render_next_moderation(callback.message, session)

@router.message(Command("logs"))
async def cmd_logs(message: Message):
    if not _is_admin(message.from_user.id):
        return
    log_file = Path(__file__).resolve().parent / "bot.log"
    if not log_file.exists():
        return await message.answer(format_nastya_text("Файл bot.log не найден"))
    try:
        content = log_file.read_text(encoding="utf-8", errors="ignore")
    except Exception as e:
        return await message.answer(format_nastya_text(f"Не удалось прочитать лог: {e}"))
    tail = content[-2000:] if len(content) > 2000 else content
    safe = html.escape(tail or "(пусто)")
    await message.answer(f"<pre>{safe}</pre>", parse_mode="HTML")

@router.callback_query(F.data == "back_to_limit")
async def cb_back_to_limit(callback: CallbackQuery, session: AsyncSession, bot: Bot, cfg: Config):
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    ensure_daily_reset(user)
    await session.commit()
    lang = get_lang_code(user)
    text = await build_limit_caption(session, user)
    text = format_nastya_text(text)
    img = _localized_asset(LIMIT_MAIN_IMG, lang)
    try:
        if img and os.path.exists(img):
            media = InputMediaPhoto(media=FSInputFile(img), caption=text, parse_mode="HTML")
            await callback.message.edit_media(media=media, reply_markup=kb_limit_menu(lang))
        else:
            print("UPGRADE BACK ERROR: localized limit image not found")
            if callback.message.photo:
                await callback.message.edit_caption(caption=text, reply_markup=kb_limit_menu(lang), parse_mode="HTML")
            else:
                await callback.message.edit_text(text=text, reply_markup=kb_limit_menu(lang), parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=kb_limit_menu(lang), parse_mode="HTML")
    await callback.answer()

@router.callback_query(F.data == "close_menu")
async def cb_close_menu(callback: CallbackQuery):
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.answer()

@router.callback_query(F.data == "upgrade")
async def cb_upgrade(callback: CallbackQuery, session: AsyncSession):
    user_id = callback.from_user.id
    if user_id in processing_callback_users:
        user = (await session.execute(select(User).where(User.tg_id == callback.from_user.id))).scalar_one_or_none()
        lang = get_lang_code(user)
        await callback.answer(tr(lang, "dont_rush"), show_alert=True)
        return
    processing_callback_users.add(user_id)
    try:
        res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
        user = res.scalar_one_or_none() or await get_or_create_user(session, callback.from_user.id)
        lang = get_lang_code(user)
        text = _upgrade_tab_text("day", lang)
        kb = _kb_upgrade_tabs("day", lang)
        img = _localized_asset(LIMIT_UPGRADE_IMG, lang)
        try:
            if img and os.path.exists(img):
                media = InputMediaPhoto(media=FSInputFile(img), caption=text, parse_mode="HTML")
                await callback.message.edit_media(media=media, reply_markup=kb)
            else:
                print("UPGRADE ERROR: localized upgrade image not found")
                if callback.message.photo:
                    await callback.message.edit_caption(caption=text, reply_markup=kb, parse_mode="HTML")
                else:
                    await callback.message.edit_text(text=text, reply_markup=kb, parse_mode="HTML")
        except Exception as e:
            print(f"UPGRADE OPEN ERROR: {e}")
        await callback.answer()
    finally:
        processing_callback_users.discard(user_id)

@router.callback_query(F.data == "back_to_upgrade")
async def cb_back_to_upgrade(callback: CallbackQuery, session: AsyncSession):
    user_id = callback.from_user.id
    if user_id in processing_callback_users:
        user = (await session.execute(select(User).where(User.tg_id == callback.from_user.id))).scalar_one_or_none()
        lang = get_lang_code(user)
        await callback.answer(tr(lang, "dont_rush"), show_alert=True)
        return
    processing_callback_users.add(user_id)
    try:
        res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
        user = res.scalar_one_or_none() or await get_or_create_user(session, callback.from_user.id)
        await _render_upgrade_tab(callback, "day", get_lang_code(user))
        await callback.answer()
    finally:
        processing_callback_users.discard(user_id)

@router.callback_query(F.data.startswith("upgrade_tab:"))
async def cb_upgrade_tab(callback: CallbackQuery, session: AsyncSession):
    user_id = callback.from_user.id
    if user_id in processing_callback_users:
        user = (await session.execute(select(User).where(User.tg_id == callback.from_user.id))).scalar_one_or_none()
        lang = get_lang_code(user)
        await callback.answer(tr(lang, "dont_rush"), show_alert=True)
        return
    processing_callback_users.add(user_id)
    try:
        tab = (callback.data or "").split(":", 1)[-1]
        res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
        user = res.scalar_one_or_none() or await get_or_create_user(session, callback.from_user.id)
        await _render_upgrade_tab(callback, tab, get_lang_code(user))
        await callback.answer()
    finally:
        processing_callback_users.discard(user_id)

@router.callback_query(F.data == "buy_menu")
async def cb_buy_menu(callback: CallbackQuery, session: AsyncSession):
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none() or await get_or_create_user(session, callback.from_user.id)
    lang = get_lang_code(user)
    kb = kb_buy_menu(lang)
    text = tr(lang, "choose_buy_menu")
    img = _localized_asset(LIMIT_SHOP_IMG, lang)
    try:
        if img and os.path.exists(img):
            media = InputMediaPhoto(media=FSInputFile(img), caption=text)
            await callback.message.edit_media(media=media, reply_markup=kb)
        elif callback.message.photo:
            await callback.message.edit_caption(caption=text, reply_markup=kb)
        else:
            await callback.message.edit_text(text=text, reply_markup=kb)
    except Exception:
        await callback.message.answer(text, reply_markup=kb)
    await callback.answer()

@router.callback_query(F.data == "buy_tokens")
async def cb_buy_tokens(callback: CallbackQuery, session: AsyncSession):
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none() or await get_or_create_user(session, callback.from_user.id)
    lang = get_lang_code(user)
    kb = kb_buy_tokens(lang)
    text = tr(lang, "choose_tokens_pack")
    img = _localized_asset(LIMIT_SHOP_IMG, lang)
    try:
        try:
            await callback.message.delete()
        except Exception:
            pass
        if img and os.path.exists(img):
            await callback.message.answer_photo(FSInputFile(img), caption=text, reply_markup=kb)
        else:
            await callback.message.answer(text, reply_markup=kb)
    except Exception:
        await callback.message.answer(text, reply_markup=kb)
    await callback.answer()

@router.callback_query(F.data == "buy_messages")
async def cb_buy_messages(callback: CallbackQuery, session: AsyncSession):
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none() or await get_or_create_user(session, callback.from_user.id)
    lang = get_lang_code(user)
    kb = kb_buy_messages(lang)
    text = tr(lang, "choose_messages_pack")
    img = _localized_asset(LIMIT_SHOP_IMG, lang)
    try:
        try:
            await callback.message.delete()
        except Exception:
            pass
        if img and os.path.exists(img):
            await callback.message.answer_photo(FSInputFile(img), caption=text, reply_markup=kb)
        else:
            await callback.message.answer(text, reply_markup=kb)
    except Exception:
        await callback.message.answer(text, reply_markup=kb)
    await callback.answer()

@router.callback_query(F.data.startswith("buy_tokens_"))
async def cb_buy_tokens_stars(callback: CallbackQuery, session: AsyncSession):
    key = callback.data or ""
    pack = TOKEN_PACKS.get(key)
    user_res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = user_res.scalar_one_or_none() or await get_or_create_user(session, callback.from_user.id)
    lang = get_lang_code(user)
    if not pack:
        await callback.answer(tr(lang, "token_pack_not_found"), show_alert=True)
        return
    stars = int(pack["stars"])
    usd = _usd_from_stars(stars)
    quantity = int(pack["tokens"])
    title = tr(lang, "token_package_title", quantity=quantity)
    description = _invoice_description(quantity, is_messages=False, user_or_lang=lang)
    crypto_url = await _create_cryptobot_invoice(key, usd, is_messages=False, user_or_lang=lang)
    if not crypto_url:
        await callback.answer(tr(lang, "invoice_crypto_create_error"), show_alert=True)
        return
    kb = _invoice_markup(stars, usd, crypto_url, is_messages=False, user_or_lang=lang)
    try:
        try:
            await callback.message.delete()
        except Exception:
            pass
        await callback.bot.send_invoice(
            chat_id=callback.from_user.id,
            title=title,
            description=description,
            payload=f"stars:{key}:{int(datetime.utcnow().timestamp() * 1000)}",
            currency="XTR",
            prices=[LabeledPrice(label=title, amount=stars)],
            provider_token="",
            photo_url=LIMIT_SHOP_INVOICE_PHOTO_URL,
            photo_width=100,
            photo_height=100,
            reply_markup=kb,
        )
        await callback.answer()
    except Exception as e:
        print(f"TOKEN PACK OPEN ERROR: {e}")
        await callback.answer(tr(lang, "invoice_open_error"), show_alert=True)
        await callback.answer()

@router.callback_query(F.data.startswith("buy_quick5:"))
async def cb_buy_quick5(callback: CallbackQuery, session: AsyncSession):
    scen_key = (callback.data or "").split(":", 1)[-1]
    payload = f"stars:quick5:{scen_key}:{int(datetime.utcnow().timestamp() * 1000)}"
    stars = 20
    usd = 0.40
    user_res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = user_res.scalar_one_or_none() or await get_or_create_user(session, callback.from_user.id)
    lang = get_lang_code(user)
    crypto_url = await _create_cryptobot_invoice(f"quick5:{scen_key}", usd, is_messages=False, user_or_lang=lang)
    if not crypto_url:
        await callback.answer(tr(lang, "invoice_crypto_create_error"), show_alert=True)
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⭐️ 20", pay=True)],
        [InlineKeyboardButton(text="0.40 USDT ₮", url=crypto_url)],
        [InlineKeyboardButton(text=tr(lang, "back"), callback_data=f"buy_quick5_back:{scen_key}")],
    ])
    try:
        try:
            await callback.message.delete()
        except Exception:
            pass
        await callback.message.answer_invoice(
            title=tr(lang, "quick5_title"),
            description=tr(lang, "quick5_description"),
            payload=payload,
            currency="XTR",
            prices=[LabeledPrice(label=tr(lang, "quick5_label"), amount=stars)],
            provider_token="",
            photo_url=LIMIT_SHOP_INVOICE_PHOTO_URL,
            photo_width=100,
            photo_height=100,
            reply_markup=kb,
        )
        await callback.answer()
    except Exception as e:
        print(f"QUICK5 INVOICE ERROR: {e}")
        await callback.answer(tr(lang, "invoice_open_error"), show_alert=True)

@router.callback_query(F.data.startswith("buy_quick5_back:"))
async def cb_buy_quick5_back(callback: CallbackQuery, session: AsyncSession):
    scen_key = (callback.data or "").split(":", 1)[-1]
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    scenario = SCENARIOS.get(scen_key)
    if not scenario:
        await callback.answer("Сюжет не найден", show_alert=True)
        return
    current = int(user.premium_tokens or 0)
    price = int(scenario.get("price", 0) or 0)
    needed = max(0, price - current)
    text, kb = show_insufficient_tokens(needed, current, price, scen_key, get_lang_code(user))
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.message.answer(text, reply_markup=kb)
    await callback.answer()

@router.callback_query(F.data.startswith("buy_msg_"))
async def cb_buy_messages_stars(callback: CallbackQuery, session: AsyncSession):
    key = callback.data or ""
    pack = MESSAGE_PACKS.get(key)
    user_res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = user_res.scalar_one_or_none() or await get_or_create_user(session, callback.from_user.id)
    lang = get_lang_code(user)
    if not pack:
        await callback.answer(tr(lang, "message_pack_not_found"), show_alert=True)
        return
    stars = int(pack["stars"])
    usd = _usd_from_stars(stars)
    quantity = int(pack["messages"])
    title = tr(lang, "message_package_title", quantity=quantity)
    description = _invoice_description(quantity, is_messages=True, user_or_lang=lang)
    crypto_url = await _create_cryptobot_invoice(key, usd, is_messages=True, user_or_lang=lang)
    if not crypto_url:
        await callback.answer(tr(lang, "invoice_crypto_create_error"), show_alert=True)
        return
    kb = _invoice_markup(stars, usd, crypto_url, is_messages=True, user_or_lang=lang)
    try:
        try:
            await callback.message.delete()
        except Exception:
            pass
        await callback.bot.send_invoice(
            chat_id=callback.from_user.id,
            title=title,
            description=description,
            payload=f"stars:{key}:{int(datetime.utcnow().timestamp() * 1000)}",
            currency="XTR",
            prices=[LabeledPrice(label=title, amount=stars)],
            provider_token="",
            photo_url=LIMIT_SHOP_INVOICE_PHOTO_URL,
            photo_width=500,
            photo_height=500,
            reply_markup=kb,
        )
        await callback.answer()
    except Exception as e:
        print(f"MSG PACK OPEN ERROR: {e}")
        await callback.answer(tr(lang, "invoice_open_error"), show_alert=True)
        await callback.answer()

@router.callback_query(F.data.startswith("pay_stars:"))
async def cb_pay_stars_pack(callback: CallbackQuery, session: AsyncSession):
    pack_key = (callback.data or "").split(":", 1)[-1]
    token_pack = TOKEN_PACKS.get(pack_key)
    msg_pack = MESSAGE_PACKS.get(pack_key)
    user_res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = user_res.scalar_one_or_none() or await get_or_create_user(session, callback.from_user.id)
    lang = get_lang_code(user)
    if not token_pack and not msg_pack:
        await callback.answer(tr(lang, "pack_not_found"), show_alert=True)
        return
    stars = int((token_pack or msg_pack)["stars"])
    label = (
        tr(lang, "pay_label_tokens", amount=token_pack["tokens"])
        if token_pack
        else tr(lang, "pay_label_messages", amount=msg_pack["messages"])
    )
    prices = [LabeledPrice(label=label, amount=stars)]
    try:
        await callback.bot.send_invoice(
            chat_id=callback.from_user.id,
            title=tr(lang, "topup_title"),
            description=label,
            payload=f"stars:{pack_key}:{int(datetime.utcnow().timestamp() * 1000)}",
            currency="XTR",
            prices=prices,
            provider_token="",
        )
        await callback.answer()
    except Exception as e:
        print(f"STARS INVOICE ERROR: {e}")
        await callback.answer(tr(lang, "invoice_open_error"), show_alert=True)

@router.callback_query(F.data.startswith("pay_crypto:"))
async def cb_pay_crypto_pack(callback: CallbackQuery, session: AsyncSession):
    pack_key = (callback.data or "").split(":", 1)[-1]
    token_pack = TOKEN_PACKS.get(pack_key)
    msg_pack = MESSAGE_PACKS.get(pack_key)
    user_res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = user_res.scalar_one_or_none() or await get_or_create_user(session, callback.from_user.id)
    lang = get_lang_code(user)
    if not token_pack and not msg_pack:
        await callback.answer(tr(lang, "pack_not_found"), show_alert=True)
        return
    stars = int((token_pack or msg_pack)["stars"])
    usd = _usd_from_stars(stars)
    pay_url = await _create_cryptobot_invoice(pack_key, usd, is_messages=bool(msg_pack), user_or_lang=lang)
    if not pay_url:
        await callback.answer(tr(lang, "invoice_crypto_create_error"), show_alert=True)
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(lang, "pay_crypto_btn", usd=f"{usd:.2f}"), url=pay_url)],
        [InlineKeyboardButton(text=tr(lang, "back_to_choose"), callback_data="back_to_limit")],
    ])
    text = format_nastya_text(tr(lang, "payment_account_ready"))
    try:
        if callback.message.photo:
            await callback.message.edit_caption(caption=text, reply_markup=kb)
        else:
            await callback.message.edit_text(text=text, reply_markup=kb)
    except Exception:
        await callback.message.answer(text, reply_markup=kb)
    await callback.answer()

@router.pre_checkout_query()
async def pre_checkout_handler(pre_checkout_query: PreCheckoutQuery):
    try:
        await pre_checkout_query.answer(ok=True)
    except Exception as e:
        print(f"PRE CHECKOUT ERROR: {e}")

@router.message(F.successful_payment)
async def successful_payment_handler(message: Message, session: AsyncSession, state: FSMContext):
    payment = message.successful_payment
    if not payment:
        return
    payload_raw = payment.invoice_payload or ""
    payload = payload_raw
    payload_parts = []
    if payload_raw.startswith("stars:"):
        payload_parts = payload_raw.split(":")
        payload = payload_parts[1] if len(payload_parts) >= 2 else ""
    res = await session.execute(select(User).where(User.tg_id == message.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, message.from_user.id)
    token_pack = TOKEN_PACKS.get(payload)
    msg_pack = MESSAGE_PACKS.get(payload)
    if token_pack:
        user.premium_tokens = int(user.premium_tokens or 0) + int(token_pack["tokens"])
        result_text = "Твои токены зачислены."
    elif msg_pack:
        user.base_daily_limit = int(user.base_daily_limit or 0) + int(msg_pack["messages"])
        result_text = "Твои сообщения зачислены."
    elif payload == "quick5":
        user.premium_tokens = int(user.premium_tokens or 0) + 5
        await session.commit()
        await message.answer(format_nastya_text("✅ Жетоны зачислены! Теперь открой сюжет еще раз и продолжай."))
        return
    elif payload == "quick_dynamic":
        amount = 0
        entity_type = ""
        entity_id = ""
        try:
            amount = int(payload_parts[2]) if len(payload_parts) > 2 else 0
            entity_type = payload_parts[3] if len(payload_parts) > 3 else ""
            entity_id = payload_parts[4] if len(payload_parts) > 4 else ""
        except Exception:
            amount = 0
        if amount <= 0:
            await message.answer(format_nastya_text("Оплата прошла, но данные быстрого докупа повреждены."))
            return
        user.premium_tokens = int(user.premium_tokens or 0) + amount
        if entity_type == "gift":
            scenario_key = await _active_scenario_key(session, user)
            gift = get_scenario_gift_by_id(scenario_key, entity_id)
            if gift and int(user.premium_tokens or 0) >= int(gift.get("price", 0) or 0):
                lang = get_lang_code(user)
                _ = await _apply_gift_effects(session, user, gift, entity_id, lang, state)
            await session.commit()
            await message.answer(format_nastya_text(tr(user, "gift_quick_paid_done")))
            return
        await session.commit()
        await message.answer(format_nastya_text("✅ Жетоны зачислены."))
        return
    elif payload in {"tariff", "upgrade"}:
        period = payload_parts[2] if len(payload_parts) > 2 else ""
        index = payload_parts[3] if len(payload_parts) > 3 else ""
        plan = UPGRADE_PLANS.get(period, {}).get(index)
        if not plan:
            await message.answer(format_nastya_text("Оплата прошла, но тариф не найден."))
            return
        await _apply_tariff_plan(session, user, plan)
        await session.commit()
        plan_name = tr(user, plan["name_key"])
        expiry_date = user.subscription_expiry.strftime("%d.%m.%Y %H:%M") if user.subscription_expiry else "-"
        success_text = get_success_payment_text(user, plan_name, expiry_date, emoji=_plan_emoji(plan["code"]))
        await message.answer(format_nastya_text(success_text))
        return
    else:
        await message.answer(format_nastya_text("Оплата прошла, но пакет не распознан. Если что-то не так обратитесь в техподдержку"))
        return
    await session.commit()
    await message.answer(
        format_nastya_text(
            f"{result_text}\n"
            "Проверить можно в команде /status\n"
            "Если что-то не так обратитесь в техподдержку\n"
            "Приятного общения❤️"
        )
    )

@router.callback_query(F.data.startswith("pay:"))
async def cb_pay_method(callback: CallbackQuery, session: AsyncSession):
    parts = (callback.data or "").split(":")
    if len(parts) >= 4:
        method = parts[1]
        period = parts[2]
        index = parts[3]
        plan = UPGRADE_PLANS.get(period, {}).get(index)
        if plan:
            res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
            user = res.scalar_one_or_none() or await get_or_create_user(session, callback.from_user.id)
            lang = get_lang_code(user)
            plan_name = tr(lang, plan["name_key"])
            if method == "stars":
                try:
                    await callback.bot.send_invoice(
                        chat_id=callback.from_user.id,
                        title=plan_name,
                        description=tr(lang, "tariff_invoice_desc", plan=plan_name),
                        payload=f"stars:tariff:{period}:{index}:{int(datetime.utcnow().timestamp() * 1000)}",
                        currency="XTR",
                        prices=[LabeledPrice(label=plan_name, amount=int(plan["stars"]))],
                        provider_token="",
                    )
                    await callback.answer()
                except Exception as e:
                    print(f"TARIFF STARS INVOICE ERROR: {e}")
                    await callback.answer(tr(lang, "invoice_open_error"), show_alert=True)
                return
            if method == "crypto":
                usd = float(plan["usd"])
                pay_url = await _create_cryptobot_invoice(f"tariff:{period}:{index}", usd, is_messages=False, user_or_lang=lang)
                if not pay_url:
                    await callback.answer(tr(lang, "invoice_crypto_create_error"), show_alert=True)
                    return
                kb = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text=tr(lang, "pay_crypto_btn", usd=f"{usd:.2f}"), url=pay_url)],
                    [InlineKeyboardButton(text=tr(lang, "back_to_choose"), callback_data=f"upgrade_tab:{UPGRADE_TAB_BY_PERIOD.get(period, 'day')}")],
                ])
                text = format_nastya_text(tr(lang, "payment_account_ready"))
                try:
                    if callback.message.photo:
                        await callback.message.edit_caption(caption=text, reply_markup=kb)
                    else:
                        await callback.message.edit_text(text=text, reply_markup=kb)
                except Exception:
                    await callback.message.answer(text, reply_markup=kb)
                await callback.answer()
                return
            await callback.answer(tr(lang, "payment_method_dev"), show_alert=True)
            return
    await callback.answer("bad data", show_alert=True)

@router.callback_query(F.data.startswith("buy:"))
async def cb_buy_method(callback: CallbackQuery, session: AsyncSession):
    user_id = callback.from_user.id
    res_lang = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user_lang_obj = res_lang.scalar_one_or_none() or await get_or_create_user(session, callback.from_user.id)
    lang = get_lang_code(user_lang_obj)
    if user_id in processing_callback_users:
        await callback.answer(tr(lang, "please_wait"), show_alert=True)
        return
    processing_callback_users.add(user_id)
    try:
        parts = (callback.data or "").split(":")
        if len(parts) != 3:
            await callback.answer("bad data", show_alert=True)
            return
        period = parts[1]
        index = parts[2]
        plan = UPGRADE_PLANS.get(period, {}).get(index)
        if not plan:
            await callback.answer(tr(lang, "pack_not_found"), show_alert=True)
            return
        user = user_lang_obj
        plan_name = tr(user, plan["name_key"])
        usd = float(plan["usd"])
        stars = int(plan["stars"])
        description = _tariff_plan_invoice_desc(plan, lang)
        title = tr(lang, "upgrade_invoice_title", plan=plan_name)
        payload = f"stars:upgrade:{period}:{index}:{int(datetime.utcnow().timestamp() * 1000)}"
        stars_url = None
        try:
            stars_url = await callback.bot.create_invoice_link(
                title=title,
                description=description,
                payload=payload,
                currency="XTR",
                prices=[LabeledPrice(label=title, amount=int(plan["stars"]))],
                provider_token="",
            )
        except Exception:
            await callback.answer(tr(lang, "invoice_open_error"), show_alert=True)
            return
        back_raw = tr(lang, "back").replace("⬅️", "").strip()
        speed_label = tr(lang, "speed_max") if str(plan.get("speed")) == "max" else tr(lang, "speed_high")
        speed_parts = speed_label.split(" ", 1)
        speed_balls = speed_parts[0] if speed_parts else speed_label
        speed_text = speed_parts[1] if len(speed_parts) > 1 else speed_label
        limit_value = int(plan.get("daily_limit", 0) or 0)
        limit_text = tr(lang, "tariff_limit_unlimited") if limit_value >= UNLIMITED_DAILY_LIMIT else tr(lang, "tariff_limit_daily", amount=limit_value)
        plan_emoji = _plan_emoji(plan["code"])
        lines = [
            f"{tr(lang, 'upgrade_invoice_title', plan=f'{plan_emoji} {plan_name}')}",
            f"💬 {tr(lang, 'tariff_plan_limit_label')}: {limit_text}",
            f"⚡️ {tr(lang, 'tariff_plan_speed_label')}: {speed_balls} {speed_text}",
        ]
        bonus_tokens = int(plan.get("bonus_tokens", 0) or 0)
        if bonus_tokens > 0:
            lines.append(f"🎁 {tr(lang, 'tariff_plan_bonus_label')}: {tr(lang, 'tariff_bonus_tokens', amount=bonus_tokens)}")
        elif bool(plan.get("unlock_all")):
            lines.append(f"🔓 {tr(lang, 'tariff_access_label')}: {tr(lang, 'tariff_access_all_open')}")
        lines.append(f"💰 {tr(lang, 'tariff_price_label')}: {stars} ⭐️")
        text = "\n".join(lines)
        crypto_url = await _create_cryptobot_invoice(
            f"upgrade:{period}:{index}",
            usd,
            is_messages=False,
            custom_description=text,
            user_or_lang=lang,
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=f"⭐️ {stars}", url=stars_url)],
            [InlineKeyboardButton(text=tr(lang, "upgrade_crypto_btn", usd=f"{usd:.2f}"), url=crypto_url or "https://t.me/CryptoBot")],
            [InlineKeyboardButton(text=f"⬅️ {back_raw}", callback_data=f"upgrade_tab:{UPGRADE_TAB_BY_PERIOD.get(period, 'day')}")],
        ])
        img = _localized_asset("limit_upgrade", lang)
        try:
            if callback.message.photo and img and os.path.exists(img):
                media = InputMediaPhoto(media=FSInputFile(img), caption=text, parse_mode="HTML")
                await callback.message.edit_media(media=media, reply_markup=kb)
            else:
                if img and os.path.exists(img):
                    await callback.message.answer_photo(FSInputFile(img), caption=text, reply_markup=kb, parse_mode="HTML")
                else:
                    await callback.message.answer(text, reply_markup=kb, parse_mode="HTML")
        except Exception:
            try:
                if img and os.path.exists(img):
                    await callback.message.answer_photo(FSInputFile(img), caption=text, reply_markup=kb, parse_mode="HTML")
                else:
                    await callback.message.answer(text, reply_markup=kb, parse_mode="HTML")
            except Exception:
                await callback.answer(tr(lang, "invoice_open_error"), show_alert=True)
                return
        await callback.answer()
    finally:
        processing_callback_users.discard(user_id)

@router.callback_query(F.data == "tasks")
async def cb_tasks(callback: CallbackQuery, session: AsyncSession):
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none() or await get_or_create_user(session, callback.from_user.id)
    lang = get_lang_code(user)
    kb = kb_tasks(CHANNEL_URL, lang)
    text = (
        f"<b>{tr(lang, 'tasks_title')}</b>\n"
        f"{tr(lang, 'tasks_body')}\n\n"
        f"1. <b>{tr(lang, 'tasks_sub')}:</b> {tr(lang, 'tasks_sub_desc')}\n"
        f"2. <b>{tr(lang, 'tasks_invite')}:</b> {tr(lang, 'tasks_invite_desc')}"
    )
    img = _localized_asset("tariffs", lang)
    try:
        if img and os.path.exists(img):
            media = InputMediaPhoto(media=FSInputFile(img), caption=text, parse_mode="HTML")
            await callback.message.edit_media(media=media, reply_markup=kb)
        else:
            if callback.message.photo:
                await callback.message.edit_caption(caption=text, reply_markup=kb, parse_mode="HTML")
            else:
                await callback.message.edit_text(text=text, reply_markup=kb, parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()

@router.callback_query(F.data == "refund")
async def cb_refund(callback: CallbackQuery, session: AsyncSession):
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    lang = get_lang_code(user)
    kb = kb_refund(ADMIN_URL, lang)
    text = (
        f"<b>{tr(lang, 'refund_title')}</b>\n"
        f"{tr(lang, 'refund_body')}\n\n"
        f"<b>{tr(lang, 'support_id')}:</b> <code>{user.tg_id}</code>"
    )
    img = _localized_asset("tariffs", lang)
    try:
        if img and os.path.exists(img):
            media = InputMediaPhoto(media=FSInputFile(img), caption=text, parse_mode="HTML")
            await callback.message.edit_media(media=media, reply_markup=kb)
        else:
            if callback.message.photo:
                await callback.message.edit_caption(caption=text, reply_markup=kb, parse_mode="HTML")
            else:
                await callback.message.edit_text(text=text, reply_markup=kb, parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()

async def is_subscribed(bot: Bot, tg_id: int, channel_tag: str) -> bool:
    try:
        member = await bot.get_chat_member(chat_id=channel_tag, user_id=tg_id)
        return member.status in {"member", "administrator", "creator"}
    except:
        return False

@router.callback_query(F.data == "check_sub")
async def cb_check_sub(callback: CallbackQuery, session: AsyncSession):
    ok = await is_subscribed(callback.bot, callback.from_user.id, CHANNEL_TAG)
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    lang = get_lang_code(user)
    if ok and not user.sub_bonus_claimed:
        user.base_daily_limit = int(user.base_daily_limit or 0) + 5
        user.sub_bonus_claimed = True
        await session.commit()
        await callback.answer(tr(lang, "bonus_activated"), show_alert=True)
    elif ok and user.sub_bonus_claimed:
        await callback.answer(tr(lang, "bonus_already_active"), show_alert=True)
    else:
        await callback.answer(tr(lang, "bonus_not_subscribed"), show_alert=True)
    text = format_nastya_text(await build_limit_caption(session, user))
    img = _localized_asset("tariffs", lang)
    try:
        if img and os.path.exists(img):
            media = InputMediaPhoto(media=FSInputFile(img), caption=text, parse_mode="HTML")
            await callback.bot.edit_message_media(
                chat_id=callback.message.chat.id,
                message_id=callback.message.message_id,
                media=media,
                reply_markup=kb_limit_menu(lang),
            )
        else:
            if callback.message.photo:
                await callback.message.edit_caption(caption=text, reply_markup=kb_limit_menu(lang), parse_mode="HTML")
            else:
                await callback.message.edit_text(text=text, reply_markup=kb_limit_menu(lang), parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=kb_limit_menu(lang), parse_mode="HTML")

@router.callback_query(F.data == "show_ref")
async def cb_show_ref(callback: CallbackQuery, session: AsyncSession):
    me = await callback.bot.get_me()
    username = getattr(me, "username", None) or "NastyaBot"
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    lang = get_lang_code(user)
    link = f"https://t.me/{username}?start={user.tg_id}"
    text = (
        f"<b>{tr(lang, 'ref_link_title')}</b>\n"
        f"{tr(lang, 'ref_link_body')}\n\n"
        f"<code>{link}</code>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(lang, "back"), callback_data="back_to_tasks")],
    ])
    img = _localized_asset("tariffs", lang)
    try:
        if img and os.path.exists(img):
            media = InputMediaPhoto(media=FSInputFile(img), caption=text, parse_mode="HTML")
            await callback.message.edit_media(media=media, reply_markup=kb)
        else:
            if callback.message.photo:
                await callback.message.edit_caption(caption=text, reply_markup=kb, parse_mode="HTML")
            else:
                await callback.message.edit_text(text=text, reply_markup=kb, parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()

@router.callback_query(F.data == "back_to_tasks")
async def cb_back_to_tasks(callback: CallbackQuery, session: AsyncSession):
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none() or await get_or_create_user(session, callback.from_user.id)
    lang = get_lang_code(user)
    kb = kb_tasks(CHANNEL_URL, lang)
    text = (
        f"<b>{tr(lang, 'tasks_title')}</b>\n"
        f"{tr(lang, 'tasks_body')}\n\n"
        f"1. <b>{tr(lang, 'tasks_sub')}:</b> {tr(lang, 'tasks_sub_desc')}\n"
        f"2. <b>{tr(lang, 'tasks_invite')}:</b> {tr(lang, 'tasks_invite_desc')}"
    )
    img = _localized_asset("tariffs", lang)
    try:
        if img and os.path.exists(img):
            media = InputMediaPhoto(media=FSInputFile(img), caption=text, parse_mode="HTML")
            await callback.message.edit_media(media=media, reply_markup=kb)
        else:
            if callback.message.photo:
                await callback.message.edit_caption(caption=text, reply_markup=kb, parse_mode="HTML")
            else:
                await callback.message.edit_text(text=text, reply_markup=kb, parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()

@router.message(Command(commands=["treat"], ignore_case=True))
async def cmd_gift(message: Message, session: AsyncSession):
    res = await session.execute(select(User).where(User.tg_id == message.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, message.from_user.id)
    scenario_key = await _active_scenario_key(session, user)
    lang = get_lang_code(user)
    await message.answer(
        format_nastya_text(tr(lang, "gift_menu_title")),
        reply_markup=kb_gift(user, scenario_key),
    )

@router.callback_query(F.data.startswith("gift:"))
async def cb_gift(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    gift_id = (callback.data or "").split(":", 1)[-1]
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    scenario_key = await _active_scenario_key(session, user)
    gift = get_scenario_gift_by_id(scenario_key, gift_id)
    lang = get_lang_code(user)
    if not gift:
        txt = format_nastya_text(tr(user, "gift_thanks"))
        try:
            if callback.message.photo:
                await callback.message.edit_caption(caption=txt)
            else:
                await callback.message.edit_text(text=txt)
        except Exception:
            await callback.message.answer(txt)
        await callback.answer()
        return
    price = int(gift.get("price", 0) or 0)
    if (user.premium_tokens or 0) < price:
        needed = max(1, price - int(user.premium_tokens or 0))
        amount_to_buy = max(5, needed)
        txt = format_nastya_text(tr(user, "gift_quick_needed", needed=needed, amount=amount_to_buy))
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=tr(user, "gift_quick_buy_btn", amount=amount_to_buy), callback_data=f"buy_quick_dynamic:{amount_to_buy}:gift:{gift_id}")],
            [InlineKeyboardButton(text=tr(user, "gift_other_packs_btn"), callback_data="buy_tokens")],
            [InlineKeyboardButton(text=tr(user, "back"), callback_data="gift_back_menu")],
        ])
        try:
            if callback.message.photo:
                await callback.message.edit_caption(caption=txt, reply_markup=kb)
            else:
                await callback.message.edit_text(text=txt, reply_markup=kb)
        except Exception:
            await callback.message.answer(txt, reply_markup=kb)
        await callback.answer()
        return
    txt_raw = await _apply_gift_effects(session, user, gift, gift_id, lang, state)
    await session.commit()
    txt = format_nastya_text(txt_raw)
    try:
        if callback.message.photo:
            await callback.message.edit_caption(caption=txt)
        else:
            await callback.message.edit_text(text=txt)
    except Exception:
        await callback.message.answer(txt)
    await callback.answer()

@router.callback_query(F.data == "gift_back_menu")
async def cb_gift_back_menu(callback: CallbackQuery, session: AsyncSession):
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none() or await get_or_create_user(session, callback.from_user.id)
    scenario_key = await _active_scenario_key(session, user)
    text = format_nastya_text(tr(user, "gift_menu_title"))
    kb = kb_gift(user, scenario_key)
    try:
        if callback.message.photo:
            await callback.message.edit_caption(caption=text, reply_markup=kb)
        else:
            await callback.message.edit_text(text=text, reply_markup=kb)
    except Exception:
        await callback.message.answer(text, reply_markup=kb)
    await callback.answer()

@router.callback_query(F.data.startswith("buy_quick_dynamic:"))
async def cb_buy_quick_dynamic(callback: CallbackQuery, session: AsyncSession):
    parts = (callback.data or "").split(":")
    if len(parts) < 4:
        await callback.answer("bad data", show_alert=True)
        return
    try:
        amount = int(parts[1])
    except Exception:
        await callback.answer("bad amount", show_alert=True)
        return
    entity_type = parts[2]
    entity_id = parts[3]
    if amount <= 0:
        await callback.answer("bad amount", show_alert=True)
        return
    user = (await session.execute(select(User).where(User.tg_id == callback.from_user.id))).scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    lang = get_lang_code(user)
    stars = int(amount * 4)
    usd = _usd_from_stars(stars)
    payload = f"stars:quick_dynamic:{amount}:{entity_type}:{entity_id}:{int(datetime.utcnow().timestamp() * 1000)}"
    crypto_url = await _create_cryptobot_invoice(
        f"quick_dynamic:{amount}:{entity_type}:{entity_id}",
        usd,
        is_messages=False,
        user_or_lang=lang,
    )
    if not crypto_url:
        await callback.answer(tr(lang, "invoice_crypto_create_error"), show_alert=True)
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"⭐️ {stars}", pay=True)],
        [InlineKeyboardButton(text=f"{usd:.2f} USDT ₮", url=crypto_url)],
        [InlineKeyboardButton(text=tr(lang, "back"), callback_data="gift_back_menu")],
    ])
    try:
        try:
            await callback.message.delete()
        except Exception:
            pass
        await callback.message.answer_invoice(
            title=tr(lang, "gift_quick_title", amount=amount),
            description=tr(lang, "gift_quick_description", amount=amount),
            payload=payload,
            currency="XTR",
            prices=[LabeledPrice(label=tr(lang, "gift_quick_label", amount=amount), amount=stars)],
            provider_token="",
            photo_url=LIMIT_SHOP_INVOICE_PHOTO_URL,
            photo_width=100,
            photo_height=100,
            reply_markup=kb,
        )
        await callback.answer()
    except Exception as e:
        print(f"QUICK DYNAMIC INVOICE ERROR: {e}")
        await callback.answer(tr(lang, "invoice_open_error"), show_alert=True)

@router.callback_query(F.data.startswith("style:"))
async def cb_style_set(callback: CallbackQuery, session: AsyncSession):
    style = (callback.data or "").split(":", 1)[-1]
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    user.image_style = style
    try:
        if callback.message.photo:
            base = (callback.message.caption or "").strip()
            txt = (base + f"\n\nстиль установлен: {style}").strip()
            await callback.message.edit_caption(caption=txt)
        else:
            base = (callback.message.text or "").strip()
            txt = (base + f"\n\nстиль установлен: {style}").strip()
            await callback.message.edit_text(text=txt)
    except Exception:
        pass
    await callback.answer(f"стиль установлен: {style}", show_alert=False)
