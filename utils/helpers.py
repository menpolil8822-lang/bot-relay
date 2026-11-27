import html
from typing import Optional

from aiogram.types import Message, User as TelegramUser


def escape_html(text: str) -> str:
    return html.escape(text or "")


def format_user_card(user: TelegramUser) -> str:
    parts = [f"<b>ID:</b> <code>{user.id}</code>"]
    if user.username:
        parts.append(f"<b>Username:</b> @{escape_html(user.username)}")
    name = f"{user.first_name or ''} {user.last_name or ''}".strip()
    if name:
        parts.append(f"<b>Имя:</b> {escape_html(name)}")
    return "\n".join(parts)


def format_message_card(
    user: TelegramUser, content_type: str, text: Optional[str] = None
) -> str:
    header = "📨 <b>Новое сообщение</b>\n"
    user_info = format_user_card(user)
    type_label = {
        "text": "📝 Текст",
        "photo": "🖼 Фото",
        "video": "🎥 Видео",
        "document": "📄 Документ",
        "audio": "🎵 Аудио",
        "voice": "🎤 Голосовое",
        "sticker": "🎭 Стикер",
        "animation": "🎞 GIF",
        "video_note": "📹 Видео-кружок",
        "contact": "👤 Контакт",
        "location": "📍 Локация",
    }.get(content_type, content_type)

    parts = [header, user_info, f"<b>Тип:</b> {type_label}"]
    if text:
        parts.append(f"<b>Текст/Подпись:</b> {escape_html(text)}")
    return "\n".join(parts)


def get_content_type(message: Message) -> str:
    if message.text:
        return "text"
    elif message.photo:
        return "photo"
    elif message.video:
        return "video"
    elif message.document:
        return "document"
    elif message.audio:
        return "audio"
    elif message.voice:
        return "voice"
    elif message.sticker:
        return "sticker"
    elif message.animation:
        return "animation"
    elif message.video_note:
        return "video_note"
    elif message.contact:
        return "contact"
    elif message.location:
        return "location"
    return "unknown"


def get_file_id(message: Message) -> Optional[str]:
    if message.photo:
        return message.photo[-1].file_id
    elif message.video:
        return message.video.file_id
    elif message.document:
        return message.document.file_id
    elif message.audio:
        return message.audio.file_id
    elif message.voice:
        return message.voice.file_id
    elif message.sticker:
        return message.sticker.file_id
    elif message.animation:
        return message.animation.file_id
    elif message.video_note:
        return message.video_note.file_id
    return None


def get_message_text(message: Message) -> Optional[str]:
    return message.text or message.caption