import logging
from aiogram import Router, F
from aiogram.types import Message
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy.ext.asyncio import AsyncSession

from db.crud import (
    get_or_create_user,
    is_user_blocked,
    create_message,
)
from utils.helpers import (
    format_message_card,
    get_content_type,
    get_file_id,
    get_message_text,
)
from keyboards.admin import get_admin_keyboard, get_user_main_keyboard
from middlewares.admin_check import AdminCheckMiddleware

router = Router()
router.message.middleware(AdminCheckMiddleware())
logger = logging.getLogger(__name__)


class UserState(StatesGroup):
    waiting_message = State()


@router.message(CommandStart(), F.chat.type == "private")
async def cmd_start(message: Message, session: AsyncSession, state: FSMContext):
    await get_or_create_user(
        session,
        message.from_user.id,
        message.from_user.username,
        message.from_user.first_name,
        message.from_user.last_name,
    )
    await state.clear()
    await message.answer(
        "👋 <b>Добро пожаловать!</b>\n\n"
        "Нажмите кнопку <b>💬 Связь с админом</b> ниже, чтобы написать сообщение.",
        reply_markup=get_user_main_keyboard(),
        parse_mode="HTML",
    )


@router.message(F.text == "💬 Связь с админом", F.chat.type == "private")
async def process_contact_admin(message: Message, session: AsyncSession, state: FSMContext):
    # Ensure user exists in DB
    await get_or_create_user(
        session,
        message.from_user.id,
        message.from_user.username,
        message.from_user.first_name,
        message.from_user.last_name,
    )

    if await is_user_blocked(session, message.from_user.id):
        await message.answer("🚫 <b>Вы заблокированы администратором</b>\nСвязаться с поддержкой больше нельзя.")
        return
    await state.set_state(UserState.waiting_message)
    await message.answer(
        "📝 <b>Режим связи включен</b>\n\n"
        "Отправьте ваше сообщение (текст, фото или любой файл), и админ скоро вам ответит.",
        parse_mode="HTML",
    )


async def send_to_admin(
    bot,
    admin_id: int,
    message: Message,
    user,
    content_type: str,
    file_id: str | None,
    text: str | None,
) -> Message | None:
    card_text = format_message_card(user, content_type, text)
    try:
        if content_type == "text":
            return await bot.send_message(admin_id, card_text, parse_mode="HTML")
        elif content_type == "photo":
            return await bot.send_photo(admin_id, file_id, caption=card_text, parse_mode="HTML")
        elif content_type == "video":
            return await bot.send_video(admin_id, file_id, caption=card_text, parse_mode="HTML")
        elif content_type == "document":
            return await bot.send_document(admin_id, file_id, caption=card_text, parse_mode="HTML")
        elif content_type == "audio":
            return await bot.send_audio(admin_id, file_id, caption=card_text, parse_mode="HTML")
        elif content_type == "voice":
            return await bot.send_voice(admin_id, file_id, caption=card_text, parse_mode="HTML")
        elif content_type == "sticker":
            sent = await bot.send_sticker(admin_id, file_id)
            await bot.send_message(admin_id, card_text, parse_mode="HTML")
            return sent
        elif content_type == "animation":
            return await bot.send_animation(admin_id, file_id, caption=card_text, parse_mode="HTML")
        elif content_type == "video_note":
            sent = await bot.send_video_note(admin_id, file_id)
            await bot.send_message(admin_id, card_text, parse_mode="HTML")
            return sent
        elif content_type == "contact":
            sent = await bot.send_contact(
                admin_id,
                message.contact.phone_number,
                message.contact.first_name,
                message.contact.last_name or "",
            )
            await bot.send_message(admin_id, card_text, parse_mode="HTML")
            return sent
        elif content_type == "location":
            sent = await bot.send_location(
                admin_id,
                message.location.latitude,
                message.location.longitude,
            )
            await bot.send_message(admin_id, card_text, parse_mode="HTML")
            return sent
        return None
    except Exception as e:
        logger.error(f"Failed to forward message to admin {admin_id}: {e}")
        return None


@router.message(F.chat.type == "private")
async def handle_all_messages(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
    bot,
    config,
):
    if message.text == "💬 Связь с админом":
        await process_contact_admin(message, session, state)
        return

    # Ensure user exists in DB
    await get_or_create_user(
        session,
        message.from_user.id,
        message.from_user.username,
        message.from_user.first_name,
        message.from_user.last_name,
    )

    # ✅ Проверка блокировки ПЕРЕД state- проверкой (сработает всегда)
    if await is_user_blocked(session, message.from_user.id):
        logger.info(f"Blocked user {message.from_user.id} tried to send message")
        await state.clear()
        # ВАЖНО: не даем пользователю писать дальше, просто игнорируем или уведомляем
        await message.answer(
            "🚫 <b>Вы заблокированы администратором</b>\nСвязаться с поддержкой больше нельзя.",
            parse_mode="HTML"
        )
        return

    current_state = await state.get_state()
    if current_state != UserState.waiting_message:
        await message.answer(
            "Нажмите кнопку <b>💬 Связь с админом</b>, чтобы отправить сообщение.",
            reply_markup=get_user_main_keyboard(),
            parse_mode="HTML",
        )
        return

    content_type = get_content_type(message)
    file_id = get_file_id(message)
    text = get_message_text(message)

    admin_ids = config.ADMIN_IDS
    sent_cards: list[tuple[int, Message]] = []

    for admin_id in admin_ids:
        sent = await send_to_admin(
            bot, admin_id, message, message.from_user, content_type, file_id, text
        )
        if sent:
            sent_cards.append((admin_id, sent))
            logger.info(f"Message from user {message.from_user.id} forwarded to admin {admin_id}")

    if not sent_cards:
        await message.answer("❌ Ошибка при отправке сообщения. Попробуйте позже.")
        return

    # Single DB row per user message; callback data uses its primary key
    first_admin_id, first_sent = sent_cards[0]
    db_msg = await create_message(
        session,
        message.from_user.id,
        first_sent.message_id,
        content_type,
        file_id,
        text,
    )
    await session.commit()

    for admin_id, sent in sent_cards:
        try:
            await bot.edit_message_reply_markup(
                chat_id=admin_id,
                message_id=sent.message_id,
                reply_markup=get_admin_keyboard(sent.message_id, message.from_user.id),
            )
        except Exception as e:
            logger.error(f"Failed to edit reply markup for admin {admin_id}: {e}")

    await message.answer("✅ <b>Сообщение доставлено!</b>\nОжидайте ответа администратора.", parse_mode="HTML")
    await state.clear()
