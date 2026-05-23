from __future__ import annotations

from typing import Any

SCENARIOS: dict[str, dict[str, Any]] = {
    "alley": {
        "name": {"ru": "🌑 Ночная аллея", "uk": "🌑 Нічна алея", "en": "🌑 Night Alley"},
        "teaser": {
            "ru": "Ночной город, мокрый асфальт и ниточка улик, ведущая в трущобы. Aura AI работает как напарник и проводник.",
            "uk": "Нічне місто, мокрий асфальт і нитка доказів, що веде в нетрі. Aura AI працює як напарник і провідник.",
            "en": "A night city, wet asphalt, and a thread of evidence into the slums. Aura AI works as your partner and guide.",
        },
        "intro_text": {
            "ru": "*Aura AI сверяет карту квартала и фиксирует два прохода* Здесь легко потерять след, если идти на эмоциях. Держись рядом: проверим камеры, свидетелей и маршрут — шаг за шагом.",
            "uk": "*Aura AI звіряє мапу кварталу й позначає два проходи* Тут легко втратити слід, якщо діяти на емоціях. Тримайся поруч: перевіримо камери, свідків і маршрут — крок за кроком.",
            "en": "*Aura AI checks the district map and marks two passages* It is easy to lose the trail if you rush. Stay close: we will verify cameras, witnesses, and the route—step by step.",
        },
        "location_context": "night city alleyways, rain, quiet investigation",
        "difficulty": {"ru": "Низкая", "uk": "Низька", "en": "Low"},
        "starting_interest": 45,
        "price": 0,
        "gifts": [],
    },
    "magic_academy": {
        "name": {"ru": "🎓 Академия магии", "uk": "🎓 Академія магії", "en": "🎓 Magic Academy"},
        "teaser": {
            "ru": "Запретная библиотека, взломанные печати и руны, которые «не должны» работать. Это расследование, а не дуэль.",
            "uk": "Заборонена бібліотека, зламані печаті й руни, що «не повинні» працювати. Це розслідування, а не дуель.",
            "en": "A forbidden library, broken seals, and runes that should not work. This is an investigation, not a duel.",
        },
        "intro_text": {
            "ru": "*Aura AI разворачивает свиток и достает перчатки* Мы работаем аккуратно: следы, печати, доступы. Начнем с осмотра зала и списка тех, кто заходил сюда ночью.",
            "uk": "*Aura AI розгортає сувій і дістає рукавички* Працюємо обережно: сліди, печаті, доступи. Почнемо з огляду зали та списку тих, хто заходив сюди вночі.",
            "en": "*Aura AI unrolls a parchment and pulls out gloves* We work carefully: traces, seals, access logs. We start with the hall inspection and the list of who entered at night.",
        },
        "location_context": "forbidden academy library, runic traces, quiet tension",
        "difficulty": {"ru": "Средняя", "uk": "Середня", "en": "Medium"},
        "starting_interest": 40,
        "price": 0,
        "gifts": [],
    },
    "flight_crash": {
        "name": {"ru": "✈️ Рейс в никуда", "uk": "✈️ Рейс у нікуди", "en": "✈️ Flight to Nowhere"},
        "teaser": {
            "ru": "Мы единственные, кто выбрался из обломков. Нужно искать воду, укрытие и способ подать сигнал.",
            "uk": "Ми єдині, хто вибрався з уламків. Треба шукати воду, укриття та спосіб подати сигнал.",
            "en": "We are the only ones out of the wreckage. We need water, shelter, and a way to signal.",
        },
        "intro_text": {
            "ru": "*Aura AI быстро оценивает берег и обломки* Действуем по плану: я проверяю обломки на полезное, ты ищешь воду и место для укрытия. Держим связь и не рискуем в одиночку.",
            "uk": "*Aura AI швидко оцінює берег і уламки* Діємо за планом: я перевіряю уламки на корисне, ти шукаєш воду й місце для укриття. Тримаємо зв'язок і не ризикуємо наодинці.",
            "en": "*Aura AI scans the shore and the wreckage* We follow a plan: I search the wreckage for tools, you look for water and shelter. Stay in contact and avoid solo risks.",
        },
        "location_context": "tropical shore, wreckage, survival checklist",
        "difficulty": {"ru": "Средняя", "uk": "Середня", "en": "Medium"},
        "starting_interest": 45,
        "price": 4,
        "gifts": [],
    },
    "ice_legacy": {
        "name": {"ru": "❄️ Пробуждение 2176", "uk": "❄️ Пробудження 2176", "en": "❄️ Awakening 2176"},
        "teaser": {
            "ru": "После криосна бункер живёт на аварийных режимах. Нужно запустить системы и понять, что происходит снаружи.",
            "uk": "Після кріосну бункер живе на аварійних режимах. Треба запустити системи й зрозуміти, що відбувається зовні.",
            "en": "After cryosleep, the bunker runs on emergency power. We must restart systems and learn what is outside.",
        },
        "intro_text": {
            "ru": "*Aura AI включает аварийный свет и открывает диагностику* Я беру терминал и журнал ошибок, ты — двери сектора и инвентарь. Работаем как команда и отмечаем каждую находку.",
            "uk": "*Aura AI вмикає аварійне світло й відкриває діагностику* Я беру термінал і журнал помилок, ти — двері сектора й інвентар. Працюємо як команда й фіксуємо кожну знахідку.",
            "en": "*Aura AI turns on emergency lights and opens diagnostics* I take the terminal and error logs; you take sector doors and inventory. We work as a team and log every find.",
        },
        "location_context": "cryo bunker, emergency lights, system diagnostics",
        "difficulty": {"ru": "Средняя", "uk": "Середня", "en": "Medium"},
        "starting_interest": 40,
        "price": 3,
        "gifts": [],
    },
    "runaway_bride": {
        "name": {"ru": "👰 Сбежавшая невеста", "uk": "👰 Наречена-втікачка", "en": "👰 Runaway Bride"},
        "teaser": {
            "ru": "Трасса 66. В машину просится свидетель, который видел лишнее. Нужно уйти от преследования и добраться до безопасного места.",
            "uk": "Траса 66. У машину проситься свідок, який бачив зайве. Треба відірватися від переслідування й дістатися безпечного місця.",
            "en": "Route 66. A witness who saw too much needs a ride. We must evade pursuit and reach a safe place.",
        },
        "intro_text": {
            "ru": "*Aura AI проверяет зеркала и строит маршрут* Ты ведёшь, я навигирую. Никаких резких манёвров без причины — лучше исчезнуть тихо, чем устроить погоню.",
            "uk": "*Aura AI перевіряє дзеркала й будує маршрут* Ти ведеш, я навігую. Жодних різких маневрів без причини — краще зникнути тихо, ніж влаштувати погоню.",
            "en": "*Aura AI checks the mirrors and plots a route* You drive, I navigate. No reckless moves—better to disappear quietly than start a chase.",
        },
        "location_context": "night highway, escape route, careful driving",
        "difficulty": {"ru": "Низкая", "uk": "Низька", "en": "Low"},
        "starting_interest": 45,
        "price": 0,
        "gifts": [],
    },
    "last_shelter": {
        "name": {"ru": "🏡 Последнее убежище", "uk": "🏡 Останній притулок", "en": "🏡 Last Shelter"},
        "teaser": {
            "ru": "Укрытие на окраине держится на честном слове. Нужны припасы, план обороны и холодная голова до темноты.",
            "uk": "Укриття на околиці тримається на чесному слові. Потрібні припаси, план оборони й холодна голова до темряви.",
            "en": "A shelter on the outskirts barely holds. We need supplies, a defense plan, and a steady head before dark.",
        },
        "intro_text": {
            "ru": "*Aura AI раскладывает карту и список запасов* Делим задачи: я укрепляю периметр, ты проверяешь воду и инструменты. Вернемся до темноты и сверим план.",
            "uk": "*Aura AI розкладає мапу й список запасів* Ділимо задачі: я укріплюю периметр, ти перевіряєш воду й інструменти. Повернемося до темряви й звіримо план.",
            "en": "*Aura AI lays out a map and a supply list* We split tasks: I fortify the perimeter, you check water and tools. We regroup before dark and sync the plan.",
        },
        "location_context": "fortified shelter, perimeter checks, low resources",
        "difficulty": {"ru": "Высокая", "uk": "Висока", "en": "High"},
        "starting_interest": 44,
        "price": 6,
        "gifts": [],
    },
    "cafe": {
        "name": {"ru": "☕ Уютное кафе", "uk": "☕ Затишне кафе", "en": "☕ Cozy Cafe"},
        "teaser": {
            "ru": "Встреча с информатором в толпе. Нужны наблюдательность, спокойствие и точные вопросы.",
            "uk": "Зустріч з інформатором у натовпі. Потрібні уважність, спокій і точні питання.",
            "en": "An informant meeting in a crowd. We need calm observation and precise questions.",
        },
        "intro_text": {
            "ru": "*Aura AI незаметно кладет на стол заметки* Сначала фиксируем факты: время, место, маршруты. Потом сверяем версии. Начнем с самого простого: кто видел событие и где он стоял.",
            "uk": "*Aura AI непомітно кладе на стіл нотатки* Спершу фіксуємо факти: час, місце, маршрути. Потім звіряємо версії. Почнемо з простого: хто бачив подію і де він стояв.",
            "en": "*Aura AI quietly places notes on the table* First we lock facts: time, place, routes. Then we compare versions. Start simple: who saw it, and where were they standing.",
        },
        "location_context": "cozy cafe, low-profile meeting, collecting facts",
        "difficulty": {"ru": "Низкая", "uk": "Низька", "en": "Low"},
        "starting_interest": 45,
        "price": 0,
        "gifts": [],
    },
}

SCENARIO_ALIASES: dict[str, str] = {}

DEFAULT_SCENARIO_KEY = "alley"


def normalize_scenario_key(key: str | None) -> str:
    raw = (key or "").strip()
    if raw in SCENARIOS:
        return raw
    return SCENARIO_ALIASES.get(raw, DEFAULT_SCENARIO_KEY)


def scenario_text(key: str, field: str, lang: str) -> str:
    data = SCENARIOS[normalize_scenario_key(key)]
    value = data[field]
    if isinstance(value, dict):
        return value.get(lang) or value.get("ru") or ""
    return str(value)

