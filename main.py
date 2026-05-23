import asyncio
import logging
import aiohttp
from pathlib import Path
from aiogram import Bot, Dispatcher
from aiogram.types import BotCommand
from config import load_config
from bot.legacy.database import init_db, async_session
from bot.handlers.admin import router as admin_router
from bot.handlers.chat import router as chat_router
from bot.handlers.economy import router as economy_router
from bot.handlers.roles import router as roles_router
from bot.handlers.start import router as start_router
from bot.legacy.utils import DbSessionMiddleware, LockMiddleware

async def main():
    # Налаштування логування
    log_path = Path(__file__).resolve().parent / "bot.log"
    logging.basicConfig(
        filename=str(log_path),
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        encoding="utf-8"
    )
    
    cfg = load_config()
    
    # 1. Створюємо таблиці в Neon (якщо їх немає)
    await init_db()
    
    # 2. Ініціалізація бота
    bot = Bot(token=cfg.bot_token)
    await bot.set_my_commands([
        BotCommand(command="start", description="Запуск Aura AI"),
        BotCommand(command="guide", description="Справка по командам"),
        BotCommand(command="status", description="Статус и ресурсы"),
        BotCommand(command="roles", description="Выбор сценария"),
        BotCommand(command="chats", description="Сохраненные диалоги"),
        BotCommand(command="snap", description="Создать кадр сцены"),
        BotCommand(command="treat", description="Подарок для Aura AI"),
        BotCommand(command="mind", description="Память текущего диалога"),
        BotCommand(command="secret", description="Полевой журнал"),
        BotCommand(command="language", description="Сменить язык"),
    ])
    dp = Dispatcher()
    
    # 3. Підключаємо Middleware для бази даних
    # Тепер кожна функція в handlers.py зможе отримувати аргумент 'session'
    dp.message.middleware(LockMiddleware(async_session))
    dp.callback_query.middleware(LockMiddleware(async_session))
    dp.message.middleware(DbSessionMiddleware(async_session))
    dp.callback_query.middleware(DbSessionMiddleware(async_session))
    
    # 4. Підключаємо модульні роутери. Частина логіки тимчасово реєструється через старі функції.
    dp.include_router(start_router)
    dp.include_router(roles_router)
    dp.include_router(economy_router)
    dp.include_router(admin_router)
    dp.include_router(chat_router)

    # 5. Відкриваємо одну HTTP сесію для всього бота (економить ресурси)
    async with aiohttp.ClientSession() as session_http:
        print("--- [VERSION 2.0: OPENAI LIB ACTIVE] ---")
        
        # Запускаємо прослуховування Телеграму
        # Передаємо session_http та cfg, щоб вони були доступні в хендлерах
        await dp.start_polling(bot, session_http=session_http, cfg=cfg)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Бот зупинений користувачем")
