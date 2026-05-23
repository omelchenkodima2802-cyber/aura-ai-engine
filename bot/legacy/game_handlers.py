from bot.legacy import ai_logic
import asyncio
import os
import re
import json
import random
import math
from datetime import datetime, timedelta
from typing import Dict
from aiogram import Router, F, Bot
from aiogram.filters import CommandStart, Command
from aiogram.enums import ChatAction
from aiogram.utils.chat_action import ChatActionSender
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, 
    ReplyKeyboardMarkup, ReplyKeyboardRemove, KeyboardButton, FSInputFile,
    BufferedInputFile 
)
import logging 
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, func
import aiohttp
from config import Config, FLUX_MODEL, OPENROUTER_MODEL
from bot.legacy.models import User, ChatMessage, DialogueSession, ReferralBonus, MemoryFact, NotebookEntry, CustomScenario, UnlockedGalleryImage, GalleryMedia, Promocode, UsedPromo
from bot.legacy.utils import format_nastya_text, ADMIN_ID, STRINGS, tr, get_lang_code
from bot.legacy.keyboards import (
    kb_scenario_page,
    kb_scenario_controls,
    kb_name_choice,
    build_inline_keyboard,
    build_reply_keyboard,
)
from bot.legacy.ai_logic import generate_text, SYSTEM_PROMPT, generate_flux_image, get_image_context, NASTYA_DNA
from bot.legacy.database import ensure_daily_reset, get_or_create_user, fetch_last_messages, grant_referral_bonus_if_possible
from bot.legacy.services import get_interest_level_name, get_current_interest, set_current_interest
router = Router()

def _user_lang(user: User | None) -> str:
    return get_lang_code(user)

def _t(user: User | None, key: str, **kwargs) -> str:
    return tr(user, key, **kwargs)

def _is_admin(tg_id: int) -> bool:
    return tg_id == ADMIN_ID

def _scenario_localized(meta: Dict[str, object], field: str, lang: str) -> str:
    if lang in {"uk", "en"}:
        alt = meta.get(f"{field}_{lang}")
        if isinstance(alt, str) and alt.strip():
            return alt.strip()
    return str(meta.get(field, "")).strip()

def _localized_image_path(base_name: str, lang: str, ext: str = "jpg") -> str | None:
    candidates = [
        os.path.join("assets", f"{base_name}_{lang}.{ext}"),
        os.path.join("assets", f"{base_name}_ru.{ext}"),
        os.path.join("assets", f"{base_name}.{ext}"),
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return None

SCENARIOS: Dict[str, Dict[str, object]] = {
    "alley": {
        "name": "🌑 Ночная аллея",
        "name_uk": "🌑 Нічна алея",
        "name_en": "🌑 Night Alley",
        "teaser": "Ночной город, мокрый асфальт и ниточка улик, ведущая в трущобы. Настя — опытный проводник: без шума, без лишних вопросов, только дело.",
        "teaser_uk": "Нічне місто, мокрий асфальт і нитка доказів, що веде в нетрі. Настя — досвідчений провідник: без шуму, без зайвих питань, лише справа.",
        "teaser_en": "A night city, wet asphalt, and a thin thread of evidence leading into the slums. Nastya is an experienced guide: quiet steps, sharp eyes, pure work.",
        "intro_text": "*проверяет карту квартала и отмечает два прохода маркером* Здесь камеры слепнут каждые три минуты, а слухи бегут быстрее сирен. Держись рядом: я проведу тебя по правильным улицам, и мы найдём, кто подменил следы. Начнем с двора за рынком — там обычно ошибаются те, кто уверен в себе.",
        "intro_text_uk": "*перевіряє мапу кварталу й позначає два проходи маркером* Тут камери «сліпнуть» кожні три хвилини, а чутки біжать швидше за сирени. Тримайся поруч: я проведу тебе правильними вулицями, і ми знайдемо, хто підмінив сліди. Почнемо з двору біля ринку — там найчастіше помиляються самовпевнені.",
        "intro_text_en": "*she checks the district map and marks two passages with a pen* Cameras go blind here every three minutes, and rumors travel faster than sirens. Stay close: I will route us through the right streets, and we will find who swapped the traces. We start behind the market yard—overconfident people make mistakes there.",
        "starting_interest": 45,
        "location_context": "in a dark alley after rain, leaning against a brick wall",
        "difficulty": "Низкая",
        "price": 0,
    },
    "magic_academy": {
        "name": "🎓 Академия магии",
        "name_uk": "🎓 Академія магії",
        "name_en": "🎓 Magic Academy",
        "teaser": "Запретная библиотека, взломанные печати и странная магия, которая искажает реальность. Это не дуэль — это расследование по следам рун.",
        "teaser_uk": "Заборонена бібліотека, зламані печаті й дивна магія, що викривляє реальність. Це не дуель — це розслідування слідами рун.",
        "teaser_en": "A forbidden library, broken seals, and magic that bends reality. This is not a duel—this is an investigation through runic traces.",
        "intro_text": "*разворачивает свиток и ставит рядом лампу с ровным светом* Кто-то вскрыл защиту Запретного зала и оставил рунный след. Мы не трогаем артефакты голыми руками и не верим первой версии. Сначала — осмотр печатей, потом — список тех, у кого был доступ. Готов? Тогда начинай с правой полки: там обычно прячут ключ к загадке.",
        "intro_text_uk": "*розгортає сувій і ставить поруч лампу з рівним світлом* Хтось зламав захист Забороненої зали й залишив рунний слід. Ми не торкаємось артефактів голими руками й не віримо першій версії. Спершу — огляд печатей, потім — список тих, хто мав доступ. Готовий? Тоді почни з правої полиці: там зазвичай ховають ключ до загадки.",
        "intro_text_en": "*she unrolls a parchment and sets a steady lamp beside it* Someone cracked the Forbidden Hall seals and left a runic signature. We do not touch artifacts bare-handed, and we do not trust the first explanation. First we inspect the seals, then we list everyone with access. Ready? Start with the right shelf—people hide the key there more often than you think.",
        "starting_interest": 40,
        "location_context": "in the forbidden library section of a magic academy",
        "difficulty": "Средняя",
        "price": 0,
    },
    "cafe": {
        "name": "☕ Уютное кафе",
        "name_uk": "☕ Затишне кафе",
        "name_en": "☕ Cozy Cafe",
        "teaser": "Тёплый свет, тихая музыка и встреча с информатором. В кафе легко спрятаться в толпе — и так же легко пропустить важную деталь.",
        "teaser_uk": "Тепле світло, тиха музика й зустріч з інформатором. У кав'ярні легко сховатися в натовпі — і так само легко пропустити важливу деталь.",
        "teaser_en": "Warm light, quiet music, and a meeting with an informant. In a cafe it is easy to hide in the crowd—and just as easy to miss a key detail.",
        "intro_text": "*сдвигает чашку, освобождая место для распечаток* Наш контакт говорит, что видел «передачу» возле вокзала. Я не люблю слухи, но люблю закономерности. Слушай, смотри по сторонам и не перебивай — иногда пауза говорит больше слов. Начнем с времени и маршрута: где ты был час назад?",
        "intro_text_uk": "*посуває чашку, звільняючи місце для роздруківок* Наш контакт каже, що бачив «передачу» біля вокзалу. Я не люблю чутки, але люблю закономірності. Слухай, дивись довкола й не перебивай — інколи пауза говорить більше за слова. Почнемо з часу та маршруту: де ти був годину тому?",
        "intro_text_en": "*she slides the cup aside to make room for printouts* Our contact says they saw a “handoff” near the station. I do not like rumors, but I do like patterns. Listen, watch the room, and do not interrupt—sometimes a pause says more than words. We start with time and route: where were you an hour ago?",
        "starting_interest": 45,
        "location_context": "in a cozy cafe during a low-profile meeting",
        "difficulty": "Низкая",
        "price": 0,
    },
    "flight_crash": {
        "name": "✈️ Рейс в никуда",
        "name_uk": "✈️ Рейс у нікуди",
        "name_en": "✈️ Flight to Nowhere",
        "teaser": "Мы выбрались из обломков и остались без связи. Вода, укрытие и сигнал бедствия — три задачи на ближайший час.",
        "teaser_uk": "Ми вибралися з уламків і лишилися без зв'язку. Вода, укриття та сигнал лиха — три задачі на найближчу годину.",
        "teaser_en": "We crawled out of the wreckage with no comms. Water, shelter, and a distress signal—three tasks for the next hour.",
        "intro_text": "*поднимается с мокрого песка и быстро осматривает берег* Мы живы — это уже победа. Теперь работаем по чек-листу: вода, тень, огонь, ориентир. Я беру осмотр обломков и поиск полезного, ты — разведку в сторону линии деревьев. Договорились? И держи темп: ночь здесь наступает быстро.",
        "intro_text_uk": "*підіймається з мокрого піску й швидко оглядає берег* Ми живі — це вже перемога. Далі працюємо за чек-листом: вода, тінь, вогонь, орієнтир. Я беру огляд уламків і пошук корисного, ти — розвідку в бік лінії дерев. Домовились? І тримай темп: ніч тут настає швидко.",
        "intro_text_en": "*she gets up from the wet sand and scans the shoreline* We are alive—that is already a win. Now we follow a checklist: water, shade, fire, bearings. I will search the wreckage for anything useful; you scout toward the tree line. Deal? Keep the pace—night falls fast here.",
        "starting_interest": 45,
        "location_context": "tropical shore near a crash site, scattered wreckage, humid air",
        "difficulty": "Средняя",
        "difficulty_uk": "Середня",
        "difficulty_en": "Medium",
        "price": 4,
    },
    "ice_legacy": {
        "name": "❄️ Пробуждение 2176",
        "name_uk": "❄️ Пробудження 2176",
        "name_en": "❄️ Awakening 2176",
        "teaser": "После криосна мир изменился, а бункер живёт на аварийных режимах. Нам нужно запустить системы и понять, что произошло снаружи.",
        "teaser_uk": "Після кріосну світ змінився, а бункер живе на аварійних режимах. Нам треба запустити системи й зрозуміти, що сталося зовні.",
        "teaser_en": "After cryosleep, the world changed and the bunker runs on emergency power. We need to restart systems and learn what happened outside.",
        "intro_text": "*включает аварийное освещение и проверяет уровни энергии* Окей. Мы проснулись не по протоколу, значит где-то есть сбой. Я беру терминал и диагностику, ты — инвентарь и двери сектора. Работаем как команда: один шаг — одна проверка, никаких лишних рисков.",
        "intro_text_uk": "*вмикає аварійне освітлення й перевіряє рівні енергії* Окей. Ми прокинулись не за протоколом, отже десь є збій. Я беру термінал і діагностику, ти — інвентар і двері сектора. Працюємо як команда: один крок — одна перевірка, жодних зайвих ризиків.",
        "intro_text_en": "*she turns on emergency lights and checks the power levels* Okay. We woke up off-protocol, which means something failed. I will handle the terminal and diagnostics; you handle inventory and sector doors. Team rules: one step, one check, no unnecessary risks.",
        "starting_interest": 40,
        "location_context": "abandoned cryo-bunker, post-apocalyptic future",
        "difficulty": "Средняя",
        "difficulty_uk": "Середня",
        "difficulty_en": "Medium",
        "price": 3,
    },
    "runaway_bride": {
        "name": "👰 Сбежавшая невеста",
        "name_uk": "👰 Наречена-втікачка",
        "name_en": "👰 Runaway Bride",
        "teaser": "Трасса 66. Под колеса прыгает невеста с сумкой денег. Вы — самая разыскиваемая пара штата. Довезешь её до границы?",
        "teaser_uk": "Траса 66. Під колеса стрибає наречена з сумкою грошей. Ви — найрозшукуваніша пара штату. Довезеш її до кордону?",
        "teaser_en": "Route 66. A bride with a bag of cash jumps in front of your car. You become the most wanted couple in the state. Can you get her to the border?",
        "intro_text": "*врывается в машину, захлопывает дверь и быстро оглядывает зеркала* Слушай внимательно: за мной охотятся не из-за фаты, а из-за того, что я видела лишнее. Нам нужно доехать до безопасного места и не засветиться по дороге. Ты за рулём, я веду по маршруту и слежу за хвостом. Поехали.",
        "intro_text_uk": "*увірвається в машину, грюкає дверима й швидко перевіряє дзеркала* Слухай уважно: за мною полюють не через фату, а через те, що я побачила зайве. Нам треба доїхати до безпечного місця й не засвітитися дорогою. Ти за кермом, я веду маршрутом і стежу за «хвостом». Поїхали.",
        "intro_text_en": "*she jumps into the car, shuts the door, and checks the mirrors fast* Listen: they are not chasing me for a veil—they are chasing me because I saw something I should not. We need to reach a safe place without drawing attention. You drive, I navigate and watch our tail. Go.",
        "starting_interest": 45,
        "location_context": "Route 66 highway at night, runaway car",
        "difficulty": "Низкая",
        "difficulty_uk": "Низька",
        "difficulty_en": "Low",
        "price": 0,
    },
    "last_shelter": {
        "name": "🏡 Последнее убежище",
        "name_uk": "🏡 Останній притулок",
        "name_en": "🏡 Last Shelter",
        "teaser": "Укрытие на окраине держится на честном слове: снаружи опасно, внутри мало ресурсов. Нужен план обороны и поиск припасов до темноты.",
        "teaser_uk": "Укриття на околиці тримається на чесному слові: зовні небезпечно, всередині мало ресурсів. Потрібен план оборони й пошук припасів до темряви.",
        "teaser_en": "A shelter on the outskirts is barely holding: danger outside, limited supplies inside. We need a defense plan and a supply run before dark.",
        "intro_text": "*раскладывает на столе карту и список припасов* Отлично, крыша цела, генератор дышит, но запасы на исходе. Делим задачи: я укрепляю периметр и проверяю двери, ты — ищешь воду и всё, что можно использовать как инструмент. Держим связь и не рискуем в одиночку. Начинаем сейчас.",
        "intro_text_uk": "*розкладає на столі мапу й список припасів* Чудово, дах цілий, генератор ще тримається, але запаси тануть. Ділимо задачі: я укріплюю периметр і перевіряю двері, ти — шукаєш воду й усе, що можна використати як інструмент. Тримаємо зв'язок і не ризикуємо наодинці. Починаємо зараз.",
        "intro_text_en": "*she lays out a map and a supply list on the table* Good: the roof holds and the generator still breathes, but supplies are running out. We split tasks: I fortify the perimeter and check doors; you search for water and anything we can use as tools. We stay in contact and do not take solo risks. We start now.",
        "starting_interest": 44,
        "location_context": "fortified mansion, zombie apocalypse outskirts",
        "difficulty": "Высокая",
        "difficulty_uk": "Висока",
        "difficulty_en": "High",
        "price": 6,
    },
}

SCENARIO_PAGE_SIZE = 6
SCENARIO_KEYS = [
    "alley",
    "magic_academy",
    "flight_crash",
    "ice_legacy",
    "runaway_bride",
    "last_shelter",
    "cafe",
]
SCENARIO_GIFTS: Dict[str, list[Dict[str, object]]] = {
    "alley": [
        {"id": "neon_lighter", "emoji": "🔥", "price": 8, "int_delta": 4,
         "name": {"ru": "Неоновая зажигалка", "uk": "Неонова запальничка", "en": "Neon Lighter"},
         "reaction": {"ru": "*проверила огонёк и кивнула* Отлично. Такой свет поможет быстро осмотреть углы и не терять темп.",
                      "uk": "*перевірила вогник і кивнула* Чудово. Таке світло допоможе швидко оглянути кути й не втрачати темп.",
                      "en": "*she tests the flame and nods* Good. This light helps us check corners fast and keep moving."}},
        {"id": "vinyl_jacket", "emoji": "🧥", "price": 22, "int_delta": 9,
         "name": {"ru": "Виниловая куртка", "uk": "Вінілова куртка", "en": "Vinyl Jacket"},
         "reaction": {"ru": "*надела и подтянула капюшон* Практично. В таком мы не промокнем и не будем светиться на камерах.",
                      "uk": "*вдягла й підтягнула капюшон* Практично. У такому ми не промокнемо й не будемо «світитися» на камерах.",
                      "en": "*she puts it on and adjusts the hood* Practical. We stay dry and keep a lower profile on cameras."}},
        {"id": "midnight_perfume", "emoji": "🖤", "price": 48, "int_delta": 16,
         "name": {"ru": "Парфюм «Полночь»", "uk": "Парфум «Північ»", "en": "Midnight Perfume"},
         "reaction": {"ru": "*коротко прыснула на воротник* Запах не приманка, а маскировка. На улице проще слиться с толпой.",
                      "uk": "*коротко бризнула на комір* Запах — не приманка, а маскування. На вулиці легше злитися з натовпом.",
                      "en": "*she sprays the collar lightly* Not a lure—camouflage. It is easier to blend into the crowd outside."}},
    ],
    "magic_academy": [
        {"id": "rune_chalk", "emoji": "🔮", "price": 10, "int_delta": 5,
         "name": {"ru": "Мел для рун", "uk": "Крейда для рун", "en": "Rune Chalk"},
         "reaction": {"ru": "*быстро набросала схему на доске* Отлично. Теперь можно проверить рунный след без риска.",
                      "uk": "*швидко накинула схему на дошці* Чудово. Тепер можна перевірити рунний слід без ризику.",
                      "en": "*she sketches a quick diagram on the board* Great. We can test the runic trace without taking risks."}},
        {"id": "forbidden_grimoire", "emoji": "📖", "price": 33, "int_delta": 12,
         "name": {"ru": "Запретный гримуар", "uk": "Заборонений гримуар", "en": "Forbidden Grimoire"},
         "reaction": {"ru": "*листает страницы и делает пометки* Отлично. Здесь есть терминология и печати — пригодится для расследования.",
                      "uk": "*гортає сторінки й робить нотатки* Чудово. Тут є терміни й печаті — стане в пригоді для розслідування.",
                      "en": "*she flips through pages and takes notes* Perfect. Terms and seals—useful for the investigation."}},
        {"id": "phoenix_essence", "emoji": "🧪", "price": 66, "int_delta": 21,
         "name": {"ru": "Эссенция феникса", "uk": "Есенція фенікса", "en": "Phoenix Essence"},
         "reaction": {"ru": "*проверяет флакон на свет* Мощная штука. Используем дозировано и только по плану — без импровизаций.",
                      "uk": "*перевіряє флакон на світло* Потужна штука. Використаємо дозовано й лише за планом — без імпровізацій.",
                      "en": "*she checks the vial against the light* Strong stuff. We use it carefully and only on plan—no improvisation."}},
    ],
    "cafe": [
        {"id": "salted_caramel", "emoji": "🍮", "price": 8, "int_delta": 4,
         "name": {"ru": "Солёная карамель", "uk": "Солона карамель", "en": "Salted Caramel"},
         "reaction": {"ru": "*ставит десерт ближе к центру стола* Отлично. Сладкое — это энергия и повод задержаться незаметно.",
                      "uk": "*ставить десерт ближче до центру столу* Чудово. Солодке — це енергія і привід лишитися непомітно.",
                      "en": "*she slides the dessert to the center* Nice. Sugar is energy—and a reason to sit here unnoticed."}},
        {"id": "vinyl_jazz", "emoji": "🎷", "price": 24, "int_delta": 10,
         "name": {"ru": "Винил с джазом", "uk": "Вініл із джазом", "en": "Jazz Vinyl"},
         "reaction": {"ru": "*проверяет громкость и улыбается краешком губ* Отлично. Музыка заглушит разговор и даст нам пару лишних минут.",
                      "uk": "*перевіряє гучність і ледь усміхається* Чудово. Музика заглушить розмову й дасть нам кілька зайвих хвилин.",
                      "en": "*she checks the volume and half-smiles* Good. The music covers our talk and buys us a few extra minutes."}},
        {"id": "midnight_rooftop", "emoji": "🌃", "price": 49, "int_delta": 16,
         "name": {"ru": "Брифинг на крыше", "uk": "Брифінг на даху", "en": "Rooftop Briefing"},
         "reaction": {"ru": "*достает карту и оглядывает район* Отличная точка обзора. Сверху проще заметить маршрут и засечь наблюдение.",
                      "uk": "*дістає мапу й оглядає район* Чудова точка огляду. Згори легше помітити маршрут і засікти спостереження.",
                      "en": "*she pulls out a map and scans the area* Great vantage point. From above we can read routes and spot surveillance."}},
    ],
    "flight_crash": [
        {"id": "noise_cancel", "emoji": "🎧", "price": 9, "int_delta": 4,
         "name": {"ru": "Премиум-наушники", "uk": "Преміум-навушники", "en": "Premium Headphones"},
         "reaction": {"ru": "*подключает и прислушивается* Отлично. Услышим треск рации, шаги и ветер — информация решает.",
                      "uk": "*підключає й прислухається* Чудово. Почуємо тріск рації, кроки й вітер — інформація вирішує.",
                      "en": "*she plugs them in and listens* Great. Radio hiss, footsteps, wind—information wins."}},
        {"id": "sky_champagne", "emoji": "🥂", "price": 26, "int_delta": 10,
         "name": {"ru": "Фляга воды", "uk": "Фляга води", "en": "Water Flask"},
         "reaction": {"ru": "*проверяет крышку и делает глоток* Вот это по делу. Вода сейчас важнее любых красивых жестов.",
                      "uk": "*перевіряє кришку й робить ковток* Оце по ділу. Вода зараз важливіша за будь-які красиві жести.",
                      "en": "*she checks the cap and takes a sip* That is the right move. Water matters more than anything else right now."}},
        {"id": "emergency_kit", "emoji": "🧰", "price": 58, "int_delta": 18,
         "name": {"ru": "Аварийный набор", "uk": "Аварійний набір", "en": "Emergency Kit"},
         "reaction": {"ru": "*перебирает содержимое и кивает* Отлично. Теперь у нас бинты, огонь и шанс действовать без паники.",
                      "uk": "*перебирає вміст і киває* Чудово. Тепер у нас бинти, вогонь і шанс діяти без паніки.",
                      "en": "*she checks the contents and nods* Perfect. Bandages, fire, and a plan—no panic."}},
    ],
    "ice_legacy": [
        {"id": "heat_patch", "emoji": "♨️", "price": 7, "int_delta": 4,
         "name": {"ru": "Термопластырь", "uk": "Термопластир", "en": "Heat Patch"},
         "reaction": {"ru": "*фиксирует пластырь и проверяет датчики* Отлично. Стабилизируем температуру и продолжим поиск блока питания.",
                      "uk": "*фіксує пластир і перевіряє датчики* Чудово. Стабілізуємо температуру й продовжимо пошук блока живлення.",
                      "en": "*she secures the patch and checks sensors* Good. We stabilize temperature and keep searching for power."}},
        {"id": "fusion_cell", "emoji": "🔋", "price": 27, "int_delta": 10,
         "name": {"ru": "Ячейка питания", "uk": "Комірка живлення", "en": "Fusion Cell"},
         "reaction": {"ru": "*панель ожила* Есть контакт. С питанием мы сможем открыть следующий сектор и собрать больше данных.",
                      "uk": "*панель ожила* Є контакт. З живленням ми зможемо відкрити наступний сектор і зібрати більше даних.",
                      "en": "*the panel lights up* Contact. With power we can open the next sector and gather more data."}},
        {"id": "star_map_chip", "emoji": "🛰️", "price": 72, "int_delta": 23,
         "name": {"ru": "Чип звездной карты", "uk": "Чип зоряної карти", "en": "Star-Map Chip"},
         "reaction": {"ru": "*внимательно смотрит на схему* Отлично. Теперь у нас ориентиры и шанс выбраться наружу без ошибок.",
                      "uk": "*уважно дивиться на схему* Чудово. Тепер у нас орієнтири й шанс вибратися назовні без помилок.",
                      "en": "*she studies the map* Great. We have bearings and a way out without guessing."}},
    ],
    "runaway_bride": [
        {"id": "highway_bouquet", "emoji": "💐", "price": 9, "int_delta": 4,
         "name": {"ru": "Букет с трассы", "uk": "Букет з траси", "en": "Highway Bouquet"},
         "reaction": {"ru": "*усмехнулась и убрала букет на приборку* Забавно, но лучше пусть это будет наш «маркер»: если придётся сменить машину — не забудем, чья она.",
                      "uk": "*усміхнулась і прибрала букет на панель* Кумедно, але хай це буде наш «маркер»: якщо доведеться змінити машину — не забудемо, чия вона.",
                      "en": "*she smirks and places it on the dash* Funny, but it can be our marker—if we swap cars, we will remember which one is ours."}},
        {"id": "forged_passports", "emoji": "🛂", "price": 34, "int_delta": 13,
         "name": {"ru": "Фальш-паспорта", "uk": "Фейк-паспорти", "en": "Forged Passports"},
         "reaction": {"ru": "*проверила документы* Отлично. С таким прикрытием мы пройдём посты спокойнее.",
                      "uk": "*перевірила документи* Чудово. З таким прикриттям ми пройдемо пости спокійніше.",
                      "en": "*she checks the papers* Great. With this cover, checkpoints become manageable."}},
        {"id": "border_safehouse", "emoji": "🏚️", "price": 74, "int_delta": 23,
         "name": {"ru": "Тайник у границы", "uk": "Сховок на кордоні", "en": "Border Safehouse"},
         "reaction": {"ru": "*кивнула* это серьезно. с таким тайником у нас есть план Б, если всё пойдет не по плану.",
                      "uk": "*кивнула* це серйозно. з таким сховком у нас є план Б, якщо все піде не за планом.",
                      "en": "*she nods* that is serious. with a safehouse like this, we have a Plan B if things go sideways."}},
    ],
    "last_shelter": [
        {"id": "rare_cans", "emoji": "🥫", "price": 10, "int_delta": 5,
         "name": {"ru": "Редкие консервы", "uk": "Рідкісні консерви", "en": "Rare Canned Food"},
         "reaction": {"ru": "*крутанула банку* в апокалипсисе это почти как золото. отличный запас.",
                      "uk": "*крутнула банку* в апокаліпсисі це майже як золото. чудовий запас.",
                      "en": "*she spins the can in her hand* in apocalypse terms, this is basically gold. great stash."}},
        {"id": "water_filter", "emoji": "🚰", "price": 28, "int_delta": 11,
         "name": {"ru": "Фильтр воды", "uk": "Фільтр води", "en": "Water Filter"},
         "reaction": {"ru": "*кивнула с уважением* практично и умно. с таким подходом мы точно продержимся.",
                      "uk": "*кивнула з повагою* практично і розумно. з таким підходом ми точно протримаємось.",
                      "en": "*she nods with respect* practical and smart. with this approach, we will hold out."}},
        {"id": "ammo_crate", "emoji": "📦", "price": 68, "int_delta": 21,
         "name": {"ru": "Ящик боезапаса", "uk": "Ящик боєзапасу", "en": "Ammo Crate"},
         "reaction": {"ru": "*проверила ящик и кивнула* Отлично. Теперь у нас шанс удержать периметр и не отступать в темноте.",
                      "uk": "*перевірила ящик і кивнула* Чудово. Тепер у нас шанс втримати периметр і не відступати в темряві.",
                      "en": "*she checks the crate and nods* Great. Now we can hold the perimeter and avoid retreating in the dark."}},
    ],
    "__custom__": [
        {"id": "ice_energy", "emoji": "⚡", "price": 5, "int_delta": 3,
         "name": {"ru": "Ледяной энергетик", "uk": "Крижаний енергетик", "en": "Icy Energy Drink"},
         "reaction": {"ru": "*делает глоток* Отлично. Энергия сейчас лишней не бывает — особенно в дороге.",
                      "uk": "*робить ковток* Чудово. Енергія зараз не зайва — особливо в дорозі.",
                      "en": "*she takes a sip* Nice. Extra energy is never wasted—especially on the road."}},
        {"id": "nails_cash", "emoji": "💳", "price": 20, "int_delta": 9,
         "name": {"ru": "Фонд снабжения", "uk": "Фонд постачання", "en": "Supply Fund"},
         "reaction": {"ru": "*кивнула* Принято. Это пойдёт на расходники и полезные мелочи для миссии.",
                      "uk": "*кивнула* Прийнято. Це піде на витратники й корисні дрібниці для місії.",
                      "en": "*she nods* Received. This goes to supplies and small useful things for the mission."}},
        {"id": "memory_fragment", "emoji": "🧠", "price": 50, "int_delta": 15,
         "name": {"ru": "Осколок памяти", "uk": "Осколок пам'яті", "en": "Memory Fragment"},
         "reaction": {"ru": "*кивнула* отлично. добавим важный факт в память — пригодится для этой истории.",
                      "uk": "*кивнула* чудово. додамо важливий факт у пам'ять — стане в пригоді для цієї історії.",
                      "en": "*she nods* great. we will add an important fact to memory for this story."}},
    ],
}

def get_scenario_gifts(scenario_key: str | None) -> list[Dict[str, object]]:
    key = (scenario_key or "").strip()
    if key.startswith("custom:"):
        return SCENARIO_GIFTS["__custom__"]
    return SCENARIO_GIFTS.get(key, SCENARIO_GIFTS["__custom__"])

def get_scenario_gift_by_id(scenario_key: str | None, gift_id: str) -> Dict[str, object] | None:
    for gift in get_scenario_gifts(scenario_key):
        if str(gift.get("id")) == gift_id:
            return gift
    return None

def _response_delay_seconds(user: User) -> float:
    tariff = (user.current_tariff or "FREE").upper()
    high_speed_tariffs = {"LIGHT_PASS", "PRIME_PASS", "WEEK_PLUS", "BRONZE_STATUS"}
    max_speed_tariffs = {"WEEK_ULTRA", "SILVER_STATUS", "GOLD_STATUS", "PLATINUM_STATUS", "VIP_STATUS"}
    if tariff in max_speed_tariffs:
        return random.uniform(1.0, 2.0)
    if tariff in high_speed_tariffs:
        return random.uniform(3.0, 5.0)
    return 10.0

SCENARIO_TABS = ("official",)
GALLERY_TOTAL_IMAGES = 10
GALLERY_UNLOCK_PRICE = 9
GALLERY_MILESTONES = [20, 50, 99, 160, 250, 380, 550, 750, 1000, 1500]

async def _resolve_current_scenario_key(session: AsyncSession, user: User) -> str:
    if user.active_session_id:
        ds_res = await session.execute(
            select(DialogueSession).where(
                DialogueSession.id == user.active_session_id,
                DialogueSession.user_id == user.id
            )
        )
        ds = ds_res.scalar_one_or_none()
        if ds and ds.scenario_key:
            return ds.scenario_key
    return user.current_scenario or "alley"

async def _get_unlocked_gallery_set(session: AsyncSession, user_id: int, scenario_key: str) -> set[int]:
    res = await session.execute(
        select(UnlockedGalleryImage.image_index).where(
            UnlockedGalleryImage.user_id == user_id,
            UnlockedGalleryImage.scenario_key == scenario_key
        )
    )
    return {int(v) for v in res.scalars().all()}

async def _get_gallery_media_file_id(session: AsyncSession, scenario_key: str, image_index: int) -> str | None:
    media = (
        await session.execute(
            select(GalleryMedia).where(
                GalleryMedia.scenario_key == scenario_key,
                GalleryMedia.image_index == image_index
            )
        )
    ).scalar_one_or_none()
    if media and media.file_id:
        return media.file_id
    return None

def _gallery_next_unlock_index(unlocked: set[int]) -> int | None:
    for idx in range(1, GALLERY_TOTAL_IMAGES + 1):
        if idx not in unlocked:
            return idx
    return None

def _gallery_page_keyboard(page_index: int, user: User) -> InlineKeyboardMarkup:
    safe_page = max(1, min(GALLERY_TOTAL_IMAGES, page_index))
    prev_page = max(1, safe_page - 1)
    next_page = min(GALLERY_TOTAL_IMAGES, safe_page + 1)
    return build_inline_keyboard([
        [
            InlineKeyboardButton(text="⬅️", callback_data=f"gallery_page:{prev_page}"),
            InlineKeyboardButton(text=_t(user, "gallery_back"), callback_data="help_back_to_chat"),
            InlineKeyboardButton(text="➡️", callback_data=f"gallery_page:{next_page}"),
        ],
        [InlineKeyboardButton(text=_t(user, "gallery_unlock_next", price=GALLERY_UNLOCK_PRICE), callback_data="gallery_unlock_next")],
    ])

def _gallery_status_text(scenario_name: str, opened_count: int, page_index: int, messages_left: int, threshold: int, is_opened: bool) -> str:
    state_line = (
        f"Кадр №{page_index} открыт. Нажми навигацию, чтобы смотреть другие."
        if is_opened
        else f"Кадр №{page_index} закрыт. Порог разблокировки: {threshold} сообщений."
    )
    return format_nastya_text(
        f"Галерея сюжета {scenario_name}\n"
        f"Открыто: {opened_count}/{GALLERY_TOTAL_IMAGES}\n"
        f"До следующего порога: {messages_left} сообщений\n\n"
        f"{state_line}"
    )

def _get_scenario_page(page: int) -> tuple[list[tuple[str, str]], int, int]:
    total_pages = max(1, math.ceil(len(SCENARIO_KEYS) / SCENARIO_PAGE_SIZE))
    page = max(0, min(total_pages - 1, page))
    start = page * SCENARIO_PAGE_SIZE
    keys = SCENARIO_KEYS[start:start + SCENARIO_PAGE_SIZE]
    items = [(k, format_nastya_text(SCENARIOS[k]["name"])) for k in keys]
    return items, page, total_pages

def _scenario_tab_label(tab: str, active_tab: str) -> str:
    base = {
        "official": tr("ru", "official_tab"),
        "community": tr("ru", "community_tab"),
        "mine": tr("ru", "mine_tab"),
    }.get(tab, tab)
    return f"✅ {base}" if tab == active_tab else base

def _build_scenario_tabs_keyboard(
    active_tab: str,
    page: int,
    total_pages: int,
    items: list[tuple[str, str]],
    show_create_button: bool,
    user: User | None = None
) -> InlineKeyboardMarkup:
    lang = _user_lang(user)
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(items), 2):
        row_items = items[i:i + 2]
        rows.append([
            InlineKeyboardButton(text=label, callback_data=callback_data)
            for callback_data, label in row_items
        ])
    page_nav: list[InlineKeyboardButton] = []
    if page > 0:
        page_nav.append(InlineKeyboardButton(text="⬅️", callback_data=f"scenario_page:{page - 1}"))
    page_nav.append(InlineKeyboardButton(text=_t(user, "back_chat"), callback_data="notebook_back_to_chat"))
    if page < total_pages - 1:
        page_nav.append(InlineKeyboardButton(text="➡️", callback_data=f"scenario_page:{page + 1}"))
    rows.append(page_nav)
    return build_inline_keyboard(rows)

