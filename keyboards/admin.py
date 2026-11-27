from aiogram.types import (
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    ReplyKeyboardMarkup,
    KeyboardButton,
)


def get_user_main_keyboard() -> ReplyKeyboardMarkup:
    """Main keyboard for user with 'Связь с админом' button."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="💬 Связь с админом")],
        ],
        resize_keyboard=True,
        is_persistent=True,
    )


def get_cancel_reply_keyboard() -> InlineKeyboardMarkup:
    """Inline keyboard to cancel reply mode."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_reply")],
        ]
    )


def get_admin_keyboard(db_message_id: int, user_id: int) -> InlineKeyboardMarkup:
    """Inline keyboard for admin message card using database Message.id."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✉️ Ответить", callback_data=f"reply:{db_message_id}"
                ),
                InlineKeyboardButton(
                    text="🚫 Заблокировать", callback_data=f"block:{user_id}"
                ),
            ],
            [
                InlineKeyboardButton(
                    text="🗑 Спам", callback_data=f"spam:{user_id}"
                ),
            ],
        ]
    )


def get_unblock_keyboard(user_id: int) -> InlineKeyboardMarkup:
    """Inline keyboard to unblock user."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Разблокировать", callback_data=f"unblock:{user_id}"
                ),
            ],
        ]
    )