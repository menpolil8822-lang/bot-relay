import logging
from aiogram import Router, F
from aiogram.types import Message
from aiogram.filters import CommandStart, Command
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
from keyboards.admin import get_admin_keyboard, get_user_main_keyboard, is_admin_user
from middlewares.admin_check import AdminCheckMiddleware

router = Router()
router.message.middleware(AdminCheckMiddleware())
logger = logging.getLogger(__name__)


class UserState(StatesGroup):
    waiting_message = State()
    broadcast_waiting = State()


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
    is_admin = is_admin_user(message.from_user.id)
    if is_admin:
        await message.answer(
            "👋 <b>Панель администратора</b>\n\n"
            "Выберите действие:",
            reply_markup=get_user_main_keyboard(is_admin=True),
            parse_mode="HTML",
        )
    else:
        await message.answer(
            "👋 <b>Добро пожаловать!</b>\n\n"
            "Нажмите кнопку <b>💬 Связь с админом</b> ниже, чтобы написать сообщение.",
            reply_markup=get_user_main_keyboard(is_admin=False),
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


# Admin panel handlers
@router.message(F.text == "📊 Статистика", F.chat.type == "private")
async def admin_stats(message: Message, session: AsyncSession):
    if not is_admin_user(message.from_user.id):
        return
    from db.crud import get_stats
    stats = await get_stats(session)
    await message.answer(
        f"📊 <b>Статистика</b>\n\n"
        f"👥 Всего пользователей: <b>{stats['total_users']}</b>\n"
        f"🚫 Заблокировано: <b>{stats['blocked_users']}</b>\n"
        f"📨 Сообщений всего: <b>{stats['total_messages']}</b>\n"
        f"📨 За 24 часа: <b>{stats['messages_24h']}</b>",
        parse_mode="HTML",
    )


@router.message(F.text == "👥 Пользователи", F.chat.type == "private")
async def admin_users(message: Message, session: AsyncSession):
    if not is_admin_user(message.from_user.id):
        return
    from sqlalchemy import select, func
    from db.models import User
    result = await session.execute(
        select(User.id, User.username, User.first_name, User.is_blocked, User.created_at)
        .order_by(User.created_at.desc())
        .limit(20)
    )
    users = result.all()
    if not users:
        await message.answer("Пользователей нет.", parse_mode="HTML")
        return
    text = "👥 <b>Последние 20 пользователей:</b>\n\n"
    for u in users:
        status = "🚫" if u.is_blocked else "✅"
        name = u.first_name or ""
        username = f"@{u.username}" if u.username else "—"
        text += f"{status} <code>{u.id}</code> | {name} | {username}\n"
    await message.answer(text, parse_mode="HTML")


@router.message(F.text == "📋 Логи", F.chat.type == "private")
async def admin_logs(message: Message, session: AsyncSession):
    if not is_admin_user(message.from_user.id):
        return
    from db.crud import get_admin_logs
    logs = await get_admin_logs(session, limit=15)
    if not logs:
        await message.answer("Логов пока нет.", parse_mode="HTML")
        return
    text = "📋 <b>Последние 15 действий админов:</b>\n\n"
    for log in logs:
        target = f" → <code>{log.target_user_id}</code>" if log.target_user_id else ""
        text += f"🕐 {log.created_at.strftime('%d.%m %H:%M')} | {log.action}{target}\n"
        if log.details:
            text += f"   {log.details}\n"
    await message.answer(text, parse_mode="HTML")


@router.message(F.text == "📢 Рассылка", F.chat.type == "private")
async def admin_broadcast_prompt(message: Message, state: FSMContext):
    if not is_admin_user(message.from_user.id):
        return
    await state.set_state(UserState.broadcast_waiting)
    await message.answer(
        "📢 <b>Рассылка</b>\n\n"
        "Отправьте сообщение (текст, фото, видео, документ), которое получит каждый пользователь.\n"
        "Для отмены напишите /cancel",
        parse_mode="HTML",
    )


@router.message(Command("cancel"), F.chat.type == "private")
async def cmd_cancel(message: Message, state: FSMContext):
    current_state = await state.get_state()
    if current_state == UserState.broadcast_waiting:
        await state.clear()
        await message.answer("❌ Рассылка отменена", parse_mode="HTML")
    elif current_state == UserState.waiting_message:
        await state.clear()
        await message.answer(
            "❌ Режим связи с админом отменен.",
            reply_markup=get_user_main_keyboard(is_admin=is_admin_user(message.from_user.id)),
            parse_mode="HTML",
        )


@router.message(UserState.broadcast_waiting, F.chat.type == "private")
async def admin_broadcast_process(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
    bot,
    config,
):
    if not is_admin_user(message.from_user.id):
        return

    from db.crud import get_all_unblocked_users
    import asyncio

    users = await get_all_unblocked_users(session)
    content_type = get_content_type(message)
    file_id = get_file_id(message)
    text = get_message_text(message)

    sent = 0
    failed = 0

    for user_id in users:
        try:
            if content_type == "text":
                await bot.send_message(user_id, f"📢 <b>Рассылка от администрации:</b>\n\n{text}", parse_mode="HTML")
            elif content_type == "photo":
                await bot.send_photo(user_id, file_id, caption=f"📢 <b>Рассылка от администрации:</b>\n\n{text}", parse_mode="HTML")
            elif content_type == "video":
                await bot.send_video(user_id, file_id, caption=f"📢 <b>Рассылка от администрации:</b>\n\n{text}", parse_mode="HTML")
            elif content_type == "document":
                await bot.send_document(user_id, file_id, caption=f"📢 <b>Рассылка от администрации:</b>\n\n{text}", parse_mode="HTML")
            elif content_type == "audio":
                await bot.send_audio(user_id, file_id, caption=f"📢 <b>Рассылка от администрации:</b>\n\n{text}", parse_mode="HTML")
            elif content_type == "voice":
                await bot.send_voice(user_id, file_id, caption=f"📢 <b>Рассылка от администрации:</b>\n\n{text}", parse_mode="HTML")
            elif content_type == "animation":
                await bot.send_animation(user_id, file_id, caption=f"📢 <b>Рассылка от администрации:</b>\n\n{text}", parse_mode="HTML")
            else:
                await bot.copy_message(user_id, message.chat.id, message.message_id)
            sent += 1
        except Exception as e:
            failed += 1
            logger.error(f"Broadcast failed for user {user_id}: {e}")
        await asyncio.sleep(config.BROADCAST_DELAY)

    await state.clear()
    await message.answer(
        f"📢 <b>Рассылка завершена</b>\n\n"
        f"✅ Успешно: <b>{sent}</b>\n"
        f"❌ Ошибок: <b>{failed}</b>",
        parse_mode="HTML",
    )
    from db.crud import log_admin_action
    await log_admin_action(session, message.from_user.id, "broadcast", details=f"sent={sent}, failed={failed}")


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