async def _get_scenario_tab_page(
    session: AsyncSession,
    user: User,
    tab: str,
    page: int
) -> tuple[list[tuple[str, str]], int, int, bool]:
    total_pages = max(1, math.ceil(len(SCENARIO_KEYS) / SCENARIO_PAGE_SIZE))
    page = max(0, min(total_pages - 1, page))
    start = page * SCENARIO_PAGE_SIZE
    keys = SCENARIO_KEYS[start:start + SCENARIO_PAGE_SIZE]
    unlocked = _get_unlocked_scenarios(user)
    items: list[tuple[str, str]] = []
    for key in keys:
        meta = SCENARIOS.get(key)
        if not meta:
            continue
        scen_name = _scenario_localized(meta, "name", _user_lang(user)) or tr(user, "scenario_name_fallback")
        price = int(meta.get("price", 0) or 0)
        if price > 0:
            lock_mark = "🔓" if key in unlocked else "🔒"
            label = f"{scen_name} ({lock_mark})"
        else:
            label = f"{scen_name}"
        items.append((f"scenario_select:{key}", label))
    return items, page, total_pages, False

async def _render_scenario_menu(
    callback: CallbackQuery,
    session: AsyncSession,
    tab: str,
    page: int
):
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    items, page, total_pages, _ = await _get_scenario_tab_page(session, user, "official", page)
    current_meta = SCENARIOS.get(user.current_scenario or "alley", SCENARIOS["alley"])
    current_name = _scenario_localized(current_meta, "name", _user_lang(user)) or tr(user, "scenario_name_fallback")
    text = format_nastya_text(
        f"{_t(user, 'current_scenario')}: {current_name}\n\n"
        f"{_t(user, 'scenarios')}:"
    )
    kb = _build_scenario_tabs_keyboard("official", page, total_pages, items, False, user)
    try:
        if callback.message.photo:
            await callback.message.edit_caption(caption=text, reply_markup=kb)
        else:
            await callback.message.edit_text(text, reply_markup=kb)
    except Exception as e:
        if "message is not modified" in str(e):
            await callback.answer()
            return
        logging.error(f"Ошибка UI: {e}")
        await callback.message.answer(text, reply_markup=kb)

@router.callback_query(F.data == "scenario_tab_noop")
async def cb_scenario_tab_noop(callback: CallbackQuery):
    await callback.answer()

def _get_unlocked_scenarios(user: User) -> set[str]:
    raw = (getattr(user, "unlocked_scenarios", None) or "").strip()
    if not raw:
        return set()
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return {str(x) for x in data if str(x)}
    except Exception:
        pass
    return set()

def _set_unlocked_scenarios(user: User, values: set[str]):
    user.unlocked_scenarios = json.dumps(sorted(values), ensure_ascii=False)

async def show_insufficient_tokens(callback: CallbackQuery, user: User, scen_key: str, current: int, price: int):
    lang = _user_lang(user)
    needed = max(0, price - current)
    need_tokens_kb = build_inline_keyboard([
        [InlineKeyboardButton(text=f"{_t(lang, 'buy')} 💜 5", callback_data=f"buy_quick5:{scen_key}")],
        [
            InlineKeyboardButton(text=f"💜 {_t(lang, 'buy')}", callback_data="buy_tokens"),
            InlineKeyboardButton(text=_t(lang, "back"), callback_data="scenario_menu")
        ]
    ])
    pay_text = format_nastya_text(_t(lang, "need_tokens_for_purchase", needed=needed, current=current, price=price))
    if callback.message.photo:
        await callback.message.edit_caption(caption=pay_text, reply_markup=need_tokens_kb)
    else:
        await callback.message.edit_text(text=pay_text, reply_markup=need_tokens_kb)

async def render_scenario_preview(callback: CallbackQuery, session: AsyncSession, user: User, scen_key: str):
    meta = SCENARIOS.get(scen_key)
    if not meta:
        await callback.answer(tr(user, "scenario_not_found"), show_alert=True)
        return
    price = int(meta.get("price", 0) or 0)
    unlocked = _get_unlocked_scenarios(user)
    is_open = price <= 0 or scen_key in unlocked
    lang = _user_lang(user)
    teaser = _scenario_localized(meta, "teaser", lang)
    difficulty = _scenario_localized(meta, "difficulty", lang) or "Medium"
    scen_name = _scenario_localized(meta, "name", lang) or tr(lang, "scenario_name_fallback")
    text = format_nastya_text(
        f"{scen_name}\n\n"
        f"{teaser}\n\n"
        f"{_t(user, 'difficulty')}: {difficulty}\n"
        f"{_t(user, 'start_interest')}: {int(meta.get('starting_interest', 45) or 45)}%"
    )
    if is_open:
        kb = build_inline_keyboard([
            [InlineKeyboardButton(text=f"🚀 {_t(user, 'confirm')}", callback_data=f"scenario_confirm:{scen_key}")],
            [InlineKeyboardButton(text=_t(user, "back"), callback_data="scenario_menu")]
        ])
    else:
        kb = build_inline_keyboard([
            [InlineKeyboardButton(text=f"🔒 {_t(user, 'buy')} ({price} 💜)", callback_data=f"scenario_buy_preview:{scen_key}")],
            [InlineKeyboardButton(text=_t(user, "back"), callback_data="scenario_menu")]
        ])
    preview_path = _localized_image_path(f"preview_{scen_key}", lang)
    try:
        await callback.message.delete()
    except Exception:
        pass
    if preview_path and os.path.exists(preview_path):
        await callback.message.answer_photo(photo=FSInputFile(preview_path), caption=text, reply_markup=kb)
    else:
        await callback.message.answer(text, reply_markup=kb)

def _build_intro_caption(user: User, intro_text: str) -> str:
    interest = get_current_interest(user)
    level_name = get_interest_level_name(interest, user)
    link_block = (
        tr(user, "intro_link_on", level=level_name)
        if getattr(user, "link_enabled", True)
        else tr(user, "intro_link_off")
    )
    answers_block = (
        tr(user, "intro_answers_on")
        if getattr(user, "answers_enabled", False)
        else tr(user, "intro_answers_off")
    )
    return format_nastya_text(f"{intro_text}\n\n{link_block}\n{answers_block}")

def _build_initial_memory_fact_text(scen_key: str) -> str:
    presets = {
        "alley": "Настя и юзер начали расследование в ночном городе",
    }
    if scen_key in presets:
        return presets[scen_key]
    meta = SCENARIOS.get(scen_key, SCENARIOS["alley"])
    return f"Настя и юзер начали сюжет: {meta['name']}"

