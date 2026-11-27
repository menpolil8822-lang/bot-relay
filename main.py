import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from config import settings
from logging_config import setup_logging
from db.database import init_db, get_session
from middlewares import RateLimitMiddleware, ErrorHandlerMiddleware, DBSessionMiddleware
from handlers import user_router, admin_router, callbacks_router

setup_logging()
logger = logging.getLogger(__name__)


async def get_db_session():
    async for session in get_session():
        yield session


async def main():
    if not settings.BOT_TOKEN:
        logger.error("BOT_TOKEN not set in .env")
        return

    await init_db()
    logger.info("Database initialized")

    bot = Bot(
        token=settings.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )

    dp = Dispatcher(storage=MemoryStorage())

    dp.message.middleware(DBSessionMiddleware())
    dp.callback_query.middleware(DBSessionMiddleware())
    dp.message.middleware(ErrorHandlerMiddleware())
    dp.callback_query.middleware(ErrorHandlerMiddleware())
    dp.message.middleware(RateLimitMiddleware())

    dp.include_router(callbacks_router)
    dp.include_router(admin_router)
    dp.include_router(user_router)

    dp["config"] = settings

    logger.info("Bot starting...")
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()
        logger.info("Bot stopped")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")