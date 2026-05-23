from __future__ import annotations

import json
from datetime import datetime, timedelta

from sqlalchemy import delete, func, inspect, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from config import load_config

from bot.data.scenarios import DEFAULT_SCENARIO_KEY, normalize_scenario_key
from bot.db.models import Base, ChatMessage, DialogueSession, MemoryFact, NotebookEntry, ReferralBonus, User

cfg = load_config()

engine: AsyncEngine | None = None
async_session = async_sessionmaker(expire_on_commit=False, class_=AsyncSession)


def _ensure_engine() -> AsyncEngine:
    global engine
    if engine is not None:
        return engine
    if not cfg.database_url:
        raise RuntimeError("DATABASE_URL is empty")
    connect_args = {"ssl": True} if cfg.database_url.startswith("postgresql+asyncpg://") else {}
    engine = create_async_engine(cfg.database_url, connect_args=connect_args, pool_pre_ping=True)
    async_session.configure(bind=engine)
    return engine


async def init_db() -> None:
    db_engine = _ensure_engine()
    async with db_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        has_extra_messages_today = await conn.run_sync(
            lambda sync_conn: "extra_messages_today" in {col["name"] for col in inspect(sync_conn).get_columns("users")}
        )
        if not has_extra_messages_today:
            await conn.execute(text("ALTER TABLE users ADD COLUMN extra_messages_today INTEGER NOT NULL DEFAULT 0"))


async def get_or_create_user(session: AsyncSession, tg_id: int, referrer_id: int | None = None) -> User:
    result = await session.execute(select(User).where(User.tg_id == tg_id))
    user = result.scalar_one_or_none()
    if user:
        if user.current_scenario:
            user.current_scenario = normalize_scenario_key(user.current_scenario)
        return user
    user = User(
        tg_id=tg_id,
        referrer_id=referrer_id,
        created_at=datetime.utcnow(),
        current_tariff="FIRST_DAY",
        current_scenario=DEFAULT_SCENARIO_KEY,
        premium_tokens=8,
        interest_alley=45,
        interest_marriage=45,
        unlocked_scenarios=json.dumps([], ensure_ascii=False),
    )
    session.add(user)
    await session.flush()
    return user


def ensure_daily_reset(user: User) -> None:
    now = datetime.utcnow()
    if user.subscription_expiry and user.subscription_expiry < now:
        user.current_tariff = "FREE"
        user.base_daily_limit = 50
        user.subscription_expiry = None
    if user.last_message_at and user.last_message_at.date() != now.date():
        user.messages_used_today = 0
        user.extra_messages_today = 0
    user.last_message_at = now


def get_effective_daily_limit(user: User) -> int:
    return int(user.base_daily_limit or 0) + int(user.extra_messages_today or 0)


async def fetch_last_messages(session: AsyncSession, user_id: int, session_id: int | None = None, limit: int = 10) -> list[ChatMessage]:
    stmt = select(ChatMessage).where(ChatMessage.user_id == user_id)
    if session_id is not None:
        stmt = stmt.where(ChatMessage.session_id == session_id)
    stmt = stmt.order_by(ChatMessage.id.desc()).limit(limit)
    result = await session.execute(stmt)
    messages = list(result.scalars().all())
    messages.reverse()
    return messages


async def get_active_dialogue(session: AsyncSession, user: User) -> DialogueSession | None:
    if not user.active_session_id:
        return None
    result = await session.execute(
        select(DialogueSession).where(DialogueSession.id == user.active_session_id, DialogueSession.user_id == user.id)
    )
    return result.scalar_one_or_none()