async def _send_intro(user: User, scen_key: str, bot: Bot, session: AsyncSession):
    meta: Dict[str, object]
    if scen_key.startswith("custom:"):
        try:
            custom_id = int(scen_key.split(":", 1)[1])
        except Exception:
            custom_id = 0
        custom = (await session.execute(select(CustomScenario).where(CustomScenario.id == custom_id))).scalar_one_or_none()
        if custom:
            meta = {
                "name": custom.name or tr(user, "scenario_name_fallback"),
                "intro_text": custom.intro_text or custom.preview or tr(user, "scenario_name_fallback"),
            }
        else:
            meta = SCENARIOS["alley"]
    else:
        meta = SCENARIOS.get(scen_key, SCENARIOS["alley"])
    intro_text = _scenario_localized(meta, "intro_text", _user_lang(user)) or str(meta.get("intro_text", ""))
    caption = _build_intro_caption(user, intro_text)
    intro_video_name = "flight_crash_pre.mp4" if scen_key == "flight_crash" else f"{scen_key}.mp4"
    video_path = os.path.join("downloads", intro_video_name)
    preview_path = _localized_image_path(f"preview_{scen_key}", _user_lang(user))
    try:
        if os.path.exists(video_path):
            await bot.send_chat_action(user.tg_id, ChatAction.UPLOAD_VIDEO)
            await bot.send_video(user.tg_id, FSInputFile(video_path), caption=caption, reply_markup=kb_scenario_controls(user))
        elif preview_path and os.path.exists(preview_path):
            await bot.send_chat_action(user.tg_id, ChatAction.UPLOAD_PHOTO)
            await bot.send_photo(user.tg_id, FSInputFile(preview_path), caption=caption, reply_markup=kb_scenario_controls(user))
        else:
            await bot.send_message(user.tg_id, caption, reply_markup=kb_scenario_controls(user))
    except Exception:
        await bot.send_message(user.tg_id, caption, reply_markup=kb_scenario_controls(user))

PENDING_SCENARIO: Dict[int, str] = {}
AWAITING_NAME: set[int] = set()
processing_users = set()
processing_callbacks = set()

class MemoryInputStates(StatesGroup):
    adding_fact = State()
    editing_fact = State()

class ScenarioWizard(StatesGroup):
    name = State()
    char_name = State()
    appearance = State()
    clothing = State()
    personality = State()
    bio = State()
    preferences = State()
    first_msg = State()
    player_actions = State()
    world = State()
    scene_desc = State()
    memory_fact = State()
    location = State()
    creativity = State()
    media = State()
    preview = State()
    privacy = State()
    final = State()

NOTEBOOK_UPDATE_THRESHOLD = 50
WIZARD_FIELDS = [
    "name", "char_name", "appearance", "clothing", "personality", "bio",
    "preferences", "first_msg", "player_actions", "world", "scene_desc",
    "memory_fact", "location", "creativity", "media", "preview", "privacy", "final"
]
WIZARD_LABELS = {
    "ru": {
        "name": "Название сценария", "char_name": "Имя персонажа", "appearance": "Внешность", "clothing": "Одежда",
        "personality": "Характер", "bio": "Биография", "preferences": "Предпочтения", "first_msg": "Первая реплика",
        "player_actions": "Действия игрока", "world": "Мир", "scene_desc": "Описание сцены", "memory_fact": "Факт памяти",
        "location": "Локация", "creativity": "Креативность", "media": "Медиа", "preview": "Превью", "privacy": "Приватность", "final": "Финал",
    },
    "uk": {
        "name": "Назва сюжету", "char_name": "Ім'я персонажа", "appearance": "Зовнішність", "clothing": "Одяг",
        "personality": "Характер", "bio": "Біографія", "preferences": "Вподобання", "first_msg": "Перша репліка",
        "player_actions": "Дії гравця", "world": "Світ", "scene_desc": "Опис сцени", "memory_fact": "Факт пам'яті",
        "location": "Локація", "creativity": "Креативність", "media": "Медіа", "preview": "Прев'ю", "privacy": "Приватність", "final": "Фінал",
    },
    "en": {
        "name": "Scenario title", "char_name": "Character name", "appearance": "Appearance", "clothing": "Clothing",
        "personality": "Personality", "bio": "Biography", "preferences": "Preferences", "first_msg": "First line",
        "player_actions": "Player actions", "world": "World", "scene_desc": "Scene description", "memory_fact": "Memory fact",
        "location": "Location", "creativity": "Creativity", "media": "Media", "preview": "Preview", "privacy": "Privacy", "final": "Final",
    },
}
WIZARD_QUESTIONS = {
    "ru": {
        "name": ("Для начала — задай название, которое сразу цепляет атмосферой. Можно с эмодзи, чтобы добавить вайб.", "🌑 Ночная аллея"),
        "char_name": ("Теперь выбери имя персонажа. Это может быть не только Настя — делай так, как тебе нравится.", "Элина"),
        "appearance": ("Супер, теперь внешность: коротко и сочно перечисли заметные черты без одежды.", "Ярко-зелёные глаза, длинные волнистые волосы"),
        "clothing": ("Добавим стиль старта: во что персонаж одет в первой сцене?", "Короткая рубашка, джинсы, серебряные кольца"),
        "personality": ("Дай характер с перчинкой: какими чертами она цепляет в диалоге?", "Дерзкая, умная, провокационная, игривая"),
        "bio": ("Пора добавить глубину — пару фактов из биографии, которые объясняют её поведение.", "Долго жила вдали от дома, после предательства никому не доверяет"),
        "preferences": ("Что она любит, а что триггерит? Это задаст её реакцию на реплики игрока.", "Любит смелость и прямоту, не терпит ложь и скуку"),
        "first_msg": ("Вот теперь самое вкусное: напиши первое сообщение так, чтобы игрок сразу влип в сцену. Описания действий — в звёздочках, реплики — отдельными строками.", "*Она сидит на подоконнике и смотрит на огни города*\nТы вовремя.\n*чуть улыбается*\nЛюбишь появляться неожиданно?"),
        "player_actions": ("Самое сложное уже позади. Что делает игрок за мгновение до начала? Одно короткое действие в звёздочках.", "*подходит ближе, заметив её у окна*"),
        "world": ("Определи мир, где всё происходит. Если обычная реальность — так и напиши.", "Действие происходит в повседневной реальности"),
        "scene_desc": ("Ваш прогресс впечатляет! Кратко опиши первую сцену: обстановка, настроение и внутренний подтекст.", "Она стоит у окна и смотрит на дождь, замечая незнакомца рядом. Снаружи спокойна, внутри — любопытство."),
        "memory_fact": ("Придумай один короткий факт, который уже закреплён в памяти персонажа.", "Она впервые встретила игрока у окна в дождливую ночь"),
        "location": ("Ещё чуть-чуть — укажи место действия первой сцены, можно одним словом.", "квартира"),
        "creativity": ("Определи уровень креативности ответов. Для спокойных бытовых сцен — ниже, для фэнтези — выше.", "Средний"),
        "media": ("Добавим визуал: можно выбрать до 3 фото/видео как стартовые материалы. Для публикации лучше добавить хотя бы одно.", "Пропустить"),
        "preview": ("И последний штрих: короткое интригующее описание, которое увидят в списке сценариев.", "Она сидит на подоконнике и слушает дождь, пока один взгляд не меняет весь вечер…"),
        "privacy": ("Выбери режим публикации: приватный только для тебя или публичный с модерацией.", "Приватный"),
        "final": ("Финальная проверка. Если всё выглядит идеально — запускай сценарий.", "Нажмите кнопку завершения"),
    },
    "uk": {
        "name": ("Почнемо з назви, що одразу задає атмосферу. Можна з емодзі.", "🌑 Нічна алея"),
        "char_name": ("Тепер обери ім'я персонажа. Це не обов'язково Настя.", "Еліна"),
        "appearance": ("Супер, далі зовнішність: коротко переліч помітні риси без одягу.", "Яскраво-зелені очі, довге хвилясте волосся"),
        "clothing": ("Додамо стартовий стиль: у що персонаж вдягнений у першій сцені?", "Коротка сорочка, джинси, срібні каблучки"),
        "personality": ("Опиши характер з перчинкою: чим вона чіпляє в діалозі?", "Зухвала, розумна, провокативна, грайлива"),
        "bio": ("Додай глибини — кілька фактів із біографії, що пояснюють її поведінку.", "Довго жила далеко від дому, після зради нікому не довіряє"),
        "preferences": ("Що вона любить, а що тригерить? Це формує реакції на репліки гравця.", "Любить сміливість і прямоту, не терпить брехні та нудьги"),
        "first_msg": ("Найсмачніше: напиши перше повідомлення, щоб гравець одразу занурився в сцену. Дії — у зірочках, репліки — окремими рядками.", "*Вона сидить на підвіконні й дивиться на вогні міста*\nТи вчасно.\n*ледь усміхається*\nЛюбиш з'являтися неочікувано?"),
        "player_actions": ("Майже готово. Що робить гравець за мить до початку? Одну коротку дію в зірочках.", "*підходить ближче, помітивши її біля вікна*"),
        "world": ("Визнач світ, де все відбувається. Якщо звична реальність — так і напиши.", "Дія відбувається у повсякденній реальності"),
        "scene_desc": ("Прогрес вражає! Коротко опиши першу сцену: обстановка, настрій, підтекст.", "Вона стоїть біля вікна і дивиться на дощ, помічаючи незнайомця поруч. Зовні спокійна, всередині — цікавість."),
        "memory_fact": ("Придумай один короткий факт, уже закріплений у пам'яті персонажа.", "Вона вперше зустріла гравця біля вікна в дощову ніч"),
        "location": ("Ще трохи — вкажи місце дії першої сцени, можна одним словом.", "квартира"),
        "creativity": ("Обери рівень креативності відповідей. Для побутових сцен — нижче, для фентезі — вище.", "Середній"),
        "media": ("Додамо візуал: можна вибрати до 3 фото/відео як стартові матеріали. Для публікації краще додати хоча б одне.", "Пропустити"),
        "preview": ("Останній штрих: короткий інтригуючий опис для списку сценаріїв.", "Вона сидить на підвіконні й слухає дощ, поки один погляд не змінює весь вечір…"),
        "privacy": ("Обери режим публікації: приватний лише для тебе або публічний з модерацією.", "Приватний"),
        "final": ("Фінальна перевірка. Якщо все ідеально — запускай сценарій.", "Натисни кнопку завершення"),
    },
    "en": {
        "name": ("Start with a title that instantly sets the mood. Emojis are welcome.", "🌑 Night Alley"),
        "char_name": ("Now pick the character name. It does not have to be Nastya.", "Elina"),
        "appearance": ("Great, now appearance: list key visual traits briefly, without clothing.", "Bright green eyes, long wavy hair"),
        "clothing": ("Add the starting style: what is the character wearing in scene one?", "Short shirt, jeans, silver rings"),
        "personality": ("Give her personality with spice: what makes her engaging in dialog?", "Bold, smart, provocative, playful"),
        "bio": ("Add depth: a couple of biography facts explaining her behavior.", "Lived far from home for years, trusts nobody after betrayal"),
        "preferences": ("What does she like and what triggers her? This shapes reactions.", "Likes confidence and directness, hates lies and boredom"),
        "first_msg": ("Now the best part: write the first message so the player gets hooked immediately. Actions in asterisks, lines separate.", "*She sits on the windowsill, watching city lights*\nRight on time.\n*slight smile*\nDo you always arrive unexpectedly?"),
        "player_actions": ("Almost done. What does the player do right before the scene starts? One short action in asterisks.", "*steps closer after noticing her by the window*"),
        "world": ("Define the world. If it is ordinary reality, just say so.", "The story takes place in everyday reality"),
        "scene_desc": ("Excellent progress! Briefly describe the opening scene: setting, mood, subtext.", "She stands by the window watching rain, noticing a stranger nearby. Calm outside, curious inside."),
        "memory_fact": ("Create one short fact already fixed in the character memory.", "She first met the player by the window on a rainy night"),
        "location": ("One more step: define the location of scene one in one word if you want.", "apartment"),
        "creativity": ("Choose response creativity level. Lower for daily scenes, higher for fantasy.", "Medium"),
        "media": ("Add visuals: choose up to 3 photos/videos as starting media. For public scenarios, add at least one if possible.", "Skip"),
        "preview": ("Final touch: a short intriguing teaser for the scenario list.", "She sits on the windowsill listening to rain until one glance changes the whole evening…"),
        "privacy": ("Choose publish mode: private for you only or public with moderation.", "Private"),
        "final": ("Final check. If everything looks perfect, launch the scenario.", "Press finish"),
    },
}

def _callback_lock_key(callback: CallbackQuery) -> str:
    msg_id = callback.message.message_id if callback.message else "no_message"
    return f"{callback.from_user.id}:{msg_id}"

def _memory_menu_keyboard(user_or_lang="ru") -> InlineKeyboardMarkup:
    return build_inline_keyboard([
        [
            InlineKeyboardButton(text=tr(user_or_lang, "memory_btn_edit"), callback_data="memory_edit"),
            InlineKeyboardButton(text=tr(user_or_lang, "memory_btn_pin"), callback_data="memory_pin"),
            InlineKeyboardButton(text=tr(user_or_lang, "memory_btn_delete"), callback_data="memory_delete"),
        ],
        [InlineKeyboardButton(text=tr(user_or_lang, "memory_btn_add"), callback_data="memory_add")],
        [InlineKeyboardButton(text=tr(user_or_lang, "back_chat"), callback_data="memory_back_chat")],
    ])

def _memory_input_cancel_keyboard(user_or_lang="ru") -> InlineKeyboardMarkup:
    return build_inline_keyboard([
        [InlineKeyboardButton(text=tr(user_or_lang, "cancel"), callback_data="memory_input_cancel")]
    ])

def _wizard_keyboard(step_number: int) -> InlineKeyboardMarkup:
    rows = []
    if step_number == 14:
        rows.append([
            InlineKeyboardButton(text="Низко", callback_data="wizard_pick:creativity:Низко"),
            InlineKeyboardButton(text="Средне", callback_data="wizard_pick:creativity:Средне"),
            InlineKeyboardButton(text="Высоко", callback_data="wizard_pick:creativity:Высоко"),
        ])
    if step_number == 15:
        rows.append([
            InlineKeyboardButton(text="Пропустить", callback_data="wizard_pick:media:Пропустить"),
            InlineKeyboardButton(text="Выбрать", callback_data="wizard_pick:media:Выбрать"),
        ])
    if step_number == 17:
        rows.append([
            InlineKeyboardButton(text="Приватный", callback_data="wizard_pick:privacy:Приватный"),
            InlineKeyboardButton(text="Публичный", callback_data="wizard_pick:privacy:Публичный"),
        ])
    rows.append([
        InlineKeyboardButton(text="⬅️ Назад", callback_data="wizard_back"),
        InlineKeyboardButton(text="❌ Выход", callback_data="wizard_exit"),
    ])
    return build_inline_keyboard(rows)

def _creativity_ru(value: str | None) -> str:
    if value == "low":
        return "Низкая"
    if value == "high":
        return "Высокая"
    return "Средняя"

def _media_status(value: str | None) -> str:
    if value == "skip" or not value:
        return "Нет"
    return "Выбрано"

def _wizard_value_exists(data: dict, step_number: int) -> bool:
    if step_number < 1 or step_number > len(WIZARD_FIELDS):
        return False
    field = WIZARD_FIELDS[step_number - 1]
    value = data.get(field)
    if isinstance(value, str):
        return bool(value.strip())
    return value is not None

def _wizard_dynamic_keyboard(data: dict, step_number: int, lang: str = "ru") -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if step_number == 14:
        rows.append([
            InlineKeyboardButton(text="🩶 " + ({"ru": "Низкий", "uk": "Низький", "en": "Low"}[lang]), callback_data="wizard_creativity:low"),
            InlineKeyboardButton(text="❤️ " + ({"ru": "Средний", "uk": "Середній", "en": "Medium"}[lang]), callback_data="wizard_creativity:medium"),
            InlineKeyboardButton(text="❤️‍🔥 " + ({"ru": "Высокий", "uk": "Високий", "en": "High"}[lang]), callback_data="wizard_creativity:high"),
        ])
    if step_number == 15:
        rows.append([
            InlineKeyboardButton(text="🖼 " + ({"ru": "Выбрать", "uk": "Обрати", "en": "Select"}[lang]), callback_data="wizard_media:select"),
            InlineKeyboardButton(text=({"ru": "Пропустить ⏭", "uk": "Пропустити ⏭", "en": "Skip ⏭"}[lang]), callback_data="wizard_media:skip"),
        ])
    if step_number == 17:
        media_status = _media_status((data.get("media") or "").strip() if isinstance(data.get("media"), str) else data.get("media"))
        selected_text = {"ru": "Выбрано", "uk": "Обрано", "en": "Selected"}[lang]
        row = [InlineKeyboardButton(text=({"ru": "🔒 Приватный", "uk": "🔒 Приватний", "en": "🔒 Private"}[lang]), callback_data="wizard_finish:private")]
        if media_status in {"Выбрано", "Обрано", "Selected", selected_text}:
            row.append(InlineKeyboardButton(text=({"ru": "🌍 Публичный", "uk": "🌍 Публічний", "en": "🌍 Public"}[lang]), callback_data="wizard_step_18"))
        rows.append(row)
    nav_row: list[InlineKeyboardButton] = []
    if step_number > 1:
        nav_row.append(InlineKeyboardButton(text=tr(lang, "back"), callback_data=f"wizard_step_{step_number - 1}"))
    if step_number < len(WIZARD_FIELDS) and _wizard_value_exists(data, step_number):
        nav_row.append(InlineKeyboardButton(text=tr(lang, "forward"), callback_data=f"wizard_step_{step_number + 1}"))
    nav_row.append(InlineKeyboardButton(text=tr(lang, "exit"), callback_data="wizard_exit"))
    rows.append(nav_row)
    return build_inline_keyboard(rows)

async def render_wizard_step(message_target: Message | CallbackQuery, state: FSMContext, step_number: int):
    safe_step = max(1, min(len(WIZARD_FIELDS), step_number))
    field = WIZARD_FIELDS[safe_step - 1]
    await state.set_state(getattr(ScenarioWizard, field))
    data = await state.get_data()
    lang = get_lang_code(data.get("wizard_lang", "ru"))
    text = get_wizard_text(data, safe_step, lang)
    kb = _wizard_dynamic_keyboard(data, safe_step, lang)
    if isinstance(message_target, CallbackQuery):
        try:
            await message_target.message.edit_text(text, reply_markup=kb)
        except Exception:
            await message_target.message.answer(text, reply_markup=kb)
    else:
        try:
            await message_target.edit_text(text, reply_markup=kb)
        except Exception:
            await message_target.answer(text, reply_markup=kb)

def get_wizard_text(data: dict, step_number: int, lang: str = "ru") -> str:
    safe_step = max(1, min(len(WIZARD_FIELDS), step_number))
    is_editing = bool(data.get("is_editing"))
    title = {
        "ru": "Редактирование сценария" if is_editing else "Создание сценария",
        "uk": "Редагування сюжету" if is_editing else "Створення сюжету",
        "en": "Scenario editing" if is_editing else "Scenario creation",
    }[lang]
    step_text = {
        "ru": f"{title}. Шаг {safe_step} из 18",
        "uk": f"{title}. Крок {safe_step} з 18",
        "en": f"{title}. Step {safe_step} of 18",
    }[lang]
    lines = [step_text, ""]
    visible_fields = WIZARD_FIELDS if is_editing else WIZARD_FIELDS[:safe_step]
    for idx, field in enumerate(visible_fields, start=1):
        raw_value = data.get(field)
        if isinstance(raw_value, str):
            value = raw_value.strip()
        elif raw_value is None:
            value = ""
        else:
            value = str(raw_value)
        shown = value if value else "..."
        marker = "▶️ " if idx == safe_step else ""
        lines.append(f"{marker}{idx}. {WIZARD_LABELS[lang][field]}: {shown}")
    lines.append("")
    lines.append("***")
    lines.append("")
    field = WIZARD_FIELDS[safe_step - 1]
    question, example = WIZARD_QUESTIONS[lang][field]
    lines.append(question)
    lines.append(({"ru": "Пример", "uk": "Приклад", "en": "Example"}[lang]) + f": {example}")
    return format_nastya_text("\n".join(lines))

def _wizard_state_name(raw_state: str | None) -> str:
    if not raw_state:
        return "name"
    return (raw_state.split(":")[-1] or "name").strip()

