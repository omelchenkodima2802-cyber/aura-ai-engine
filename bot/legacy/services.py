from bot.legacy.models import User
from sqlalchemy.ext.asyncio import AsyncSession

INTEREST_MAPS = {
    "ru": [
        (91, "✨ Легендарная синхронность"),
        (76, "🤝 Лучшие напарники"),
        (61, "🤝 Надёжный союз"),
        (46, "✨ Слаженная команда"),
        (31, "🤝 Твой верный гид"),
        (16, "✨ Осторожный контакт"),
        (0, "🧊 Холодная дистанция"),
    ],
    "uk": [
        (91, "✨ Легендарна синхронність"),
        (76, "🤝 Найкращі напарники"),
        (61, "🤝 Надійний союз"),
        (46, "✨ Злагоджена команда"),
        (31, "🤝 Твій вірний гід"),
        (16, "✨ Обережний контакт"),
        (0, "🧊 Холодна дистанція"),
    ],
    "en": [
        (91, "✨ Legendary Sync"),
        (76, "🤝 Best Partners"),
        (61, "🤝 Reliable Alliance"),
        (46, "✨ Solid Teamwork"),
        (31, "🤝 Your Trusted Guide"),
        (16, "✨ Cautious Contact"),
        (0, "🧊 Cold Distance"),
    ],
}

def _lang(user_or_lang: User | str | None) -> str:
    value = (user_or_lang if isinstance(user_or_lang, str) else getattr(user_or_lang, "language", "ru")) or "ru"
    value = str(value).lower().strip()
    return value if value in {"ru", "uk", "en"} else "ru"

def get_interest_level_name(level: int, user_or_lang: User | str | None = "ru") -> str:
    """Returns localized title for the given interest level."""
    level = max(0, min(100, int(level or 0)))
    levels = INTEREST_MAPS[_lang(user_or_lang)]
    for threshold, name in levels:
        if level >= threshold:
            return name
    return levels[-1][1]

def get_interest_bucket(level: int) -> int:
    """Returns a bucket number for change detection."""
    level = max(0, min(100, int(level or 0)))
    levels = INTEREST_MAPS["ru"]
    for i, (threshold, _) in enumerate(levels):
        if level >= threshold:
            return len(levels) - i
    return 0

def get_current_interest(user: User) -> int:
    """Fetches interest level based on the active scenario."""
    return user.interest_alley or 30

def set_current_interest(user: User, value: int):
    """Sets interest level for the active scenario."""
    val = max(0, min(100, value))
    user.interest_alley = val
