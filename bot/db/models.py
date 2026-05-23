from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    tg_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    referrer_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    user_name: Mapped[str | None] = mapped_column(String(64))
    image_style: Mapped[str] = mapped_column(String(32), default="cinematic")
    status_18: Mapped[int] = mapped_column(default=1)
    interest_alley: Mapped[int] = mapped_column(Integer, default=45)
    interest_marriage: Mapped[int] = mapped_column(Integer, default=45)
    active_session_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    base_daily_limit: Mapped[int] = mapped_column(Integer, default=50)
    extra_messages_today: Mapped[int] = mapped_column(Integer, default=0)
    messages_used_today: Mapped[int] = mapped_column(Integer, default=0)
    subscription_expiry: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    premium_tokens: Mapped[int] = mapped_column(Integer, default=8)
    total_messages_sent: Mapped[int] = mapped_column(Integer, default=0)
    referral_count: Mapped[int] = mapped_column(Integer, default=0)
    current_tariff: Mapped[str] = mapped_column(String(32), default="FIRST_DAY")
    current_scenario: Mapped[str] = mapped_column(String(64), default="neon_case")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_bonus_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    sub_bonus_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ref_bonus_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    sub_bonus_claimed: Mapped[bool] = mapped_column(Boolean, default=False)
    link_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    answers_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    mood: Mapped[str] = mapped_column(String(32), default="focused")
    language: Mapped[str] = mapped_column(String(8), default="ru")
    is_banned: Mapped[bool] = mapped_column(Boolean, default=False)
    last_notebook_update: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    unlocked_scenarios: Mapped[str | None] = mapped_column(Text, nullable=True, default="[]")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    session_id: Mapped[int | None] = mapped_column(ForeignKey("dialogue_sessions.id"), nullable=True)
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)


class ReferralBonus(Base):
    __tablename__ = "referral_bonus"

    id: Mapped[int] = mapped_column(primary_key=True)
    referrer_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    bonus_amount: Mapped[int] = mapped_column(Integer, default=30)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class DialogueSession(Base):
    __tablename__ = "dialogue_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    scenario_key: Mapped[str] = mapped_column(String(64))
    user_name_at_start: Mapped[str | None] = mapped_column(String(64), nullable=True)
    saved_interest: Mapped[int] = mapped_column(Integer, default=45)
    msg_count_for_memory: Mapped[int] = mapped_column(Integer, default=0)
    msg_count_for_gallery: Mapped[int] = mapped_column(Integer, default=0)
    last_message_preview: Mapped[str | None] = mapped_column(Text, nullable=True)
    memory: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    facts = relationship("MemoryFact", backref="session", cascade="all, delete-orphan")


class MemoryFact(Base):
    __tablename__ = "memory_facts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("dialogue_sessions.id"))
    fact_text: Mapped[str] = mapped_column(String(255))
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())


class NotebookEntry(Base):
    __tablename__ = "notebook_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    session_id: Mapped[int | None] = mapped_column(ForeignKey("dialogue_sessions.id"), nullable=True)
    content: Mapped[str] = mapped_column(Text)
    discovery_context: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())


class CustomScenario(Base):
    __tablename__ = "custom_scenarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    author_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(128))
    char_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    appearance: Mapped[str | None] = mapped_column(Text, nullable=True)
    clothing: Mapped[str | None] = mapped_column(Text, nullable=True)
    personality: Mapped[str | None] = mapped_column(Text, nullable=True)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    preferences: Mapped[str | None] = mapped_column(Text, nullable=True)
    first_msg: Mapped[str | None] = mapped_column(Text, nullable=True)
    player_actions: Mapped[str | None] = mapped_column(Text, nullable=True)
    world: Mapped[str | None] = mapped_column(Text, nullable=True)
    scene_desc: Mapped[str | None] = mapped_column(Text, nullable=True)
    memory_fact: Mapped[str | None] = mapped_column(Text, nullable=True)
    location: Mapped[str | None] = mapped_column(String(256), nullable=True)
    creativity: Mapped[str | None] = mapped_column(String(32), nullable=True)
    media: Mapped[str | None] = mapped_column(String(128), nullable=True)
    preview: Mapped[str | None] = mapped_column(Text, nullable=True)
    privacy: Mapped[str | None] = mapped_column(String(32), nullable=True)
    final: Mapped[str | None] = mapped_column(String(32), nullable=True)
    intro_text: Mapped[str] = mapped_column(Text)
    location_context: Mapped[str] = mapped_column(String(256))
    is_public: Mapped[bool] = mapped_column(Boolean, default=True)
    is_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    price: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())


class UnlockedGalleryImage(Base):
    __tablename__ = "unlocked_gallery_images"
    __table_args__ = (UniqueConstraint("user_id", "scenario_key", "image_index", name="uq_gallery_user_scenario_image"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    scenario_key: Mapped[str] = mapped_column(String(64), index=True)
    image_index: Mapped[int] = mapped_column(Integer)


class GalleryMedia(Base):
    __tablename__ = "gallery_media"
    __table_args__ = (UniqueConstraint("scenario_key", "image_index", name="uq_gallery_media_scenario_image"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scenario_key: Mapped[str] = mapped_column(String(64), index=True)
    image_index: Mapped[int] = mapped_column(Integer)
    file_id: Mapped[str] = mapped_column(Text)


class Promocode(Base):
    __tablename__ = "promocodes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    reward: Mapped[int] = mapped_column(Integer, nullable=False)
    uses_left: Mapped[int] = mapped_column(Integer, nullable=False)


class UsedPromo(Base):
    __tablename__ = "used_promos"
    __table_args__ = (UniqueConstraint("user_id", "promo_id", name="uq_used_promo_user_promo"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    promo_id: Mapped[int] = mapped_column(ForeignKey("promocodes.id"), index=True)