def _wizard_step_index(field_name: str) -> int:
    try:
        return WIZARD_FIELDS.index(field_name)
    except Exception:
        return 0

async def _wizard_finish(message_target: Message | CallbackQuery, session: AsyncSession, state: FSMContext, user_id: int):
    data = await state.get_data()
    scenario = CustomScenario(
        author_id=user_id,
        name=(data.get("name") or "Мой сценарий"),
        char_name=(data.get("char_name") or None),
        appearance=(data.get("appearance") or None),
        clothing=(data.get("clothing") or None),
        personality=(data.get("personality") or None),
        bio=(data.get("bio") or None),
        preferences=(data.get("preferences") or None),
        first_msg=(data.get("first_msg") or None),
        player_actions=(data.get("player_actions") or None),
        world=(data.get("world") or None),
        scene_desc=(data.get("scene_desc") or None),
        memory_fact=(data.get("memory_fact") or None),
        location=(data.get("location") or None),
        creativity=(data.get("creativity") or None),
        media=(data.get("media") or None),
        preview=(data.get("preview") or None),
        privacy=(data.get("privacy") or "Приватный"),
        final="ready",
        intro_text=(data.get("first_msg") or data.get("scene_desc") or "Новый пользовательский сценарий"),
        location_context=(data.get("location") or "custom location"),
        is_public=(data.get("privacy") == "Публичный"),
        price=0,
    )
    session.add(scenario)
    await session.commit()
    await state.set_state(ScenarioWizard.final)
    await state.update_data(created_scenario_id=scenario.id, final="ready")
    final_kb = build_inline_keyboard([
        [InlineKeyboardButton(text="🚀 Начать сценарий", callback_data=f"scenario_custom_start:{scenario.id}")]
    ])
    text = format_nastya_text("🎉 Сценарий создан! Готова запускать твою историю.")
    if isinstance(message_target, Message):
        await message_target.answer(text, reply_markup=final_kb)
    else:
        await message_target.message.answer(text, reply_markup=final_kb)

def _memory_pick_keyboard(action: str, facts: list[MemoryFact], user_or_lang="ru") -> InlineKeyboardMarkup:
    rows = []
    row = []
    for i, fact in enumerate(facts, start=1):
        if action == "edit":
            label = f"✏️ {i}"
        elif action == "delete":
            label = f"🗑 {i}"
        elif action == "pin":
            label = f"{'📍' if fact.is_pinned else '📌'} {i}"
        else:
            label = str(i)
        row.append(InlineKeyboardButton(text=label, callback_data=f"memory_pick:{action}:{i}"))
        if len(row) == 5:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text=tr(user_or_lang, "back"), callback_data="memory_menu_refresh")])
    return build_inline_keyboard(rows)

async def _get_memory_facts(session: AsyncSession, session_id: int) -> list[MemoryFact]:
    facts_res = await session.execute(
        select(MemoryFact)
        .where(MemoryFact.session_id == session_id)
        .order_by(MemoryFact.created_at.asc(), MemoryFact.id.asc())
    )
    return facts_res.scalars().all()

async def _upsert_memory_fact(session: AsyncSession, session_id: int, fact_text: str) -> bool:
    text = (fact_text or "").strip()
    if not text:
        return False
    text = text[:150]
    facts_count_stmt = select(func.count(MemoryFact.id)).where(MemoryFact.session_id == session_id)
    facts_count = (await session.execute(facts_count_stmt)).scalar() or 0
    if facts_count < 10:
        session.add(MemoryFact(session_id=session_id, fact_text=text))
        return True
    oldest_unpinned_stmt = (
        select(MemoryFact)
        .where(
            MemoryFact.session_id == session_id,
            MemoryFact.is_pinned == False
        )
        .order_by(MemoryFact.created_at.asc(), MemoryFact.id.asc())
        .limit(1)
    )
    oldest_unpinned = (await session.execute(oldest_unpinned_stmt)).scalar_one_or_none()
    if oldest_unpinned:
        oldest_unpinned.fact_text = text
        return True
    return False

async def _generate_notebook_entry(
    cfg: Config,
    session_http: aiohttp.ClientSession,
    transcript: str,
    scen_name: str,
    location_context: str,
    user_name: str
) -> tuple[str, str]:
    prompt = [
        {
            "role": "system",
            "content": "Ты Настя и пишешь личный дневник. Пиши только текст записи без JSON и без пояснений."
        },
        {
            "role": "user",
            "content": (
                "Напиши длинную, глубокую запись в личный дневник (5-6 абзацев).\n"
                "Начни с фразы \"Дорогой дневник,\".\n"
                "Опиши свои чувства к пользователю, основываясь на последнем общении. Будь противоречивой: от нежности до стервозности.\n"
                "Расскажи о своих тайных мыслях, которые ты никогда не скажешь ему в лицо.\n"
                f"Используй его имя ({user_name}), если оно известно.\n"
                "Стиль: личный, эмоциональный, живой и наблюдательный.\n"
                "Общий объем: около 1000-1500 символов.\n"
                f"Текущий сценарий: {scen_name}.\n"
                f"Локация: {location_context}.\n\n"
                + transcript
            )
        }
    ]
    raw = await generate_text(cfg.ai_key, OPENROUTER_MODEL, prompt, session_http)
    raw_text = (raw or "").strip()
    entry = raw_text.strip().strip("\"'")
    if len(entry) > 1800:
        entry = entry[:1800]
    return entry, ""

def _memory_menu_text(facts: list[MemoryFact], user_or_lang="ru") -> str:
    lines = [tr(user_or_lang, "memory_title"), ""]
    if not facts:
        lines.append(tr(user_or_lang, "facts_empty"))
    else:
        for idx, fact in enumerate(facts, start=1):
            prefix = "📌 " if fact.is_pinned else ""
            lines.append(f"{idx}. {prefix}{fact.fact_text}")
    lines.append("")
    lines.append(tr(user_or_lang, "facts_count", count=len(facts)))
    return format_nastya_text("\n".join(lines))

async def _build_notebook_view(
    session: AsyncSession,
    user: User,
    offset: int = 0
) -> tuple[str, InlineKeyboardMarkup] | None:
    entries_res = await session.execute(
        select(NotebookEntry)
        .where(NotebookEntry.user_id == user.id)
        .order_by(NotebookEntry.created_at.desc(), NotebookEntry.id.desc())
    )
    entries = entries_res.scalars().all()
    if not entries:
        return None
    safe_offset = max(0, min(offset, len(entries) - 1))
    entry = entries[safe_offset]
    entry_number = len(entries) - safe_offset
    created_value = entry.created_at or datetime.utcnow()
    created_str = created_value.strftime("%d.%m.%Y")
    discovery = (entry.discovery_context or "").strip()
    remainder = NOTEBOOK_UPDATE_THRESHOLD
    if user.active_session_id:
        ds_res = await session.execute(
            select(DialogueSession).where(DialogueSession.id == user.active_session_id, DialogueSession.user_id == user.id)
        )
        ds = ds_res.scalar_one_or_none()
        if ds:
            counter = int(ds.msg_count_for_memory or 0)
            mod = counter % NOTEBOOK_UPDATE_THRESHOLD
            remainder = NOTEBOOK_UPDATE_THRESHOLD if mod == 0 else NOTEBOOK_UPDATE_THRESHOLD - mod
    lang = _user_lang(user)
    text = format_nastya_text(
        f"{tr(lang, 'notebook_entry_header', num=entry_number, total=len(entries), date=created_str)}\n\n"
        f"*{discovery}*\n\n"
        f"{entry.content}\n\n"
        f"{tr(lang, 'notebook_update_hint', count=remainder)}"
    )
    row2 = []
    if len(entries) > 1 and safe_offset < len(entries) - 1:
        row2.append(InlineKeyboardButton(text="⬅️", callback_data=f"notebook_prev:{safe_offset + 1}"))
    row2.append(InlineKeyboardButton(text=tr(lang, "notebook_back"), callback_data="notebook_back_to_chat"))
    kb = build_inline_keyboard([
        [InlineKeyboardButton(text=tr(lang, "notebook_discuss"), callback_data="notebook_discuss")],
        row2
    ])
    return text, kb

