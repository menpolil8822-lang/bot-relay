import logging
from typing import Callable, Dict, Awaitable, Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message, CallbackQuery

logger = logging.getLogger(__name__)


class ErrorHandlerMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        try:
            return await handler(event, data)
        except Exception as e:
            logger.exception("Unhandled error in handler")
            if isinstance(event, Message):
                await event.answer("⚠️ Произошла ошибка. Попробуйте позже.")
            elif isinstance(event, CallbackQuery):
                await event.answer("⚠️ Произошла ошибка.", show_alert=True)