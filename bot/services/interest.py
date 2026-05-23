from __future__ import annotations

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


def get_interest_level_name(level: int, lang: str = "ru") -> str:
    level = max(0, min(100, int(level or 0)))
    rows = INTEREST_MAPS.get(lang, INTEREST_MAPS["ru"])
    for threshold, title in rows:
        if level >= threshold:
            return title
    return rows[-1][1]