async def create_dialogue_session(
    session: AsyncSession,
    user: User,
    scenario_key: str,
    user_name_at_start: str | None = None,
    initial_memory: str | None = None,
    opening_message: str | None = None,
) -> DialogueSession:
    scenario_key = normalize_scenario_key(scenario_key)
    ds = DialogueSession(
        user_id=user.id,
        scenario_key=scenario_key,
        user_name_at_start=(user_name_at_start or user.user_name or "").strip() or None,
        saved_interest=45,
        last_message_preview=opening_message or "",
        updated_at=datetime.utcnow(),
    )
    session.add(ds)
    await session.flush()
    if initial_memory:
        session.add(MemoryFact(session_id=ds.id, fact_text=initial_memory[:150], is_pinned=True))
    if opening_message:
        session.add(ChatMessage(user_id=user.id, session_id=ds.id, role="assistant", content=opening_message))
    user.current_scenario = scenario_key
    user.active_session_id = ds.id
    return ds


async def get_memory_facts(session: AsyncSession, session_id: int) -> list[MemoryFact]:
    result = await session.execute(
        select(MemoryFact).where(MemoryFact.session_id == session_id).order_by(MemoryFact.created_at.asc(), MemoryFact.id.asc())
    )
    return list(result.scalars().all())


async def upsert_memory_fact(session: AsyncSession, session_id: int, fact_text: str, pin: bool = False) -> bool:
    text = (fact_text or "").strip()[:150]
    if not text:
        return False
    facts = await get_memory_facts(session, session_id)
    if len(facts) < 10:
        session.add(MemoryFact(session_id=session_id, fact_text=text, is_pinned=pin))
        return True
    for fact in facts:
        if not fact.is_pinned:
            fact.fact_text = text
            if pin:
                fact.is_pinned = True
            return True
    return False


async def clear_user_chat_history(session: AsyncSession, user: User) -> None:
    await session.execute(delete(ChatMessage).where(ChatMessage.user_id == user.id))


async def get_notebook_entries(session: AsyncSession, user_id: int) -> list[NotebookEntry]:
    result = await session.execute(
        select(NotebookEntry).where(NotebookEntry.user_id == user_id).order_by(NotebookEntry.created_at.desc(), NotebookEntry.id.desc())
    )
    return list(result.scalars().all())


async def add_notebook_entry(session: AsyncSession, user_id: int, session_id: int | None, content: str, discovery_context: str | None = None) -> None:
    session.add(
        NotebookEntry(
            user_id=user_id,
            session_id=session_id,
            content=(content or "").strip(),
            discovery_context=(discovery_context or "").strip() or None,
        )
    )


async def grant_referral_bonus_if_possible(session: AsyncSession, referrer_tg_id: int) -> bool:
    result = await session.execute(select(User).where(User.tg_id == referrer_tg_id))
    referrer = result.scalar_one_or_none()
    if not referrer:
        return False
    now = datetime.utcnow()
    active = await session.execute(
        select(ReferralBonus).where(ReferralBonus.referrer_id == referrer.id, ReferralBonus.expires_at > now)
    )
    if len(list(active.scalars().all())) >= 6:
        return False
    session.add(ReferralBonus(referrer_id=referrer.id, bonus_amount=30, expires_at=now + timedelta(days=5)))
    referrer.referral_count = min(6, int(referrer.referral_count or 0) + 1)
    referrer.ref_bonus_expires_at = now + timedelta(days=5)
    return True


async def get_stats_snapshot(session: AsyncSession) -> tuple[int, int, int, list[tuple[str, int]]]:
    users_total = (await session.execute(select(func.count(User.id)))).scalar() or 0
    sessions_total = (await session.execute(select(func.count(DialogueSession.id)))).scalar() or 0
    msgs_total = (await session.execute(select(func.coalesce(func.sum(User.total_messages_sent), 0)))).scalar() or 0
    top_rows = (
        await session.execute(
            select(DialogueSession.scenario_key, func.count(DialogueSession.id).label("cnt"))
            .group_by(DialogueSession.scenario_key)
            .order_by(func.count(DialogueSession.id).desc())
            .limit(5)
        )
    ).all()
    return int(users_total), int(sessions_total), int(msgs_total), [(str(key), int(cnt)) for key, cnt in top_rows]
