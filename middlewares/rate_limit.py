import time
from collections import defaultdict
from typing import Callable, Dict, Awaitable, Any

from aiogram import BaseMiddleware
from aiogram.types import Message, TelegramObject

from config import settings


class RateLimitMiddleware(BaseMiddleware):
    def __init__(self):
        self.user_messages: Dict[int, list[float]] = defaultdict(list)

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        if not isinstance(event, Message):
            return await handler(event, data)

        user_id = event.from_user.id
        if user_id in settings.ADMIN_IDS:
            return await handler(event, data)

        now = time.time()
        window_start = now - settings.RATE_LIMIT_WINDOW

        self.user_messages[user_id] = [
            ts for ts in self.user_messages[user_id] if ts > window_start
        ]

        if len(self.user_messages[user_id]) >= settings.RATE_LIMIT_MESSAGES:
            await event.answer(
                f"⚠️ Слишком много сообщений. Подождите {settings.RATE_LIMIT_WINDOW} секунд."
            )
            return

        self.user_messages[user_id].append(now)
        return await handler(event, data)