@router.message(CommandStart())
async def cmd_start(message: Message, session: AsyncSession):
    ref_id = None
    if " " in (message.text or ""):
        try:
            ref_id = int((message.text or "").split(maxsplit=1)[1].strip())
        except Exception:
            ref_id = None
    if ref_id == message.from_user.id:
        ref_id = None
    referrer = None
    if ref_id is not None:
        ref_res = await session.execute(select(User).where(User.tg_id == ref_id))
        referrer = ref_res.scalar_one_or_none()
        if not referrer:
            ref_id = None
    res = await session.execute(select(User).where(User.tg_id == message.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, message.from_user.id, referrer_id=ref_id)
        if referrer:
            current_ref_count = int(getattr(referrer, "referral_count", 0) or 0)
            if current_ref_count < 6:
                new_ref_count = current_ref_count + 1
                referrer.base_daily_limit = int(referrer.base_daily_limit or 0) + 30
                referrer.referral_count = new_ref_count
                referrer.ref_bonus_expires_at = datetime.utcnow() + timedelta(days=5)
                await session.commit()
                try:
                    await message.bot.send_message(
                        referrer.tg_id,
                        format_nastya_text(f"Твой друг зашел! Даю тебе +30 сообщений в день (Бонус {new_ref_count}/6).")
                    )
                except Exception:
                    pass
            else:
                await session.commit()
        else:
            await session.commit()
    scen_key = user.current_scenario or "alley"
    await session.execute(delete(ChatMessage).where(ChatMessage.user_id == user.id))
    if scen_key.startswith("custom:"):
        starting_interest = 45
    else:
        starting_interest = int(SCENARIOS.get(scen_key, SCENARIOS["alley"]).get("starting_interest", 45) or 45)
    set_current_interest(user, starting_interest)
    name_fallback = message.from_user.first_name or "незнакомец"
    ds = DialogueSession(
        user_id=user.id,
        scenario_key=scen_key,
        user_name_at_start=user.user_name or name_fallback,
        saved_interest=starting_interest,
        last_message_preview="",
        updated_at=datetime.utcnow(),
    )
    session.add(ds)
    await session.flush()
    session.add(
        MemoryFact(
            session_id=ds.id,
            fact_text=_build_initial_memory_fact_text(scen_key),
            is_pinned=True,
        )
    )
    user.active_session_id = ds.id
    await session.commit()
    await _send_intro(user, scen_key, message.bot, session)

@router.callback_query(F.data == "age_accept")
async def cb_age_accept(callback: CallbackQuery, session: AsyncSession, session_http: aiohttp.ClientSession, cfg: Config):
    lock_key = _callback_lock_key(callback)
    if lock_key in processing_callbacks:
        await callback.answer()
        return
    processing_callbacks.add(lock_key)
    try:
        res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
        user = res.scalar_one_or_none()
        if not user:
            user = await get_or_create_user(session, callback.from_user.id)
        user.status_18 = 1
        user.current_scenario = "alley"
        user.interest_alley = 30
        if user.referrer_id and user.referrer_id != user.tg_id:
            await grant_referral_bonus_if_possible(session, user.referrer_id)
        await session.commit()
        await session.execute(delete(ChatMessage).where(ChatMessage.user_id == user.id))
        scen_key = "alley"
        meta = SCENARIOS[scen_key]
        set_current_interest(user, int(meta["starting_interest"]))
        name_fallback = callback.from_user.first_name or "незнакомец"
        ds = DialogueSession(
            user_id=user.id,
            scenario_key=scen_key,
            user_name_at_start=user.user_name or name_fallback,
            saved_interest=int(meta["starting_interest"]),
            last_message_preview="",
            updated_at=datetime.utcnow(),
        )
        session.add(ds)
        await session.flush()
        session.add(
            MemoryFact(
                session_id=ds.id,
                fact_text=_build_initial_memory_fact_text(scen_key),
                is_pinned=True,
            )
        )
        user.active_session_id = ds.id
        await session.commit()
        await callback.answer()
        await _send_intro(user, scen_key, callback.bot, session)
    finally:
        processing_callbacks.discard(lock_key)

@router.message(Command(commands=["roles"], ignore_case=True))
async def cmd_scenario(message: Message, session: AsyncSession):
    await message.delete()
    res = await session.execute(select(User).where(User.tg_id == message.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, message.from_user.id)
    items, page, total_pages, show_create = await _get_scenario_tab_page(session, user, "official", 0)
    current_meta = SCENARIOS.get(user.current_scenario or "alley", SCENARIOS["alley"])
    current_name = _scenario_localized(current_meta, "name", _user_lang(user)) or tr(user, "scenario_name_fallback")
    text = format_nastya_text(
        f"{_t(user, 'current_scenario')}: {current_name}\n\n"
        f"{_t(user, 'scenarios')}:"
    )
    kb = _build_scenario_tabs_keyboard("official", page, total_pages, items, show_create, user)
    await message.answer(text, reply_markup=kb)

@router.callback_query(F.data == "scenario_menu")
async def cb_scen_menu(callback: CallbackQuery, session: AsyncSession):
    lock_key = _callback_lock_key(callback)
    if lock_key in processing_callbacks:
        await callback.answer()
        return
    processing_callbacks.add(lock_key)
    try:
        await _render_scenario_menu(callback, session, "official", 0)
        await callback.answer()
    finally:
        processing_callbacks.discard(lock_key)

@router.callback_query(F.data == "toggle_link")
async def cb_toggle_link(callback: CallbackQuery, session: AsyncSession):
    lock_key = _callback_lock_key(callback)
    if lock_key in processing_callbacks:
        await callback.answer()
        return
    processing_callbacks.add(lock_key)
    try:
        res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
        user = res.scalar_one_or_none()
        if not user:
            user = await get_or_create_user(session, callback.from_user.id)
        user.link_enabled = not user.link_enabled
        await session.commit()
        meta = SCENARIOS[user.current_scenario or "alley"]
        intro_localized = _scenario_localized(meta, "intro_text", _user_lang(user)) or str(meta.get("intro_text", ""))
        new_caption = _build_intro_caption(user, intro_localized)
        new_kb = kb_scenario_controls(user)
        try:
            await callback.message.edit_caption(caption=new_caption, reply_markup=new_kb)
        except Exception as e:
            if "message is not modified" in str(e):
                await callback.answer()
                return
            logging.error(f"Ошибка UI: {e}")
        await callback.answer()
    finally:
        processing_callbacks.discard(lock_key)

@router.callback_query(F.data == "toggle_answers")
async def cb_toggle_answers(callback: CallbackQuery, session: AsyncSession):
    lock_key = _callback_lock_key(callback)
    if lock_key in processing_callbacks:
        await callback.answer()
        return
    processing_callbacks.add(lock_key)
    try:
        res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
        user = res.scalar_one_or_none()
        if not user:
            user = await get_or_create_user(session, callback.from_user.id)
        user.answers_enabled = not user.answers_enabled
        await session.commit()
        meta = SCENARIOS[user.current_scenario or "alley"]
        intro_localized = _scenario_localized(meta, "intro_text", _user_lang(user)) or str(meta.get("intro_text", ""))
        new_caption = _build_intro_caption(user, intro_localized)
        new_kb = kb_scenario_controls(user)
        try:
            await callback.message.edit_caption(caption=new_caption, reply_markup=new_kb)
        except Exception as e:
            if "message is not modified" in str(e):
                await callback.answer()
                return
            logging.error(f"Ошибка UI: {e}")
        await callback.answer()
    finally:
        processing_callbacks.discard(lock_key)

@router.callback_query(F.data.startswith("scenario_page:"))
async def cb_scenario_page(callback: CallbackQuery, session: AsyncSession):
    lock_key = _callback_lock_key(callback)
    if lock_key in processing_callbacks:
        await callback.answer()
        return
    processing_callbacks.add(lock_key)
    try:
        page = int((callback.data or "").split(":", 1)[-1] or 0)
        await _render_scenario_menu(callback, session, "official", page)
        await callback.answer()
    finally:
        processing_callbacks.discard(lock_key)

@router.callback_query(F.data.startswith("scenario_tab:"))
async def cb_scenario_tab(callback: CallbackQuery, session: AsyncSession):
    lock_key = _callback_lock_key(callback)
    if lock_key in processing_callbacks:
        await callback.answer()
        return
    processing_callbacks.add(lock_key)
    try:
        payload = (callback.data or "").split(":")
        tab = payload[1] if len(payload) > 1 else "official"
        if tab == "my":
            tab = "mine"
        try:
            page = int(payload[2]) if len(payload) > 2 else 0
        except Exception:
            page = 0
        await _render_scenario_menu(callback, session, tab, page)
        await callback.answer()
    finally:
        processing_callbacks.discard(lock_key)

@router.callback_query(F.data == "scenario_custom_create")
async def cb_scenario_custom_create(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    await state.clear()
    await state.set_state(ScenarioWizard.name)
    await state.update_data(author_id=user.id, is_editing=False, wizard_lang=_user_lang(user))
    try:
        await callback.message.delete()
    except Exception:
        pass
    await render_wizard_step(callback, state, 1)
    await callback.answer()

@router.callback_query(F.data == "scenario_custom_edit_list")
async def cb_scenario_custom_edit_list(callback: CallbackQuery, session: AsyncSession):
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    scenarios = (
        await session.execute(
            select(CustomScenario)
            .where(CustomScenario.author_id == user.id, CustomScenario.is_public == False)
            .order_by(CustomScenario.id.desc())
        )
    ).scalars().all()
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(scenarios), 2):
        chunk = scenarios[i:i + 2]
        rows.append([
            InlineKeyboardButton(text=f"📝 {sc.name}", callback_data=f"wizard_edit_start:{sc.id}")
            for sc in chunk
        ])
    rows.append([InlineKeyboardButton(text=tr(user, "back"), callback_data="scenario_tab:mine:0")])
    kb = build_inline_keyboard(rows)
    text = format_nastya_text(tr(user, "wizard_edit_list_text"))
    try:
        await callback.message.edit_text(text, reply_markup=kb)
    except Exception:
        await callback.message.answer(text, reply_markup=kb)
    await callback.answer()

@router.callback_query(F.data.startswith("wizard_edit_start:"))
async def cb_wizard_edit_start(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    try:
        scenario_id = int((callback.data or "").split(":", 1)[-1])
    except Exception:
        await callback.answer()
        return
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    scenario = (
        await session.execute(
            select(CustomScenario).where(
                CustomScenario.id == scenario_id,
                CustomScenario.author_id == user.id,
                CustomScenario.is_public == False,
            )
        )
    ).scalar_one_or_none()
    if not scenario:
        await callback.answer(tr(user, "wizard_edit_unavailable"), show_alert=True)
        return
    await state.clear()
    await state.set_state(ScenarioWizard.name)
    await state.update_data(
        is_editing=True,
        author_id=user.id,
        wizard_lang=_user_lang(user),
        editing_scenario_id=scenario.id,
        name=scenario.name or "",
        char_name=scenario.char_name or "",
        appearance=scenario.appearance or "",
        clothing=scenario.clothing or "",
        personality=scenario.personality or "",
        bio=scenario.bio or "",
        preferences=scenario.preferences or "",
        first_msg=scenario.first_msg or "",
        player_actions=scenario.player_actions or "",
        world=scenario.world or "",
        scene_desc=scenario.scene_desc or "",
        memory_fact=scenario.memory_fact or "",
        location=scenario.location or "",
        creativity=scenario.creativity or "",
        media=scenario.media or "",
        preview=scenario.preview or "",
        privacy=scenario.privacy or "Приватный",
        final=scenario.final or "",
    )
    data = await state.get_data()
    try:
        await callback.message.delete()
    except Exception:
        pass
    await render_wizard_step(callback, state, 1)
    await callback.answer()

@router.callback_query(F.data.startswith("wizard_step_"))
async def cb_wizard_step(callback: CallbackQuery, state: FSMContext):
    try:
        step_number = int((callback.data or "").split("_")[-1])
    except Exception:
        await callback.answer()
        return
    await render_wizard_step(callback, state, step_number)
    await callback.answer()

@router.callback_query(F.data == "wizard_finish:private")
async def cb_wizard_finish_private(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    data = await state.get_data()
    data["privacy"] = "Приватный"
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    scenario = CustomScenario(
        author_id=user.id,
        name=(data.get("name") or "Мой сценарий"),
        char_name=(data.get("char_name") or None),
        appearance=(data.get("appearance") or None),
        clothing=(data.get("clothing") or None),
        personality=(data.get("personality") or None),
        bio=(data.get("bio") or None),
        preferences=(data.get("preferences") or None),
        first_msg=(data.get("first_msg") or None),
        player_actions=(data.get("player_actions") or None),
        world=(data.get("world") or None),
        scene_desc=(data.get("scene_desc") or None),
        memory_fact=(data.get("memory_fact") or None),
        location=(data.get("location") or None),
        creativity=(data.get("creativity") or None),
        media=(data.get("media") or None),
        preview=(data.get("preview") or None),
        privacy="Приватный",
        final="ready",
        intro_text=(data.get("first_msg") or data.get("scene_desc") or "Новый пользовательский сценарий"),
        location_context=(data.get("location") or "custom location"),
        is_public=False,
        price=0,
    )
    session.add(scenario)
    await session.commit()
    await state.clear()
    final_kb = build_inline_keyboard([
        [InlineKeyboardButton(text="🚀 Начать сценарий", callback_data=f"scenario_custom_start:{scenario.id}")]
    ])
    text = format_nastya_text("🎉 Сценарий создан! Это настоящий шедевр. Не теряйте времени — скорее запускайте его!")
    await callback.message.answer(text, reply_markup=final_kb)
    await callback.answer()

@router.callback_query(F.data.startswith("wizard_creativity:"))
async def cb_wizard_creativity(callback: CallbackQuery, state: FSMContext):
    value = (callback.data or "").split(":", 1)[-1]
    if value not in {"low", "medium", "high"}:
        await callback.answer()
        return
    await state.update_data(creativity=value)
    await render_wizard_step(callback, state, 15)
    await callback.answer()

@router.callback_query(F.data.startswith("wizard_media:"))
async def cb_wizard_media(callback: CallbackQuery, state: FSMContext):
    action = (callback.data or "").split(":", 1)[-1]
    if action == "select":
        await callback.answer(tr(callback.from_user, "wizard_media_dev"), show_alert=True)
        return
    if action == "skip":
        await state.update_data(media="skip")
        await render_wizard_step(callback, state, 16)
        await callback.answer()
        return
    await callback.answer()

@router.callback_query(F.data.startswith("scenario_custom_stub:"))
async def cb_scenario_custom_stub(callback: CallbackQuery, session: AsyncSession):
    try:
        scenario_id = int((callback.data or "").split(":", 1)[-1])
    except Exception:
        await callback.answer()
        return
    scenario = (await session.execute(select(CustomScenario).where(CustomScenario.id == scenario_id))).scalar_one_or_none()
    if not scenario:
        await callback.answer(tr(callback.from_user, "scenario_not_found"), show_alert=True)
        return
    kb = build_inline_keyboard([
        [InlineKeyboardButton(text="🚀 Начать сценарий", callback_data=f"scenario_custom_start:{scenario.id}")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="scenario_menu")]
    ])
    preview_text = format_nastya_text(
        f"{scenario.name}\n\n{scenario.preview or scenario.intro_text}\n\nЛокация: {scenario.location_context}"
    )
    try:
        await callback.message.edit_text(preview_text, reply_markup=kb)
    except Exception:
        await callback.message.answer(preview_text, reply_markup=kb)
    await callback.answer()

@router.callback_query(F.data == "wizard_back")
async def cb_wizard_back(callback: CallbackQuery, state: FSMContext):
    current_state = _wizard_state_name(await state.get_state())
    idx = _wizard_step_index(current_state)
    if idx <= 0:
        await callback.answer()
        return
    await render_wizard_step(callback, state, idx)
    await callback.answer()

@router.callback_query(F.data == "wizard_exit")
async def cb_wizard_exit(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    await state.clear()
    await cb_notebook_back_to_chat(callback, session)

@router.callback_query(F.data.startswith("wizard_pick:"))
async def cb_wizard_pick(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    parts = (callback.data or "").split(":", 2)
    if len(parts) < 3:
        await callback.answer()
        return
    field = parts[1]
    value = parts[2]
    if field not in WIZARD_FIELDS:
        await callback.answer()
        return
    await state.update_data(**{field: value})
    idx = _wizard_step_index(field)
    next_idx = idx + 1
    if next_idx >= len(WIZARD_FIELDS):
        res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
        user = res.scalar_one_or_none()
        if not user:
            user = await get_or_create_user(session, callback.from_user.id)
        await _wizard_finish(callback, session, state, user.id)
        await callback.answer()
        return
    next_field = WIZARD_FIELDS[next_idx]
    await state.set_state(getattr(ScenarioWizard, next_field))
    await render_wizard_step(callback, state, next_idx + 1)
    await callback.answer()

@router.message(ScenarioWizard.name)
@router.message(ScenarioWizard.char_name)
@router.message(ScenarioWizard.appearance)
@router.message(ScenarioWizard.clothing)
@router.message(ScenarioWizard.personality)
@router.message(ScenarioWizard.bio)
@router.message(ScenarioWizard.preferences)
@router.message(ScenarioWizard.first_msg)
@router.message(ScenarioWizard.player_actions)
@router.message(ScenarioWizard.world)
@router.message(ScenarioWizard.scene_desc)
@router.message(ScenarioWizard.memory_fact)
@router.message(ScenarioWizard.location)
@router.message(ScenarioWizard.creativity)
@router.message(ScenarioWizard.media)
@router.message(ScenarioWizard.preview)
@router.message(ScenarioWizard.privacy)
async def wizard_step_input(message: Message, state: FSMContext, session: AsyncSession):
    current_state = _wizard_state_name(await state.get_state())
    if current_state not in WIZARD_FIELDS:
        return
    value = (message.text or "").strip()
    idx = _wizard_step_index(current_state) + 1
    if current_state in {"creativity", "media", "privacy"}:
        await render_wizard_step(message, state, idx)
        return
    if not value:
        await render_wizard_step(message, state, idx)
        return
    await state.update_data(**{current_state: value})
    idx = _wizard_step_index(current_state)
    next_idx = idx + 1
    if next_idx >= len(WIZARD_FIELDS):
        res = await session.execute(select(User).where(User.tg_id == message.from_user.id))
        user = res.scalar_one_or_none()
        if not user:
            user = await get_or_create_user(session, message.from_user.id)
        await _wizard_finish(message, session, state, user.id)
        return
    await render_wizard_step(message, state, next_idx + 1)

@router.callback_query(F.data.startswith("scenario_custom_start:"))
async def cb_scenario_custom_start(callback: CallbackQuery, session: AsyncSession, bot: Bot):
    try:
        scenario_id = int((callback.data or "").split(":", 1)[-1])
    except Exception:
        await callback.answer()
        return
    scenario = (await session.execute(select(CustomScenario).where(CustomScenario.id == scenario_id))).scalar_one_or_none()
    if not scenario:
        await callback.answer("Сценарий не найден", show_alert=True)
        return
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    user.current_scenario = f"custom:{scenario.id}"
    set_current_interest(user, 45)
    name_fallback = callback.from_user.first_name or "незнакомец"
    ds = DialogueSession(
        user_id=user.id,
        scenario_key=f"custom:{scenario.id}",
        user_name_at_start=user.user_name or name_fallback,
        saved_interest=45,
        last_message_preview="",
        updated_at=datetime.utcnow(),
    )
    session.add(ds)
    await session.flush()
    session.add(
        MemoryFact(
            session_id=ds.id,
            fact_text=f"Настя и юзер начали пользовательский сюжет: {scenario.name}",
            is_pinned=True,
        )
    )
    if (scenario.memory_fact or "").strip():
        session.add(
            MemoryFact(
                session_id=ds.id,
                fact_text=(scenario.memory_fact or "").strip()[:150],
                is_pinned=True,
            )
        )
    assistant_opening = (scenario.first_msg or scenario.intro_text or "").strip()
    player_opening = (scenario.player_actions or "").strip()
    if player_opening:
        session.add(
            ChatMessage(
                user_id=user.id,
                session_id=ds.id,
                role="user",
                content=player_opening,
            )
        )
    if assistant_opening:
        session.add(
            ChatMessage(
                user_id=user.id,
                session_id=ds.id,
                role="assistant",
                content=assistant_opening,
            )
        )
    user.active_session_id = ds.id
    await session.commit()
    try:
        await callback.message.delete()
    except Exception:
        pass
    intro = _build_intro_caption(user, assistant_opening or scenario.intro_text)
    await bot.send_message(user.tg_id, intro, reply_markup=kb_scenario_controls(user))
    ds.last_message_preview = assistant_opening or scenario.intro_text
    ds.updated_at = datetime.utcnow()
    await session.commit()
    await callback.answer()

@router.callback_query(F.data.startswith("scenario_select:"))
async def cb_scenario_select(callback: CallbackQuery, session: AsyncSession, bot: Bot):
    lock_key = _callback_lock_key(callback)
    if lock_key in processing_callbacks:
        await callback.answer()
        return
    processing_callbacks.add(lock_key)
    try:
        scen_key = (callback.data or "").split(":", 1)[-1]
        res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
        user = res.scalar_one_or_none()
        if not user:
            user = await get_or_create_user(session, callback.from_user.id)
        await render_scenario_preview(callback, session, user, scen_key)
        await callback.answer()
    finally:
        processing_callbacks.discard(lock_key)

@router.callback_query(F.data.startswith("scenario_buy_preview:"))
async def cb_scenario_buy_preview(callback: CallbackQuery, session: AsyncSession):
    scen_key = (callback.data or "").split(":", 1)[-1]
    meta = SCENARIOS.get(scen_key)
    if not meta:
        await callback.answer(format_nastya_text(tr(callback.from_user, "scenario_not_found")), show_alert=False)
        return
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    price = int(meta.get("price", 0) or 0)
    unlocked = _get_unlocked_scenarios(user)
    if scen_key in unlocked or price <= 0:
        await render_scenario_preview(callback, session, user, scen_key)
        await callback.answer()
        return
    if int(user.premium_tokens or 0) < price:
        await show_insufficient_tokens(callback, user, scen_key, int(user.premium_tokens or 0), price)
        await callback.answer()
        return
    user.premium_tokens = int(user.premium_tokens or 0) - price
    unlocked.add(scen_key)
    _set_unlocked_scenarios(user, unlocked)
    await session.commit()
    await render_scenario_preview(callback, session, user, scen_key)
    await callback.answer()

@router.callback_query(F.data.startswith("scenario_confirm:"))
async def cb_scenario_confirm_preview(callback: CallbackQuery, session: AsyncSession, bot: Bot):
    scen_key = (callback.data or "").split(":", 1)[-1]
    meta = SCENARIOS.get(scen_key)
    if not meta:
        await callback.answer("Сюжет не найден", show_alert=True)
        return
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    price = int(meta.get("price", 0) or 0)
    unlocked = _get_unlocked_scenarios(user)
    if price > 0 and scen_key not in unlocked:
        await render_scenario_preview(callback, session, user, scen_key)
        await callback.answer()
        return
    user.current_scenario = scen_key
    set_current_interest(user, int(meta["starting_interest"]))
    name_fallback = callback.from_user.first_name or "незнакомец"
    ds = DialogueSession(
        user_id=user.id,
        scenario_key=scen_key,
        user_name_at_start=user.user_name or name_fallback,
        saved_interest=int(meta["starting_interest"]),
        last_message_preview="",
        updated_at=datetime.utcnow(),
    )
    session.add(ds)
    await session.flush()
    session.add(
        MemoryFact(
            session_id=ds.id,
            fact_text=_build_initial_memory_fact_text(scen_key),
            is_pinned=True,
        )
    )
    user.active_session_id = ds.id
    await session.commit()
    try:
        await callback.message.delete()
    except Exception:
        pass
    await _send_intro(user, scen_key, bot, session)
    ds.last_message_preview = _scenario_localized(meta, "intro_text", _user_lang(user)) or str(meta.get("intro_text", ""))
    ds.updated_at = datetime.utcnow()
    await session.commit()
    await callback.answer()

@router.callback_query(F.data == "scenario:confirm")
async def cb_scenario_confirm(callback: CallbackQuery, session: AsyncSession, bot: Bot):
    await callback.answer()
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    scen_key = PENDING_SCENARIO.get(user.tg_id, user.current_scenario or "alley")
    user.current_scenario = scen_key
    meta = SCENARIOS[scen_key]
    set_current_interest(user, int(meta["starting_interest"]))
    name_fallback = callback.from_user.first_name or "незнакомец"
    ds = DialogueSession(
        user_id=user.id,
        scenario_key=scen_key,
        user_name_at_start=user.user_name or name_fallback,
        saved_interest=int(meta["starting_interest"]),
        last_message_preview="",
        updated_at=datetime.utcnow(),
    )
    session.add(ds)
    await session.flush()
    session.add(
        MemoryFact(
            session_id=ds.id,
            fact_text=_build_initial_memory_fact_text(scen_key),
            is_pinned=True,
        )
    )
    user.active_session_id = ds.id
    await session.commit()
    try:
        await callback.message.delete()
    except Exception:
        pass
    clean_msg = await bot.send_message(
        chat_id=callback.from_user.id,
        text=".",
        reply_markup=ReplyKeyboardRemove()
    )
    try:
        await bot.delete_message(chat_id=callback.from_user.id, message_id=clean_msg.message_id)
    except Exception:
        pass
    await _send_intro(user, scen_key, bot, session)
    ds.last_message_preview = _scenario_localized(meta, "intro_text", _user_lang(user)) or str(meta.get("intro_text", ""))
    ds.updated_at = datetime.utcnow()
    await session.commit()

@router.callback_query(F.data == "scenario:set_anon")
async def cb_scenario_set_anon(callback: CallbackQuery, session: AsyncSession, bot: Bot):
    await callback.answer()
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    user.user_name = None
    scen_key = PENDING_SCENARIO.get(user.tg_id, user.current_scenario or "alley")
    user.current_scenario = scen_key
    meta = SCENARIOS[scen_key]
    set_current_interest(user, int(meta["starting_interest"]))
    name_fallback = callback.from_user.first_name or "незнакомец"
    ds = DialogueSession(
        user_id=user.id,
        scenario_key=scen_key,
        user_name_at_start=name_fallback,
        saved_interest=int(meta["starting_interest"]),
        last_message_preview="",
        updated_at=datetime.utcnow(),
    )
    session.add(ds)
    await session.flush()
    session.add(
        MemoryFact(
            session_id=ds.id,
            fact_text=_build_initial_memory_fact_text(scen_key),
            is_pinned=True,
        )
    )
    user.active_session_id = ds.id
    await session.commit()
    try:
        await callback.message.delete()
    except Exception:
        pass
    clean_msg = await bot.send_message(
        chat_id=callback.from_user.id,
        text=".",
        reply_markup=ReplyKeyboardRemove()
    )
    try:
        await bot.delete_message(chat_id=callback.from_user.id, message_id=clean_msg.message_id)
    except Exception:
        pass
    await _send_intro(user, scen_key, bot, session)
    ds.last_message_preview = _scenario_localized(meta, "intro_text", _user_lang(user)) or str(meta.get("intro_text", ""))
    ds.updated_at = datetime.utcnow()
    await session.commit()

@router.callback_query(F.data == "scenario:enter_name")
async def cb_scenario_enter_name(callback: CallbackQuery, session: AsyncSession):
    await callback.answer()
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    AWAITING_NAME.add(callback.from_user.id)
    try:
        await callback.message.delete()
    except Exception:
        pass
    clean_msg = await callback.bot.send_message(
        chat_id=callback.from_user.id,
        text=".",
        reply_markup=ReplyKeyboardRemove()
    )
    try:
        await callback.bot.delete_message(chat_id=callback.from_user.id, message_id=clean_msg.message_id)
    except Exception:
        pass
    await callback.message.answer(
        format_nastya_text("напиши имя, которое хочешь использовать"),
        reply_markup=ReplyKeyboardRemove()
    )
    await session.commit()



@router.message(Command(commands=["chats"], ignore_case=True))
async def cmd_return(message: Message, session: AsyncSession):
    await message.delete()
    res = await session.execute(select(User).where(User.tg_id == message.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, message.from_user.id)
    ds_res = await session.execute(
        select(DialogueSession).where(
            DialogueSession.user_id == user.id,
            DialogueSession.saved_interest > 5
        ).order_by(DialogueSession.updated_at.desc()).limit(10)
    )
    sessions = ds_res.scalars().all()
    if not sessions:
        return await message.answer(format_nastya_text(tr(user, "return_empty")))
    session_ids = [int(s.id) for s in sessions]
    msg_counts = {
        int(session_id): int(count or 0)
        for session_id, count in (
            await session.execute(
                select(ChatMessage.session_id, func.count(ChatMessage.id))
                .where(ChatMessage.session_id.in_(session_ids))
                .group_by(ChatMessage.session_id)
            )
        ).all()
    }
    note_counts = {
        int(session_id): int(count or 0)
        for session_id, count in (
            await session.execute(
                select(NotebookEntry.session_id, func.count(NotebookEntry.id))
                .where(NotebookEntry.session_id.in_(session_ids))
                .group_by(NotebookEntry.session_id)
            )
        ).all()
    }
    fact_counts = {
        int(session_id): int(count or 0)
        for session_id, count in (
            await session.execute(
                select(MemoryFact.session_id, func.count(MemoryFact.id))
                .where(MemoryFact.session_id.in_(session_ids))
                .group_by(MemoryFact.session_id)
            )
        ).all()
    }
    lines = []
    for idx, s in enumerate(sessions, start=1):
        meta = SCENARIOS.get(s.scenario_key, SCENARIOS["alley"])
        scen_name_raw = _scenario_localized(meta, "name", _user_lang(user)) or tr(user, "scenario_name_fallback")
        scen_parts = scen_name_raw.split(" ", 1)
        emoji_scen = "🎭"
        scen_name = scen_name_raw
        if scen_parts and re.match(r"^[^\w]+$", scen_parts[0], flags=re.UNICODE):
            emoji_scen = scen_parts[0]
            scen_name = scen_parts[1].strip() if len(scen_parts) > 1 else tr(user, "scenario_name_fallback")
        saved = max(0, min(100, int(s.saved_interest or 0)))
        msg_count = int(msg_counts.get(int(s.id), 0))
        note_count = int(note_counts.get(int(s.id), 0))
        fact_count = int(fact_counts.get(int(s.id), 0))
        gift_count = len(re.findall(r"\bgift:", str(s.memory or ""), flags=re.IGNORECASE))
        updated = s.updated_at.strftime("%d.%m") if s.updated_at else datetime.utcnow().strftime("%d.%m")
        player_name = (s.user_name_at_start or user.user_name or "-").strip()
        lines.append(
            f"{idx}. {emoji_scen} {scen_name} ({player_name}) — ❤️ {saved}%\n"
            f"💬 {msg_count} • 📓 {note_count} • 🧠 {fact_count} • 🎁 {gift_count} • 🕒 {updated}"
        )
    legend = "👤-имя | ❤️-статус | 💬-смс | 📓-блокнот | 🧠-память | 🎁-подакри"
    text = format_nastya_text(f"{tr(user, 'return_list_title')}\n\n" + "\n\n".join(lines) + f"\n\n{legend}")
    btns: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for i, s in enumerate(sessions, start=1):
        row.append(InlineKeyboardButton(text=str(i), callback_data=f"return:{s.id}"))
        if len(row) == 3:
            btns.append(row)
            row = []
    if row:
        btns.append(row)
    btns.append([InlineKeyboardButton(text=tr(user, "back_chat"), callback_data="return_back_to_chat")])
    kb = build_inline_keyboard(btns)
    await message.answer(text, reply_markup=kb, parse_mode="HTML")

@router.message(Command(commands=["mind"], ignore_case=True))
async def cmd_memory(message: Message, session: AsyncSession, state: FSMContext):
    await state.clear()
    await message.delete()
    res = await session.execute(select(User).where(User.tg_id == message.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, message.from_user.id)
    if not user.active_session_id:
        await message.answer(format_nastya_text(tr(user, "no_active_stories")))
        return
    facts = await _get_memory_facts(session, user.active_session_id)
    await message.answer(
        _memory_menu_text(facts, user),
        reply_markup=_memory_menu_keyboard(user),
        parse_mode="HTML"
    )

@router.message(Command(commands=["secret"], ignore_case=True))
async def cmd_notebook(message: Message, session: AsyncSession):
    await message.delete()
    res = await session.execute(select(User).where(User.tg_id == message.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, message.from_user.id)
    view = await _build_notebook_view(session, user, offset=0)
    if not view:
        remainder = NOTEBOOK_UPDATE_THRESHOLD
        if user.active_session_id:
            ds_res = await session.execute(
                select(DialogueSession).where(DialogueSession.id == user.active_session_id, DialogueSession.user_id == user.id)
            )
            ds = ds_res.scalar_one_or_none()
            if ds:
                counter = int(ds.msg_count_for_memory or 0)
                remainder = max(0, NOTEBOOK_UPDATE_THRESHOLD - counter)
        text = format_nastya_text(tr(user, "notebook_empty", count=remainder))
        back_kb = build_inline_keyboard([
            [InlineKeyboardButton(text=tr(user, "back"), callback_data="notebook_back_to_chat")]
        ])
        await message.answer(text, reply_markup=back_kb)
        return
    text, kb = view
    await message.answer(text, reply_markup=kb)

@router.callback_query(F.data.startswith("notebook_prev:"))
async def cb_notebook_prev(callback: CallbackQuery, session: AsyncSession):
    try:
        offset = int((callback.data or "").split(":", 1)[-1])
    except Exception:
        await callback.answer()
        return
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    view = await _build_notebook_view(session, user, offset=offset)
    if not view:
        await callback.answer(tr(user, "entries_empty"), show_alert=True)
        return
    text, kb = view
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()

@router.callback_query(F.data == "notebook_back_to_chat")
async def cb_notebook_back_to_chat(callback: CallbackQuery, session: AsyncSession):
    try:
        await callback.message.delete()
    except Exception:
        pass
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    ds = None
    if user.active_session_id:
        ds_res = await session.execute(
            select(DialogueSession).where(
                DialogueSession.id == user.active_session_id,
                DialogueSession.user_id == user.id
            )
        )
        ds = ds_res.scalar_one_or_none()
    scen_key = (ds.scenario_key if ds else user.current_scenario) or "alley"
    meta = SCENARIOS.get(scen_key, SCENARIOS["alley"])
    scenario_name = _scenario_localized(meta, "name", _user_lang(user)) or tr(user, "scenario_name_fallback")
    last_msg_text = _scenario_localized(meta, "intro_text", _user_lang(user)) or str(meta.get("intro_text", ""))
    if ds:
        last_msg_res = await session.execute(
            select(ChatMessage).where(
                ChatMessage.session_id == ds.id,
                ChatMessage.role == "assistant"
            ).order_by(ChatMessage.id.desc()).limit(1)
        )
        last_msg = last_msg_res.scalar_one_or_none()
        if last_msg and last_msg.content:
            last_msg_text = last_msg.content
    text_to_send = tr(user, "continue_story_quotes", name=scenario_name, text=last_msg_text)
    await callback.message.answer(format_nastya_text(text_to_send))
    await callback.answer()

@router.callback_query(F.data == "notebook_close")
async def cb_notebook_close(callback: CallbackQuery):
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.answer()

@router.callback_query(F.data == "notebook_discuss")
async def cb_notebook_discuss(callback: CallbackQuery, session: AsyncSession, session_http: aiohttp.ClientSession, cfg: Config):
    try:
        await callback.message.delete()
    except Exception:
        pass
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    if not user.active_session_id:
        await callback.message.answer(format_nastya_text(tr(user, "choose_story_first")))
        await callback.answer()
        return
    ds_res = await session.execute(
        select(DialogueSession).where(DialogueSession.id == user.active_session_id, DialogueSession.user_id == user.id)
    )
    ds = ds_res.scalar_one_or_none()
    if not ds:
        await callback.message.answer(format_nastya_text(tr(user, "choose_story_first")))
        await callback.answer()
        return
    recent_res = await session.execute(
        select(ChatMessage).where(ChatMessage.session_id == ds.id).order_by(ChatMessage.id.desc()).limit(10)
    )
    history = [{"role": m.role, "content": m.content} for m in reversed(recent_res.scalars().all())]
    meta = SCENARIOS.get(ds.scenario_key, SCENARIOS["alley"])
    hidden_context = "Юзер только что прочитал твою последнюю запись в дневнике и хочет её обсудить. Отреагируй на это бурно!"
    discuss_prompt = [
        {
            "role": "system",
            "content": (
                f"{SYSTEM_PROMPT}\n"
                f"вы в сюжете {_scenario_localized(meta, 'name', _user_lang(user))}. локация: {meta['location_context']}.\n"
                f"Скрытый системный контекст: {hidden_context}"
            )
        }
    ] + history + [{"role": "user", "content": hidden_context}]
    raw = await generate_text(cfg.ai_key, cfg.model, discuss_prompt, session_http)
    reply = re.sub(r"\[\[.*?\]\]", "", raw or "", flags=re.DOTALL).strip()
    if not reply:
        reply = "*фыркнула и прищурилась* уф, ты умеешь удивлять..."
    reply = format_nastya_text(reply)
    session.add(ChatMessage(user_id=user.id, session_id=ds.id, role="user", content=hidden_context))
    session.add(ChatMessage(user_id=user.id, session_id=ds.id, role="assistant", content=reply))
    ds.last_message_preview = reply
    ds.updated_at = datetime.utcnow()
    await session.commit()
    await callback.message.answer(reply)
    await callback.answer()

@router.callback_query(F.data == "memory_menu_refresh")
async def cb_memory_menu_refresh(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    await state.clear()
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    if not user.active_session_id:
        await callback.message.answer(format_nastya_text(tr(user, "no_active_stories")))
        await callback.answer()
        return
    facts = await _get_memory_facts(session, user.active_session_id)
    try:
        await callback.message.edit_text(
            _memory_menu_text(facts, user),
            reply_markup=_memory_menu_keyboard(user),
            parse_mode="HTML"
        )
    except Exception:
        await callback.message.answer(
            _memory_menu_text(facts, user),
            reply_markup=_memory_menu_keyboard(user),
            parse_mode="HTML"
        )
    await callback.answer()

@router.callback_query(F.data == "memory_pin")
async def cb_memory_pin(callback: CallbackQuery, session: AsyncSession):
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    facts = await _get_memory_facts(session, user.active_session_id) if user.active_session_id else []
    if not facts:
        await callback.answer(tr(user, "facts_empty"), show_alert=True)
        return
    await callback.message.edit_text(
        format_nastya_text(tr(user, "memory_pick_pin")),
        reply_markup=_memory_pick_keyboard("pin", facts, user)
    )
    await callback.answer()

@router.callback_query(F.data == "memory_delete")
async def cb_memory_delete(callback: CallbackQuery, session: AsyncSession):
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    facts = await _get_memory_facts(session, user.active_session_id) if user.active_session_id else []
    if not facts:
        await callback.answer(tr(user, "facts_empty"), show_alert=True)
        return
    await callback.message.edit_text(
        format_nastya_text(tr(user, "memory_pick_delete")),
        reply_markup=_memory_pick_keyboard("delete", facts, user)
    )
    await callback.answer()

@router.callback_query(F.data == "memory_edit")
async def cb_memory_edit(callback: CallbackQuery, session: AsyncSession):
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    facts = await _get_memory_facts(session, user.active_session_id) if user.active_session_id else []
    if not facts:
        await callback.answer(tr(user, "facts_empty"), show_alert=True)
        return
    await callback.message.edit_text(
        format_nastya_text(tr(user, "memory_pick_edit")),
        reply_markup=_memory_pick_keyboard("edit", facts, user)
    )
    await callback.answer()

@router.callback_query(F.data == "memory_add")
async def cb_memory_add(callback: CallbackQuery, state: FSMContext):
    user = callback.from_user
    await state.set_state(MemoryInputStates.adding_fact)
    await callback.message.answer(
        format_nastya_text(tr(user, "memory_add_prompt")),
        reply_markup=_memory_input_cancel_keyboard(user)
    )
    await callback.answer()

@router.callback_query(F.data.startswith("memory_pick:"))
async def cb_memory_pick(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    parts = (callback.data or "").split(":")
    if len(parts) != 3:
        await callback.answer()
        return
    action = parts[1]
    try:
        index = int(parts[2])
    except Exception:
        await callback.answer()
        return
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    if not user.active_session_id:
        await callback.message.answer(format_nastya_text(tr(user, "no_active_stories")))
        await callback.answer()
        return
    facts = await _get_memory_facts(session, user.active_session_id)
    if index < 1 or index > len(facts):
        await callback.answer(tr(user, "memory_no_such_fact"), show_alert=True)
        return
    fact = facts[index - 1]
    if action == "pin":
        fact.is_pinned = not fact.is_pinned
    elif action == "delete":
        await session.delete(fact)
    elif action == "edit":
        await state.set_state(MemoryInputStates.editing_fact)
        await state.update_data(edit_index=index)
        await callback.message.answer(
            format_nastya_text(tr(user, "memory_edit_prompt", index=index)),
            reply_markup=_memory_input_cancel_keyboard(user)
        )
        await callback.answer()
        return
    else:
        await callback.answer()
        return
    await session.commit()
    refreshed = await _get_memory_facts(session, user.active_session_id)
    try:
        await callback.message.edit_text(
            _memory_menu_text(refreshed),
            reply_markup=_memory_menu_keyboard(user),
            parse_mode="HTML"
        )
    except Exception:
        await callback.message.answer(
            _memory_menu_text(refreshed, user),
            reply_markup=_memory_menu_keyboard(user),
            parse_mode="HTML"
        )
    await callback.answer()

@router.callback_query(F.data == "memory_input_cancel")
async def cb_memory_input_cancel(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    await state.clear()
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    if not user.active_session_id:
        await callback.message.answer(format_nastya_text(tr(user, "no_active_stories")))
        await callback.answer()
        return
    refreshed = await _get_memory_facts(session, user.active_session_id)
    await callback.message.answer(
        _memory_menu_text(refreshed, user),
        reply_markup=_memory_menu_keyboard(user),
        parse_mode="HTML"
    )
    await callback.answer()

@router.message(MemoryInputStates.adding_fact, F.text)
async def on_memory_add_input(message: Message, session: AsyncSession, state: FSMContext):
    text_value = (message.text or "").strip()
    if not text_value:
        await message.answer(format_nastya_text(tr(message.from_user, "memory_write_fact")))
        return
    if len(text_value) > 200:
        await message.answer(format_nastya_text(tr(message.from_user, "memory_too_long")))
        return
    res = await session.execute(select(User).where(User.tg_id == message.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, message.from_user.id)
    if not user.active_session_id:
        await state.clear()
        await message.answer(format_nastya_text(tr(user, "no_active_stories")))
        return
    data = await state.get_data()
    from_gift_memory_fragment = bool(data.get("gift_memory_fragment"))
    facts = await _get_memory_facts(session, user.active_session_id)
    if from_gift_memory_fragment:
        if len(facts) < 10:
            session.add(
                MemoryFact(
                    session_id=user.active_session_id,
                    fact_text=text_value,
                    is_pinned=True,
                )
            )
        else:
            oldest_unpinned = next((f for f in facts if not f.is_pinned), None)
            if oldest_unpinned:
                oldest_unpinned.fact_text = text_value
                oldest_unpinned.is_pinned = True
            else:
                await state.clear()
                await message.answer(format_nastya_text(tr(user, "memory_all_pinned")))
                return
    elif len(facts) < 10:
        session.add(
            MemoryFact(
                session_id=user.active_session_id,
                fact_text=text_value,
            )
        )
    else:
        oldest_unpinned = next((f for f in facts if not f.is_pinned), None)
        if oldest_unpinned:
            oldest_unpinned.fact_text = text_value
        else:
            await state.clear()
            await message.answer(format_nastya_text(tr(user, "memory_all_pinned")))
            return
    await session.commit()
    await state.clear()
    if from_gift_memory_fragment:
        await message.answer(format_nastya_text("*довольно улыбнулась* мм, принято. теперь это вшито в мою память. навсегда."))
        return
    refreshed = await _get_memory_facts(session, user.active_session_id)
    await message.answer(
        _memory_menu_text(refreshed, user),
        reply_markup=_memory_menu_keyboard(user),
        parse_mode="HTML"
    )

@router.message(MemoryInputStates.editing_fact, F.text)
async def on_memory_edit_input(message: Message, session: AsyncSession, state: FSMContext):
    text_value = (message.text or "").strip()
    if not text_value:
        await message.answer(format_nastya_text(tr(message.from_user, "memory_write_fact")))
        return
    if len(text_value) > 200:
        await message.answer(format_nastya_text(tr(message.from_user, "memory_too_long_short")))
        return
    data = await state.get_data()
    index = int(data.get("edit_index", 0) or 0)
    res = await session.execute(select(User).where(User.tg_id == message.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, message.from_user.id)
    if not user.active_session_id:
        await state.clear()
        await message.answer(format_nastya_text(tr(user, "no_active_stories")))
        return
    facts = await _get_memory_facts(session, user.active_session_id)
    if index < 1 or index > len(facts):
        await state.clear()
        await message.answer(format_nastya_text(tr(user, "memory_no_such_index")))
        return
    facts[index - 1].fact_text = text_value
    await session.commit()
    await state.clear()
    refreshed = await _get_memory_facts(session, user.active_session_id)
    await message.answer(
        _memory_menu_text(refreshed, user),
        reply_markup=_memory_menu_keyboard(user),
        parse_mode="HTML"
    )

@router.callback_query(F.data == "memory_back_chat")
async def cb_memory_back_chat(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    await state.clear()
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    if not user.active_session_id:
        try:
            await callback.message.delete()
        except Exception:
            await callback.message.answer(format_nastya_text(tr(user, "no_active_stories")))
        await callback.answer()
        return
    ds_res = await session.execute(
        select(DialogueSession).where(
            DialogueSession.id == user.active_session_id,
            DialogueSession.user_id == user.id
        )
    )
    ds = ds_res.scalar_one_or_none()
    if not ds:
        try:
            await callback.message.delete()
        except Exception:
            await callback.message.answer(format_nastya_text("У тебя нет активных историй"))
        await callback.answer()
        return
    scenario_meta = SCENARIOS.get(ds.scenario_key, SCENARIOS["alley"])
    scenario_name = _scenario_localized(scenario_meta, "name", _user_lang(user)) or tr(user, "scenario_name_fallback")
    last_msgs_query = select(ChatMessage).where(
        ChatMessage.session_id == ds.id,
        ChatMessage.role == "assistant"
    ).order_by(ChatMessage.id.desc()).limit(2)
    assistant_msgs = (await session.execute(last_msgs_query)).scalars().all()
    if len(assistant_msgs) >= 2:
        last_message_text = assistant_msgs[1].content
    elif assistant_msgs:
        last_message_text = assistant_msgs[0].content
    else:
        last_message_text = _scenario_localized(scenario_meta, "intro_text", _user_lang(user)) or str(scenario_meta.get("intro_text", ""))
    await callback.message.answer(
        format_nastya_text(
            f"Ты продолжаешь сюжет \"{scenario_name}\".\n\nВот на чем ты остановился:\n\"{last_message_text}\""
        )
    )
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.answer()

@router.callback_query(F.data == "return_back_to_chat")
async def cb_return_back_to_chat(callback: CallbackQuery, session: AsyncSession):
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    if not user.active_session_id:
        try:
            await callback.message.delete()
        except Exception:
            await callback.message.answer(format_nastya_text("У тебя нет активных историй"))
        await callback.answer()
        return
    ds_res = await session.execute(
        select(DialogueSession).where(
            DialogueSession.id == user.active_session_id,
            DialogueSession.user_id == user.id
        )
    )
    ds = ds_res.scalar_one_or_none()
    if not ds:
        try:
            await callback.message.delete()
        except Exception:
            await callback.message.answer(format_nastya_text("У тебя нет активных историй"))
        await callback.answer()
        return
    scenario_meta = SCENARIOS.get(ds.scenario_key, SCENARIOS["alley"])
    scenario_name = _scenario_localized(scenario_meta, "name", _user_lang(user)) or tr(user, "scenario_name_fallback")
    last_msgs_query = select(ChatMessage).where(
        ChatMessage.session_id == ds.id,
        ChatMessage.role == "assistant"
    ).order_by(ChatMessage.id.desc()).limit(2)
    assistant_msgs = (await session.execute(last_msgs_query)).scalars().all()
    if len(assistant_msgs) >= 2:
        last_message_text = assistant_msgs[1].content
    elif assistant_msgs:
        last_message_text = assistant_msgs[0].content
    else:
        last_message_text = _scenario_localized(scenario_meta, "intro_text", _user_lang(user)) or str(scenario_meta.get("intro_text", ""))
    await callback.message.answer(
        format_nastya_text(
            f"Ты продолжаешь сюжет {scenario_name}. Вот на чем остановился:\n\"{last_message_text}\""
        )
    )
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.answer()

@router.callback_query(F.data == "my_ref_link")
async def cb_my_ref_link(callback: CallbackQuery):
    bot_user = await callback.bot.get_me()
    ref_link = f"https://t.me/{bot_user.username}?start={callback.from_user.id}"
    await callback.message.answer(
        format_nastya_text(
            f"Твоя личная ссылка для приглашения друзей:\n\n{ref_link}\n\nЗа каждого друга я накину тебе +30 сообщений! *подмигнула*"
        )
    )
    await callback.answer()

@router.callback_query(F.data == "check_subscription")
async def cb_check_subscription(callback: CallbackQuery, session: AsyncSession):
    user_id = callback.from_user.id
    member = await callback.bot.get_chat_member(chat_id="@Nastya_AI_Updates", user_id=user_id)
    print(f"DEBUG: Status in channel for {user_id} is {member.status}")
    status = getattr(member, "status", "left")
    if status in {"member", "administrator", "creator"}:
        res = await session.execute(select(User).where(User.tg_id == user_id))
        user = res.scalar_one_or_none()
        if not user:
            user = await get_or_create_user(session, user_id)
        if user.sub_bonus_claimed:
            await callback.message.answer(format_nastya_text(tr(user, "bonus_already_active")))
        else:
            user.base_daily_limit = int(user.base_daily_limit or 0) + 5
            user.sub_bonus_claimed = True
            user.sub_bonus_expires_at = datetime.utcnow() + timedelta(days=5)
            await session.commit()
            await callback.message.answer(format_nastya_text(tr(user, "bonus_activated")))
    elif status == "left":
        await callback.message.answer(format_nastya_text(tr(callback.from_user, "bonus_not_subscribed")))
    else:
        await callback.message.answer(format_nastya_text(tr(callback.from_user, "bonus_not_subscribed")))
    await callback.answer()

ALLOWED_USERS = [5006997896, 1488231387]

@router.message(Command(commands=["snap"], ignore_case=True))
async def cmd_image(message: Message, session: AsyncSession, cfg: Config, bot: Bot, session_http: aiohttp.ClientSession):
    user_id = message.from_user.id
    
    if user_id not in ALLOWED_USERS:
        return 
    temp_msg = None 

    try:
        res = await session.execute(select(User).where(User.tg_id == user_id))
        user = res.scalar_one_or_none()
        
        if not user or (user.premium_tokens or 0) < 5:
            await message.answer(format_nastya_text("Вздохнула.. у тебя не хватает жетонов 💛 на фотосессию.."))
            return

        user_input = (message.text or "").replace("/snap", "").strip()
        interest = get_current_interest(user)
        if interest < 40:
            auto_clothing = "wearing casual outfit, emerald eyes, smiling"
        elif interest <= 70:
            auto_clothing = "wearing stylish city outfit, confident pose, emerald eyes"
        else:
            auto_clothing = "wearing cinematic futuristic outfit, heroic pose, emerald eyes"
        source_prompt = user_input if user_input else auto_clothing
        
        await bot.send_chat_action(message.chat.id, "upload_photo")
        temp_msg = await message.answer(format_nastya_text("Подготовила камеру и ищу удачный ракурс... 📸"))

        history_objs = await fetch_last_messages(session, user.id)
        history = [{"role": m.role, "content": m.content} for m in history_objs]
        prompt_source = await ai_logic.get_image_context(
            cfg.ai_key,
            cfg.model,
            history,
            session_http,
            source_prompt,
            int(get_current_interest(user)),
            getattr(user, "image_style", "realistic") or "realistic",
        )
        if not prompt_source:
            prompt_source = "portrait, realistic skin texture, detailed anatomy"
        final_prompt = (prompt_source or "").strip() or (source_prompt or "").strip() or "nastya portrait, realistic skin texture"
        full_body_keywords = ["рост", "полностью", "ноги"]
        is_full_body = any(k in source_prompt.lower() for k in full_body_keywords)
        img_size = "portrait_16_9" if is_full_body else "portrait_4_3"
        runpod_api_key = getattr(cfg, "RUNPOD_API_KEY", None) or cfg.runpod_api_key
        runpod_endpoint_id = getattr(cfg, "RUNPOD_ENDPOINT_ID", None) or cfg.runpod_endpoint_id
        
        print(f"--- [DEBUG] Запрос фото для {user_id} ---")
        image_bytes, err = await ai_logic.generate_flux_image(
            api_key=runpod_api_key,
            endpoint_id=runpod_endpoint_id,
            prompt=final_prompt,
            image_size=img_size,
            sd_model_name=getattr(cfg, "SD_MODEL_NAME", None) or getattr(cfg, "sd_model_name", ""),
        )

        if image_bytes:
            photo_file = BufferedInputFile(image_bytes, filename="photo.jpg")
            await message.answer_photo(photo=photo_file, caption=format_nastya_text("Вот, как и просил... *ухмыльнулась* 🔥"))
            
            user.premium_tokens -= 5
            await session.commit()
            if temp_msg: await temp_msg.delete()
        else:
            print(f"--- [DEBUG] Ошибка: {err} ---")
            await message.answer(format_nastya_text("Сегодня не получилось сделать кадр. Давай пока продолжим диалог."))

    except Exception as e:
        print(f"🚨 Ошибка в cmd_image: {e}")

async def _render_gallery_page(message_target: Message | CallbackQuery, session: AsyncSession, user: User, page_index: int):
    scenario_key = await _resolve_current_scenario_key(session, user)
    safe_page = max(1, min(GALLERY_TOTAL_IMAGES, page_index))
    unlocked = await _get_unlocked_gallery_set(session, user.id, scenario_key)
    opened_count = len([i for i in unlocked if 1 <= i <= GALLERY_TOTAL_IMAGES])
    ds = None
    if user.active_session_id:
        ds = (
            await session.execute(
                select(DialogueSession).where(
                    DialogueSession.id == user.active_session_id,
                    DialogueSession.user_id == user.id
                )
            )
        ).scalar_one_or_none()
    msg_count = int(getattr(ds, "msg_count_for_gallery", 0) or 0)
    next_threshold = next((m for m in GALLERY_MILESTONES if m > msg_count), None)
    messages_left = 0 if next_threshold is None else max(0, next_threshold - msg_count)
    threshold = GALLERY_MILESTONES[safe_page - 1]
    is_opened = safe_page in unlocked
    scenario_meta = SCENARIOS.get(scenario_key, SCENARIOS["alley"])
    scenario_name = _scenario_localized(scenario_meta, "name", _user_lang(user)) or tr(user, "scenario_name_fallback")
    text = _gallery_status_text(scenario_name, opened_count, safe_page, messages_left, threshold, is_opened)
    kb = _gallery_page_keyboard(safe_page, user)
    if is_opened:
        file_id = await _get_gallery_media_file_id(session, scenario_key, safe_page)
        photo_source = file_id or "https://placehold.co/1024x1024/png?text=Nastya+Gallery"
        if isinstance(message_target, CallbackQuery):
            await message_target.message.answer_photo(photo=photo_source, caption=text, reply_markup=kb)
        else:
            await message_target.answer_photo(photo=photo_source, caption=text, reply_markup=kb)
    else:
        if isinstance(message_target, CallbackQuery):
            await message_target.message.answer(text, reply_markup=kb)
        else:
            await message_target.answer(text, reply_markup=kb)

async def cmd_gallery(message: Message, session: AsyncSession):
    if message.from_user.id != ADMIN_ID:
        await message.answer(
            format_nastya_text("Этот раздел пока только для VIP-доступа. Позже открою его для всех.")
        )
        return
    res = await session.execute(select(User).where(User.tg_id == message.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, message.from_user.id)
    await _render_gallery_page(message, session, user, 1)

@router.callback_query(F.data.startswith("gallery_page:"))
async def cb_gallery_page(callback: CallbackQuery, session: AsyncSession):
    try:
        page_index = int((callback.data or "").split(":", 1)[-1])
    except Exception:
        await callback.answer()
        return
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    try:
        await callback.message.delete()
    except Exception:
        pass
    await _render_gallery_page(callback, session, user, page_index)
    await callback.answer()

@router.callback_query(F.data == "gallery_unlock_next")
async def cb_gallery_unlock_next(callback: CallbackQuery, session: AsyncSession):
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    scenario_key = await _resolve_current_scenario_key(session, user)
    unlocked = await _get_unlocked_gallery_set(session, user.id, scenario_key)
    next_idx = _gallery_next_unlock_index(unlocked)
    if next_idx is None:
        await callback.answer(tr(user, "gallery_all_opened"), show_alert=True)
        return
    if int(user.premium_tokens or 0) < GALLERY_UNLOCK_PRICE:
        await callback.message.answer(
            format_nastya_text(tr(user, "gallery_not_enough", price=GALLERY_UNLOCK_PRICE))
        )
        await callback.answer()
        return
    user.premium_tokens = int(user.premium_tokens or 0) - GALLERY_UNLOCK_PRICE
    session.add(
        UnlockedGalleryImage(
            user_id=user.id,
            scenario_key=scenario_key,
            image_index=next_idx
        )
    )
    await session.commit()
    scenario_meta = SCENARIOS.get(scenario_key, SCENARIOS["alley"])
    scenario_name = _scenario_localized(scenario_meta, "name", _user_lang(user)) or tr(user, "scenario_name_fallback")
    await callback.message.answer(
        format_nastya_text(
            tr(user, "gallery_unlocked", name=scenario_name)
        )
    )
    try:
        await callback.message.delete()
    except Exception:
        pass
    await _render_gallery_page(callback, session, user, next_idx)
    await callback.answer()

@router.message(Command("language"))
async def cmd_language(message: Message, session: AsyncSession):
    res = await session.execute(select(User).where(User.tg_id == message.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, message.from_user.id)
    lang = _user_lang(user)
    kb = build_inline_keyboard([
        [InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang_set:ru")],
        [InlineKeyboardButton(text="🇺🇦 Українська", callback_data="lang_set:uk")],
        [InlineKeyboardButton(text="🇺🇸 English", callback_data="lang_set:en")],
        [InlineKeyboardButton(text=STRINGS[lang]["back_chat"], callback_data="notebook_back_to_chat")],
    ])
    await message.answer(format_nastya_text(_t(user, "choose_language")), reply_markup=kb)

@router.message(Command("reset_plan"))
async def cmd_reset_plan(message: Message, session: AsyncSession):
    if not _is_admin(message.from_user.id):
        return
    parts = (message.text or "").split()
    target_tg_id = message.from_user.id
    if len(parts) >= 2:
        try:
            target_tg_id = int(parts[1])
        except Exception:
            return await message.answer(format_nastya_text("Неверный ID. Используй: /reset_plan {id_пользователя}"))
    res = await session.execute(select(User).where(User.tg_id == int(target_tg_id)))
    user = res.scalar_one_or_none() or await get_or_create_user(session, int(target_tg_id))
    user.current_tariff = "FREE"
    user.subscription_expiry = None
    user.base_daily_limit = 50
    await session.commit()
    await message.answer(
        format_nastya_text(
            f"Опа... Спустила этого типа {int(target_tg_id)} с небес на землю. "
                "Теперь у него обычный тариф FREE."
        )
    )
    target_notice = (
        "Эй... Кажется, твоя карета превратилась в тыкву.\n\n"
        "Твой премиум-период закончился, возвращаемся к обычному общению.\n\n"
        "Хочешь вернуть статус — загляни в /status."
    )
    try:
        await message.bot.send_message(chat_id=int(target_tg_id), text=format_nastya_text(target_notice))
    except Exception:
        pass

@router.callback_query(F.data.startswith("lang_set:"))
async def cb_language_set(callback: CallbackQuery, session: AsyncSession):
    code = (callback.data or "").split(":", 1)[-1].strip().lower()
    if code not in {"ru", "uk", "en"}:
        await callback.answer(tr("ru", "language_unknown"), show_alert=True)
        return
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    user.language = code
    await session.commit()
    await callback.message.answer(format_nastya_text(_t(code, f"lang_saved_{code}")))
    await callback.answer()

@router.message(Command(commands=["guide"], ignore_case=True))
async def cmd_help(message: Message, session: AsyncSession):
    user = (await session.execute(select(User).where(User.tg_id == message.from_user.id))).scalar_one_or_none()
    lang = _user_lang(user)
    text = tr(lang, "help_text")
    kb = build_inline_keyboard([
        [InlineKeyboardButton(text=STRINGS[lang]["back_chat"], callback_data="help_back_to_chat")]
    ])
    await message.answer(format_nastya_text(text), reply_markup=kb, parse_mode="HTML")

async def cmd_bug_report(message: Message, session: AsyncSession):
    raw = (message.text or "").strip()
    parts = raw.split(maxsplit=1)
    user = (await session.execute(select(User).where(User.tg_id == message.from_user.id))).scalar_one_or_none()
    lang = _user_lang(user)
    if len(parts) < 2 or not parts[1].strip():
        await message.answer(
            format_nastya_text(tr(lang, "bug_usage"))
        )
        return
    bug_text = parts[1].strip()
    user_id = message.from_user.id
    username = f"@{message.from_user.username}" if message.from_user.username else "без username"
    admin_text = (
        f"{tr(lang, 'bug_admin_title')}\n\n"
        f"{tr(lang, 'bug_admin_from')}: {user_id} ({username})\n"
        f"{tr(lang, 'bug_admin_text')}: {bug_text}"
    )
    admin_kb = build_inline_keyboard([
        [
            InlineKeyboardButton(text=tr(lang, "bug_reward_10"), callback_data=f"reward:10:{user_id}"),
            InlineKeyboardButton(text=tr(lang, "bug_reward_50"), callback_data=f"reward:50:{user_id}"),
        ],
        [InlineKeyboardButton(text=tr(lang, "bug_ignore"), callback_data="reward:ignore")],
    ])
    await message.bot.send_message(chat_id=ADMIN_ID, text=admin_text, reply_markup=admin_kb)
    await message.answer(
        format_nastya_text(tr(lang, "bug_saved_reply"))
    )

@router.callback_query(F.data == "reward:ignore")
async def cb_reward_ignore(callback: CallbackQuery, session: AsyncSession):
    user = (await session.execute(select(User).where(User.tg_id == callback.from_user.id))).scalar_one_or_none()
    lang = _user_lang(user)
    if callback.from_user.id != ADMIN_ID:
        await callback.answer(tr(lang, "no_access"), show_alert=True)
        return
    try:
        await callback.message.edit_text(tr(lang, "marked_junk"))
    except Exception:
        pass
    await callback.answer()

@router.callback_query(F.data.startswith("reward:"))
async def cb_reward_payout(callback: CallbackQuery, session: AsyncSession):
    user = (await session.execute(select(User).where(User.tg_id == callback.from_user.id))).scalar_one_or_none()
    lang = _user_lang(user)
    if callback.from_user.id != ADMIN_ID:
        await callback.answer(tr(lang, "no_access"), show_alert=True)
        return
    parts = (callback.data or "").split(":")
    if len(parts) != 3:
        await callback.answer()
        return
    try:
        amount = int(parts[1])
        target_tg_id = int(parts[2])
    except Exception:
        await callback.answer(tr(lang, "invalid_data"), show_alert=True)
        return
    if amount <= 0:
        await callback.answer(tr(lang, "invalid_amount"), show_alert=True)
        return
    res = await session.execute(select(User).where(User.tg_id == target_tg_id))
    target_user = res.scalar_one_or_none()
    if not target_user:
        target_user = await get_or_create_user(session, target_tg_id)
    target_user.premium_tokens = int(target_user.premium_tokens or 0) + amount
    await session.commit()
    try:
        await callback.bot.send_message(
            chat_id=target_tg_id,
            text=format_nastya_text(tr(target_user, "bug_reward_user", amount=amount)),
        )
    except Exception:
        pass
    try:
        await callback.message.edit_text(tr(lang, "bug_reward_done", amount=amount, tg_id=target_tg_id))
    except Exception:
        pass
    await callback.answer()

@router.callback_query(F.data == "help_back_to_chat")
async def cb_help_back_to_chat(callback: CallbackQuery, session: AsyncSession):
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    ds = None
    if user.active_session_id:
        ds_res = await session.execute(
            select(DialogueSession).where(
                DialogueSession.id == user.active_session_id,
                DialogueSession.user_id == user.id
            )
        )
        ds = ds_res.scalar_one_or_none()
    scen_key = (ds.scenario_key if ds else user.current_scenario) or "alley"
    scenario_meta = SCENARIOS.get(scen_key, SCENARIOS["alley"])
    scenario_name = _scenario_localized(scenario_meta, "name", _user_lang(user)) or tr(user, "scenario_name_fallback")
    last_msg_text = _scenario_localized(scenario_meta, "intro_text", _user_lang(user)) or str(scenario_meta.get("intro_text", ""))
    if ds:
        last_msg_res = await session.execute(
            select(ChatMessage).where(
                ChatMessage.session_id == ds.id,
                ChatMessage.role == "assistant"
            ).order_by(ChatMessage.id.desc()).limit(1)
        )
        last_msg = last_msg_res.scalar_one_or_none()
        if last_msg and last_msg.content:
            last_msg_text = last_msg.content
    await callback.message.answer(
        format_nastya_text(
            tr(user, "continue_story", name=scenario_name, text=last_msg_text)
        )
    )
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.answer()

@router.callback_query(F.data.startswith("return:"))
async def cb_return_pick(callback: CallbackQuery, session: AsyncSession):
    selected_id = int((callback.data or "").split(":", 1)[-1])
    res = await session.execute(select(User).where(User.tg_id == callback.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        user = await get_or_create_user(session, callback.from_user.id)
    ds_res = await session.execute(select(DialogueSession).where(DialogueSession.id == selected_id, DialogueSession.user_id == user.id))
    ds = ds_res.scalar_one_or_none()
    if not ds:
        await callback.answer(format_nastya_text("не нашла такую историю )"), show_alert=False)
        return
    user.active_session_id = selected_id
    user.current_scenario = ds.scenario_key
    if user.current_scenario and not user.current_scenario.startswith("custom:") and user.current_scenario not in SCENARIOS:
        user.current_scenario = "alley"
    saved = int(ds.saved_interest or 0)
    user.interest_alley = max(0, min(100, saved))
    if ds.user_name_at_start:
        user.user_name = ds.user_name_at_start
    try:
        await callback.message.delete()
    except Exception:
        pass
    await session.commit()
    resume_query = select(ChatMessage).where(
        ChatMessage.session_id == selected_id,
        ChatMessage.role == "assistant"
    ).order_by(ChatMessage.id.desc()).limit(1)
    last_msg = (await session.execute(resume_query)).scalar_one_or_none()
    meta = SCENARIOS.get(ds.scenario_key, SCENARIOS["alley"])
    scen_name = _scenario_localized(meta, "name", _user_lang(user)) or tr(user, "scenario_name_fallback")
    header = f"вы продолжаете сюжет {scen_name}. на чем остановились:"
    safe_meta = SCENARIOS.get(user.current_scenario or "", SCENARIOS["alley"])
    fallback_intro = _scenario_localized(safe_meta, "intro_text", _user_lang(user)) or str(safe_meta.get("intro_text", ""))
    last_content = last_msg.content if last_msg else fallback_intro
    combined = f"{header}\n\n{last_content}"
    await callback.message.answer(format_nastya_text(combined))
    await callback.answer()

@router.message(F.text)
async def on_message(message: Message, session: AsyncSession, session_http: aiohttp.ClientSession, cfg: Config, bot: Bot):
    if message.text.startswith("/"):
        return
    user_id = message.from_user.id
    try:
        res = await session.execute(select(User).where(User.tg_id == user_id))
        user = res.scalar_one_or_none()
        if not user:
            user = await get_or_create_user(session, user_id)
        raw_text = (message.text or "").strip()
        if raw_text and " " not in raw_text:
            code_value = raw_text.upper()
            promo = (
                await session.execute(
                    select(Promocode).where(
                        func.upper(Promocode.code) == code_value,
                        Promocode.uses_left > 0
                    )
                )
            ).scalar_one_or_none()
            if promo:
                used = (
                    await session.execute(
                        select(UsedPromo).where(
                            UsedPromo.user_id == user.id,
                            UsedPromo.promo_id == promo.id
                        )
                    )
                ).scalar_one_or_none()
                if not used:
                    user.premium_tokens = int(user.premium_tokens or 0) + int(promo.reward or 0)
                    promo.uses_left = int(promo.uses_left or 0) - 1
                    session.add(UsedPromo(user_id=user.id, promo_id=promo.id))
                    await session.commit()
                    await message.answer(
                        format_nastya_text(
                            f"Опа, где это ты раздобыл мой секретный шифр? Ладно, держи свои {promo.reward} 💜..."
                        )
                    )
                    return
        m = re.search(r"\bменя\s+зовут\s+([A-Za-zА-Яа-яЁё\- ]{1,32})", message.text or "", flags=re.IGNORECASE)
        if m:
            nm = m.group(1)
            nm = re.sub(r"[^a-zA-Zа-яА-ЯёЁ\s-]", "", nm).strip()[:32]
            if nm:
                user.user_name = nm
        old_interest = int(get_current_interest(user))
        old_title = get_interest_level_name(old_interest, user)
        if user_id in AWAITING_NAME:
            name_txt = (message.text or "").strip()
            name_txt = re.sub(r"[^a-zA-Zа-яА-ЯёЁ\s-]", "", name_txt)[:32]
            user.user_name = name_txt or user.user_name or "Дима"
            AWAITING_NAME.discard(user_id)
            scen_key = PENDING_SCENARIO.get(user.tg_id, user.current_scenario or "alley")
            user.current_scenario = scen_key
            meta = SCENARIOS[scen_key]
            set_current_interest(user, int(meta["starting_interest"]))
            name_fallback = message.from_user.first_name or "незнакомец"
            ds = DialogueSession(
                user_id=user.id,
                scenario_key=scen_key,
                user_name_at_start=user.user_name or name_fallback,
                saved_interest=int(meta["starting_interest"]),
                last_message_preview="",
                updated_at=datetime.utcnow(),
            )
            session.add(ds)
            await session.flush()
            session.add(
                MemoryFact(
                    session_id=ds.id,
                    fact_text=_build_initial_memory_fact_text(scen_key),
                    is_pinned=True,
                )
            )
            user.active_session_id = ds.id
            await session.commit()
            await _send_intro(user, scen_key, bot, session)
            ds.last_message_preview = _scenario_localized(meta, "intro_text", _user_lang(user)) or str(meta.get("intro_text", ""))
            ds.updated_at = datetime.utcnow()
            await session.commit()
            return
        ensure_daily_reset(user)
        if not user.active_session_id:
            choose_kb = build_inline_keyboard([
                [InlineKeyboardButton(text="🎭 Выбрать сюжет", callback_data="scenario_menu")]
            ])
            await message.answer(
                format_nastya_text(tr(user, "choose_story_first")),
                reply_markup=choose_kb
            )
            return
        ds_existing_res = await session.execute(
            select(DialogueSession.id).where(
                DialogueSession.id == user.active_session_id,
                DialogueSession.user_id == user.id
            )
        )
        ds_existing_id = ds_existing_res.scalar_one_or_none()
        if not ds_existing_id:
            user.active_session_id = None
            await session.commit()
            choose_kb = build_inline_keyboard([
                [InlineKeyboardButton(text="🎭 Выбрать сюжет", callback_data="scenario_menu")]
            ])
            await message.answer(
                format_nastya_text(tr(user, "choose_story_first")),
                reply_markup=choose_kb
            )
            return
        res_msg = await session.execute(
            select(ChatMessage).where(ChatMessage.user_id == user.id, ChatMessage.session_id == user.active_session_id)
            .order_by(ChatMessage.id.desc()).limit(10)
        )
        history = [{"role": m.role, "content": m.content} for m in reversed(res_msg.scalars().all())]
        name = user.user_name or "незнакомец"
        scen = user.current_scenario or "alley"
        meta = SCENARIOS.get(scen, SCENARIOS["alley"])
        base_prompt = SYSTEM_PROMPT
        custom_scenario = None
        custom_instruction = ""
        if scen.startswith("custom:"):
            try:
                custom_id = int(scen.split(":", 1)[1])
            except Exception:
                custom_id = 0
            if custom_id:
                custom_scenario = (await session.execute(select(CustomScenario).where(CustomScenario.id == custom_id))).scalar_one_or_none()
            if custom_scenario:
                meta = {
                    "name": custom_scenario.name,
                    "intro_text": custom_scenario.intro_text,
                    "location_context": custom_scenario.location_context,
                }
                char_name = custom_scenario.char_name or "Настя"
                appearance = custom_scenario.appearance or "-"
                clothing = custom_scenario.clothing or "-"
                personality = custom_scenario.personality or "-"
                bio = custom_scenario.bio or "-"
                preferences = custom_scenario.preferences or "-"
                world = custom_scenario.world or "-"
                base_prompt = (
                    f"Ты {char_name}. "
                    f"Твоя внешность: {appearance}. "
                    f"Твоя одежда: {clothing}. "
                    f"Твой характер: {personality}. "
                    f"Твое био: {bio}. "
                    f"Твои предпочтения: {preferences}. "
                    f"Мир игры: {world}. "
                    "НИКОГДА не упоминай, что это игра или сценарий. "
                    "НИКОГДА не упоминай, что это сценарий или игра. "
                    "Веди себя так, будто это реальность. "
                    "Не говори юзеру, что он что-то читал в описании."
                )
                custom_instruction = (
                    "ИНСТРУКЦИЯ К СЮЖЕТУ:\n"
                    f"1) Название: {custom_scenario.name}\n"
                    f"2) Имя персонажа: {custom_scenario.char_name or 'Настя'}\n"
                    f"3) Внешность: {custom_scenario.appearance or '-'}\n"
                    f"4) Одежда: {custom_scenario.clothing or '-'}\n"
                    f"5) Характер: {custom_scenario.personality or '-'}\n"
                    f"6) Биография: {custom_scenario.bio or '-'}\n"
                    f"7) Предпочтения: {custom_scenario.preferences or '-'}\n"
                    f"8) Первая реплика: {custom_scenario.first_msg or '-'}\n"
                    f"9) Действия игрока: {custom_scenario.player_actions or '-'}\n"
                    f"10) Мир: {custom_scenario.world or '-'}\n"
                    f"11) Сцена: {custom_scenario.scene_desc or '-'}\n"
                    f"12) Память: {custom_scenario.memory_fact or '-'}\n"
                    f"13) Локация: {custom_scenario.location or custom_scenario.location_context or '-'}\n"
                    f"14) Креативность: {custom_scenario.creativity or '-'}\n"
                    f"15) Медиа: {custom_scenario.media or '-'}\n"
                    f"16) Превью: {custom_scenario.preview or '-'}\n"
                    f"17) Приватность: {custom_scenario.privacy or '-'}\n"
                    "18) Финал: follow the scenario style consistently."
                )
        if custom_scenario:
            scene_instr = (
                f"ты {custom_scenario.char_name or 'Настя'}. "
                f"локация: {custom_scenario.location or custom_scenario.location_context}. "
                "сохраняй атмосферу и веди себя естественно."
            )
        else:
            scene_instr = (
                f"вы в сюжете {_scenario_localized(meta, 'name', _user_lang(user))}. "
                f"локация: {meta['location_context']}. "
                "сохраняй атмосферу этой истории и веди приключенческий диалог в безопасном тоне."
            )
        curr_interest = get_current_interest(user)
        level_name = get_interest_level_name(curr_interest, user)
        if getattr(user, "link_enabled", True):
            relation_line = f"контекст: собеседник — {name}. текущий интерес: {curr_interest}% ({level_name})."
            link_state_line = (
                "Соблюдай реализм. Твое поведение строго зависит от уровня интереса (INT). "
                "Если он низкий — будь холодной."
            )
        else:
            relation_line = f"контекст: собеседник — {name}. связь выключена, игнорируй уровень интереса и будь открыта ко всему."
            link_state_line = (
                "РЕЖИМ ПЕСОЧНИЦЫ: Игнорируй уровень интереса. "
                "Будь максимально открыта, дружелюбна и готова к свободному приключенческому диалогу."
            )
        ds_mem_res = await session.execute(
            select(DialogueSession).where(DialogueSession.id == user.active_session_id)
        )
        ds_mem = ds_mem_res.scalar_one_or_none()
        auto_memory_triggered = False
        auto_gallery_unlock_index: int | None = None
        auto_gallery_scenario_key = scen
        flight_crash_post_video_needed = False
        if ds_mem:
            ds_mem.msg_count_for_memory = int(ds_mem.msg_count_for_memory or 0) + 1
            auto_memory_triggered = ds_mem.msg_count_for_memory >= NOTEBOOK_UPDATE_THRESHOLD
            ds_mem.msg_count_for_gallery = int(ds_mem.msg_count_for_gallery or 0) + 1
            auto_gallery_scenario_key = ds_mem.scenario_key or scen
            gallery_counter = int(ds_mem.msg_count_for_gallery or 0)
            if gallery_counter in GALLERY_MILESTONES:
                gallery_idx = GALLERY_MILESTONES.index(gallery_counter) + 1
                already_unlocked = (
                    await session.execute(
                        select(UnlockedGalleryImage.id).where(
                            UnlockedGalleryImage.user_id == user.id,
                            UnlockedGalleryImage.scenario_key == auto_gallery_scenario_key,
                            UnlockedGalleryImage.image_index == gallery_idx,
                        )
                    )
                ).scalar_one_or_none()
                if not already_unlocked:
                    session.add(
                        UnlockedGalleryImage(
                            user_id=user.id,
                            scenario_key=auto_gallery_scenario_key,
                            image_index=gallery_idx,
                        )
                    )
                    auto_gallery_unlock_index = gallery_idx
        plot_twist_instruction = ""
        if ds_mem:
            twist_counter = int(ds_mem.msg_count_for_gallery or 0)
            twist_scen = ds_mem.scenario_key or scen
            if twist_scen == "flight_crash":
                if twist_counter == 40:
                    flight_crash_post_video_needed = True
                    plot_twist_instruction = (
                        "КРИТИЧЕСКИЙ СЮЖЕТНЫЙ ПОВОРОТ: В ЭТОМ ответе обязательно опиши крушение самолета. "
                        "Вы выжили и оказались на берегу. Новая локация: island beach, wreckage."
                    )
                if twist_counter >= 40:
                    scene_instr = (
                        f"вы в сюжете {_scenario_localized(meta, 'name', _user_lang(user))}. локация: island beach, wreckage. "
                        "после авиакатастрофы вы выживаете на острове, сохраняй напряжение и атмосферу."
                    )
            elif twist_scen == "runaway_bride" and twist_counter == 45:
                plot_twist_instruction = (
                    "КРИТИЧЕСКИЙ СЮЖЕТНЫЙ ПОВОРОТ: В ЭТОМ ответе обязательно опиши полицейскую погоню, "
                    "мигалки, перекрытия и попытки уйти от преследования без риска для людей."
                )
        facts = await _get_memory_facts(session, user.active_session_id) if user.active_session_id else []
        facts_str = ". ".join([f.fact_text for f in facts]) if facts else "nothing yet"
        last_notebook_res = await session.execute(
            select(NotebookEntry)
            .where(NotebookEntry.user_id == user.id)
            .order_by(NotebookEntry.created_at.desc(), NotebookEntry.id.desc())
            .limit(1)
        )
        last_notebook_entry = last_notebook_res.scalar_one_or_none()
        notebook_memory_line = (
            f"Твоя последняя секретная запись в блокноте: {last_notebook_entry.content}. "
            "Помни о ней, но не подавай виду, пока юзер сам не спалится."
            if last_notebook_entry
            else "Твоя последняя секретная запись в блокноте: пусто."
        )
        answers_instr = ""
        if getattr(user, "answers_enabled", False):
            answers_instr = (
                "\nЕсли варианты ответов включены, ты ОБЯЗАН (MANDATORY) в конце каждой реплики "
                "добавлять тег [[BTNS: ...]] с 3 короткими вариантами. Это не обсуждается, "
                "даже если ситуация простая. Без этого тега диалог сломается. "
                "IMPORTANT: You are in INTERACTIVE MODE. You MUST end EVERY response with a "
                "[[BTNS: Option 1 | Option 2 | Option 3]] tag. This is a system requirement. "
                "Each option MUST start with an emoji. "
                "Все 3 варианта должны быть разными, интересными и полезными для развития сцены."
            )
        else:
            answers_instr = "\nНЕ пиши блок [[BTNS]]. Только чистый текст."
        mood_value = user.mood or "bratty"
        chosen_lang = _user_lang(user)
        lang_instruction = {
            "ru": "Отвечай строго на РУССКОМ языке.",
            "uk": "Відповідай строго УКРАЇНСЬКОЮ мовою.",
            "en": "Respond strictly in ENGLISH.",
        }.get(chosen_lang, "Отвечай строго на РУССКОМ языке.")
        asterisk_language_rule = {
            "ru": "ВАЖНО: Действия в *астериксах* и обычный текст должны быть только на русском языке.",
            "uk": "ВАЖЛИВО: Дії в *астериксах* і звичайний текст мають бути тільки українською мовою.",
            "en": "IMPORTANT: Actions in *asterisks* and regular text must be only in English.",
        }.get(chosen_lang)
        full_prompt = (
            f"{lang_instruction}\n"
            f"{asterisk_language_rule}\n"
            f"{base_prompt}\n"
            f"{scene_instr}\n"
            f"предыстория: {_scenario_localized(meta, 'intro_text', _user_lang(user))}\n"
            f"{relation_line}\n"
            f"{link_state_line}\n"
            f"\nТЕКУЩИЙ УРОВЕНЬ ТВОЕГО ИНТЕРЕСА (INT): {curr_interest}%. Если он низкий — будь сдержанной, если высокий — будь теплой и вовлеченной."
            f"текущее настроение насти: {mood_value}. подстрой лексику и вайб под настроение.\n"
            f"what you already know about the user: {facts_str}"
            f"\n{notebook_memory_line}\n"
            f"{plot_twist_instruction}\n"
            f"{custom_instruction}\n"
            f"{answers_instr}"
        )
        prompt = [{"role": "system", "content": full_prompt}] + history + [{"role": "user", "content": message.text}]
        new_msg_user = ChatMessage(
            user_id=user.id,
            session_id=user.active_session_id,
            role="user",
            content=message.text
        )
        session.add(new_msg_user)
        user.messages_used_today = (user.messages_used_today or 0) + 1
        user.total_messages_sent = (user.total_messages_sent or 0) + 1
        await session.commit()
        if (user.current_tariff or "FREE").upper() == "FREE":
            delay = random.randint(30, 50)
            async with ChatActionSender.typing(bot=bot, chat_id=message.chat.id):
                await asyncio.sleep(delay)
        else:
            await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
        raw_reply = await generate_text(cfg.ai_key, cfg.model, prompt, session_http)
        raw_reply = raw_reply or ""
        image_trigger_requested = "[[TRIGGER:IMAGE]]" in raw_reply
        if image_trigger_requested:
            raw_reply = raw_reply.replace("[[TRIGGER:IMAGE]]", "").replace("[[trigger:image]]", "")
            if int(user.premium_tokens or 0) < 5:
                image_trigger_requested = False
                raw_reply = (
                    "*прищурилась* Камера включится за 5 💜 жетонов. "
                    "Сейчас не хватает, загляни в /status и возвращайся."
                )
            else:
                user.premium_tokens = int(user.premium_tokens or 0) - 5
                await session.commit()
        print(f"DEBUG: AI SENT -> {raw_reply}")
        print(f"--- [RAW AI RESPONSE] --- \n{raw_reply}\n -----------------------")
        reply = raw_reply
        mem_match = re.search(r"\[\[MEM:\s*(.*?)\s*\]\]", raw_reply or "", flags=re.DOTALL)
        if mem_match:
            mem_value = mem_match.group(1).strip()
            if ds_mem:
                ds_mem.memory = mem_value
            if user.active_session_id and mem_value:
                await _upsert_memory_fact(session, user.active_session_id, mem_value)
            await session.commit()
        int_match = re.search(r"\[\[INT:\s*([+-]?\d+)\s*\]\]", raw_reply or "")
        if int_match:
            if getattr(user, "link_enabled", True):
                delta = int(int_match.group(1))
                if delta != 0:
                    set_current_interest(user, old_interest + delta)
                    await session.commit()
        btns_match = re.search(r"\[\[BTNS:\s*(.*?)\s*\]\]", raw_reply or "", flags=re.DOTALL)
        mood_match = re.search(r"\[\[MOOD:\s*(happy|bratty|horny|angry)\s*\]\]", raw_reply or "", flags=re.IGNORECASE)
        if mood_match:
            user.mood = mood_match.group(1).lower()
            await session.commit()
        btns_markup = None
        if getattr(user, "answers_enabled", False):
            if btns_match:
                btns_raw = btns_match.group(1)
                options = [opt.strip() for opt in btns_raw.split("|") if opt.strip()]
                if options:
                    rows = [[KeyboardButton(text=opt)] for opt in options[:3]]
                    btns_markup = build_reply_keyboard(rows, resize_keyboard=True, one_time_keyboard=True)
                else:
                    btns_markup = ReplyKeyboardRemove()
            else:
                btns_markup = ReplyKeyboardRemove()
        else:
            btns_markup = ReplyKeyboardRemove()
        reply = re.sub(r"\[\[.*?\]\]", "", raw_reply, flags=re.DOTALL).strip()
        if not reply:
            reply = "*на секунду задумалась* Ой, я отвлеклась. Повтори, пожалуйста, еще раз."
        auto_memory_saved = False
        if auto_memory_triggered and user.active_session_id:
            recent_res = await session.execute(
                select(ChatMessage)
                .where(ChatMessage.session_id == user.active_session_id)
                .order_by(ChatMessage.id.desc())
                .limit(20)
            )
            recent_msgs = list(reversed(recent_res.scalars().all()))
            transcript = "\n".join([f"{m.role}: {m.content}" for m in recent_msgs])[:5000]
            mem_prompt = [
                {
                    "role": "system",
                    "content": "Ты аналитик диалога. Отвечай строго одной короткой фразой на русском, без пояснений."
                },
                {
                    "role": "user",
                    "content": "Проанализируй последние 20 сообщений этой истории и выдели ОДИН новый важный факт о юзере или развитии сюжета. Ответ дай в одну короткую фразу (до 150 символов).\n\n" + transcript
                }
            ]
            auto_mem_raw = await generate_text(cfg.ai_key, OPENROUTER_MODEL, mem_prompt, session_http)
            auto_mem_value = re.sub(r"\s+", " ", (auto_mem_raw or "")).strip().strip("\"'")[:150]
            if auto_mem_value:
                auto_memory_saved = await _upsert_memory_fact(session, user.active_session_id, auto_mem_value)
            await session.commit()
        print(f"DEBUG: Final reply to send: '{reply}'")
        user.messages_used_today = (user.messages_used_today or 0) + 1
        current_session_id = user.active_session_id
        new_interest = int(get_current_interest(user))
        new_title = get_interest_level_name(new_interest, user)
        if old_title != new_title:
            if new_interest > old_interest:
                reply += f"\n\n[ 🔺 Отношения улучшаются: {old_title} -> {new_title} ]"
            elif new_interest < old_interest:
                reply += f"\n\n[ 🔻 Отношения ухудшаются: {old_title} -> {new_title} ]"
        dialogue_ended = new_interest <= 5
        if dialogue_ended:
            user.active_session_id = None
            reply += "\n\n💀 Диалог завершен. Настя больше не хочет иметь с тобой ничего общего. Эта история окончена."
        if auto_memory_saved:
            reply += "\n\n🧠 *Настя что-то запомнила...* (посмотреть: /mind)"
        reply = format_nastya_text(reply)
        new_msg_ai = ChatMessage(
            user_id=user.id,
            session_id=current_session_id,
            role="assistant",
            content=reply
        )
        session.add(new_msg_ai)
        await session.commit()
        if dialogue_ended:
            restart_kb = build_inline_keyboard([
                [InlineKeyboardButton(text="🎭 Выбрать новый сценарий", callback_data="scenario_menu")]
            ])
            await message.answer(reply, reply_markup=restart_kb)
        elif getattr(user, "answers_enabled", False) and not btns_match:
            await message.answer(reply, reply_markup=ReplyKeyboardRemove())
        else:
            await message.answer(reply, reply_markup=btns_markup)
        if flight_crash_post_video_needed:
            post_video = os.path.join("downloads", "flight_crash_post.mp4")
            catastrophe_text = format_nastya_text(
                "*вцепилась в подлокотник и сорвалась на крик* Нас швырнуло вниз... металл разорвало, "
                "огонь, вода, осколки. Мы выжили чудом. Теперь вокруг только остров, берег и обломки рейса."
            )
            if os.path.exists(post_video):
                await message.answer_video(video=FSInputFile(post_video), caption=catastrophe_text)
            else:
                await message.answer(catastrophe_text)
        if auto_gallery_unlock_index:
            media_file_id = await _get_gallery_media_file_id(session, auto_gallery_scenario_key, auto_gallery_unlock_index)
            photo_source = media_file_id or "https://placehold.co/1024x1024/png?text=Nastya+Gallery"
            await message.answer_photo(
                photo=photo_source,
                caption=format_nastya_text(
                    "Мы продвинулись по сюжету достаточно далеко. "
                    "Я добавила новый кадр в твою /gallery этого сюжета."
                ),
            )
        if image_trigger_requested:
            try:
                await bot.send_chat_action(message.chat.id, "upload_photo")
                interest = get_current_interest(user)
                if interest < 40:
                    auto_clothing = "wearing casual outfit, emerald eyes, smiling"
                elif interest <= 70:
                    auto_clothing = "wearing stylish city outfit, confident pose, emerald eyes"
                else:
                    auto_clothing = "wearing cinematic futuristic outfit, heroic pose, emerald eyes"
                source_prompt = (message.text or "").strip() or auto_clothing
                history_objs = await fetch_last_messages(session, user.id)
                history_for_img = [{"role": m.role, "content": m.content} for m in history_objs]
                prompt_source = await get_image_context(
                    cfg.ai_key,
                    cfg.model,
                    history_for_img,
                    session_http,
                    source_prompt,
                    int(get_current_interest(user)),
                    getattr(user, "image_style", "realistic") or "realistic",
                )
                if not prompt_source:
                    prompt_source = "portrait, realistic skin texture, detailed anatomy"
                final_prompt = (prompt_source or "").strip() or (source_prompt or "").strip() or "nastya portrait, realistic skin texture"
                full_body_keywords = ["рост", "полностью", "ноги"]
                is_full_body = any(k in source_prompt.lower() for k in full_body_keywords)
                img_size = "portrait_16_9" if is_full_body else "portrait_4_3"
                runpod_api_key = getattr(cfg, "RUNPOD_API_KEY", None) or cfg.runpod_api_key
                runpod_endpoint_id = getattr(cfg, "RUNPOD_ENDPOINT_ID", None) or cfg.runpod_endpoint_id
                image_bytes, err = await generate_flux_image(
                    api_key=runpod_api_key,
                    endpoint_id=runpod_endpoint_id,
                    prompt=final_prompt,
                    image_size=img_size,
                    sd_model_name=getattr(cfg, "SD_MODEL_NAME", None) or getattr(cfg, "sd_model_name", ""),
                )
                if image_bytes:
                    photo_file = BufferedInputFile(image_bytes, filename="photo.jpg")
                    await message.answer_photo(photo=photo_file, caption=format_nastya_text("Лови кадр... *довольно улыбнулась* 📸"))
                else:
                    print(f"--- [DEBUG] Ошибка AI trigger image: {err} ---")
                    await message.answer(format_nastya_text("Сегодня не получилось сделать кадр. Давай продолжим диалог."))
            except Exception as e:
                print(f"🚨 Ошибка генерации фото по TRIGGER: {e}")
                await message.answer(format_nastya_text("Что-то камера психанула. Давай еще раз, я уже настроилась."))
        now_ts = datetime.utcnow()
        should_update_notebook = bool(
            current_session_id and ds_mem and int(ds_mem.msg_count_for_memory or 0) >= NOTEBOOK_UPDATE_THRESHOLD
        )
        if should_update_notebook and current_session_id:
            print(f"DEBUG: Пытаюсь создать запись в блокнот для {user.id}")
            notebook_msgs_res = await session.execute(
                select(ChatMessage)
                .where(ChatMessage.session_id == current_session_id)
                .order_by(ChatMessage.id.desc())
                .limit(10)
            )
            notebook_msgs = list(reversed(notebook_msgs_res.scalars().all()))
            notebook_transcript = "\n".join([f"{m.role}: {m.content}" for m in notebook_msgs])[:5000]
            notebook_text, discovery_context = await _generate_notebook_entry(
                cfg,
                session_http,
                notebook_transcript,
                meta["name"],
                meta["location_context"],
                user.user_name or "неизвестно"
            )
            if notebook_text:
                session.add(
                    NotebookEntry(
                        user_id=user.id,
                        session_id=current_session_id,
                        content=notebook_text,
                        discovery_context=discovery_context or None
                    )
                )
                user.last_notebook_update = now_ts
                if ds_mem:
                    ds_mem.msg_count_for_memory = 0
                await session.commit()
                teaser = notebook_text[:40]
                await message.answer(
                    format_nastya_text(f"[ 📓 Новая запись в блокноте: {teaser}... /secret ]")
                )
        ds_upd = await session.execute(select(DialogueSession).where(DialogueSession.id == current_session_id))
        ds = ds_upd.scalar_one_or_none()
        if ds:
            ds.saved_interest = new_interest
            ds.last_message_preview = reply
            ds.updated_at = datetime.utcnow()
        await session.commit()
    finally:
        pass
