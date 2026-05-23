from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.sql import select, delete
from datetime import datetime, timedelta
from config import load_config
from bot.legacy.models import Base, User, ChatMessage, ReferralBonus

cfg = load_config()

# Використовуємо саме database_url
engine = create_async_engine(
    cfg.database_url,
    connect_args={"ssl": True},
    pool_pre_ping=True
)

async_session = async_sessionmaker(
    bind=engine,
    expire_on_commit=False,
    class_=AsyncSession
)

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

async def get_or_create_user(session: AsyncSession, tg_id: int, referrer_id: int = None) -> User:
    stmt = select(User).where(User.tg_id == tg_id)
    result = await session.execute(stmt)
    user = result.scalar_one_or_none()
    if user:
        return user
    user = User(
        tg_id=tg_id,
        referrer_id=referrer_id,
        created_at=datetime.utcnow(),
        status_18=0,
        current_tariff="FIRST_DAY",
        current_scenario="alley",
        interest_alley=45,
        interest_marriage=60,
        premium_tokens=8,
    )
    session.add(user)
    await session.flush()
    return user

async def fetch_last_messages(session: AsyncSession, user_id: int):
    stmt = select(ChatMessage).where(ChatMessage.user_id == user_id).order_by(ChatMessage.id.desc()).limit(10)
    result = await session.execute(stmt)
    msgs = list(result.scalars().all())
    msgs.reverse()
    return msgs

def ensure_daily_reset(user: User) -> None:
    now = datetime.utcnow()
    if user.subscription_expiry and user.subscription_expiry < now:
        user.current_tariff = "FREE"
        user.base_daily_limit = 50
        user.subscription_expiry = None
    if user.last_message_at and user.last_message_at.date() != now.date():
        user.messages_used_today = 0
    base_limit = int(user.base_daily_limit or 0)
    daily_limit_today = base_limit
    sub_expires_at = getattr(user, "sub_bonus_expires_at", None)
    if sub_expires_at and sub_expires_at > now:
        daily_limit_today += 5
    ref_expires_at = getattr(user, "ref_bonus_expires_at", None)
    if ref_expires_at and ref_expires_at > now:
        active_referrals = min(6, int(getattr(user, "referral_count", 0) or 0))
        daily_limit_today += 30 * active_referrals
    setattr(user, "daily_limit_today", daily_limit_today)
    user.last_message_at = now

async def grant_referral_bonus_if_possible(session: AsyncSession, referrer_tg_id: int) -> bool:
    referrer_res = await session.execute(select(User).where(User.tg_id == referrer_tg_id))
    referrer = referrer_res.scalar_one_or_none()
    if not referrer:
        return False
    now = datetime.utcnow()
    active_res = await session.execute(
        select(ReferralBonus).where(
            ReferralBonus.referrer_id == referrer.id,
            ReferralBonus.expires_at > now
        )
    )
    active_count = len(active_res.scalars().all())
    if active_count >= 6:
        return False
    session.add(
        ReferralBonus(
            referrer_id=referrer.id,
            bonus_amount=30,
            expires_at=now + timedelta(days=5),
        )
    )
    return True

async def get_current_max_limit(session: AsyncSession, user: User) -> int:
    now = datetime.utcnow()
    if user.created_at and (now - user.created_at) < timedelta(hours=24):
        standard_base = 99
    else:
        standard_base = 30
    db_base = int(user.base_daily_limit or 0)
    base = max(standard_base, db_base)
    bonus = 5 if user.sub_bonus_claimed else 0
    res = await session.execute(
        select(ReferralBonus).where(ReferralBonus.referrer_id == user.id, ReferralBonus.expires_at > now)
    )
    referral_bonus_total = 0
    for rb in res.scalars().all():
        referral_bonus_total += rb.bonus_amount or 30
    bonus += min(180, referral_bonus_total)
    return base + bonus
