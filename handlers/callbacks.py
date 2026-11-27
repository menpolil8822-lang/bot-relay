import logging
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy.ext.asyncio import AsyncSession

from db.crud import (
    get_message_by_admin_id,
    block_user,
    log_admin_action,
    unblock_user,
)
from keyboards.admin import get_unblock_keyboard, get_cancel_reply_keyboard
from middlewares.admin_check import AdminCheckMiddleware

router = Router()
router.callback_query.middleware(AdminCheckMiddleware())
router.message.middleware(AdminCheckMiddleware())
logger = logging.getLogger(__name__)


class ReplyState(StatesGroup):
    waiting_reply = State()


@router.callback_query(F.data.startswith("reply:"))
async def callback_reply(
    callback: CallbackQuery,
    session: AsyncSession,
    state: FSMContext,
    is_admin: bool,
):
    if not is_admin:
        await callback.answer("Нет прав", show_alert=True)
        return

    db_msg_id = int(callback.data.split(":")[1])
    msg = await get_message_by_admin_id(session, db_msg_id)

    if not msg:
        await callback.answer("Ошибка: запись о сообщении не найдена в БД", show_alert=True)
        return

    await state.set_state(ReplyState.waiting_reply)
    await state.update_data(target_user_id=msg.user_id, target_message_id=db_msg_id)

    await callback.answer("✍️ Отправьте ответное сообщение")
    await callback.message.answer(
        f"✉️ <b>Режим ответа пользователю <code>{msg.user_id}</code></b>\n\n"
        f"Отправьте текст или медиафайл. Он уйдёт пользователю от лица бота.",
        parse_mode="HTML",
        reply_markup=get_cancel_reply_keyboard(),
    )


@router.callback_query(F.data == "cancel_reply")
async def callback_cancel_reply(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer("Отменено")
    await callback.message.edit_text("❌ Режим ответа отменен.", parse_mode="HTML")


@router.callback_query(F.data.startswith("block:"))
async def callback_block(
    callback: CallbackQuery,
    session: AsyncSession,
    is_admin: bool,
):
    if not is_admin:
        await callback.answer("Нет прав", show_alert=True)
        return

    user_id = int(callback.data.split(":")[1])
    blocked = await block_user(session, user_id, callback.from_user.id, "Blocked by admin")
    if blocked:
        await callback.message.edit_reply_markup(reply_markup=get_unblock_keyboard(user_id))
        await callback.answer("🚫 Пользователь заблокирован", show_alert=True)
        await log_admin_action(session, callback.from_user.id, "block", target_user_id=user_id)
    else:
        await callback.answer("⚠️ Пользователь уже заблокирован", show_alert=True)
        # Update markup anyway to show unblock button
        await callback.message.edit_reply_markup(reply_markup=get_unblock_keyboard(user_id))


@router.callback_query(F.data.startswith("spam:"))
async def callback_spam(
    callback: CallbackQuery,
    session: AsyncSession,
    is_admin: bool,
):
    if not is_admin:
        await callback.answer("Нет прав", show_alert=True)
        return

    user_id = int(callback.data.split(":")[1])
    blocked = await block_user(session, user_id, callback.from_user.id, "Spam")
    if blocked:
        await callback.message.edit_reply_markup(reply_markup=get_unblock_keyboard(user_id))
        await callback.answer("🗑 Пользователь заблокирован (спам)", show_alert=True)
        await log_admin_action(session, callback.from_user.id, "spam", target_user_id=user_id)
    else:
        await callback.answer("⚠️ Пользователь уже заблокирован", show_alert=True)
        await callback.message.edit_reply_markup(reply_markup=get_unblock_keyboard(user_id))


@router.callback_query(F.data.startswith("unblock:"))
async def callback_unblock(
    callback: CallbackQuery,
    session: AsyncSession,
    is_admin: bool,
):
    if not is_admin:
        await callback.answer("Нет прав", show_alert=True)
        return

    user_id = int(callback.data.split(":")[1])
    success = await unblock_user(session, user_id)
    if success:
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.answer("✅ Пользователь разблокирован", show_alert=True)
        await log_admin_action(session, callback.from_user.id, "unblock", target_user_id=user_id)
    else:
        await callback.answer("Пользователь не заблокирован", show_alert=True)


@router.message(ReplyState.waiting_reply, F.chat.type == "private")
async def handle_admin_reply(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
    bot,
    is_admin: bool,
):
    if not is_admin:
        return

    data = await state.get_data()
    target_user_id = data.get("target_user_id")

    if not target_user_id:
        await state.clear()
        return

    try:
        if message.text:
            await bot.send_message(
                target_user_id,
                f"💬 <b>Ответ от администрации:</b>\n\n{message.text}",
                parse_mode="HTML"
            )
        elif message.photo:
            caption = f"💬 <b>Ответ от администрации:</b>\n\n{message.caption}" if message.caption else "💬 <b>Ответ от администрации</b>"
            await bot.send_photo(target_user_id, message.photo[-1].file_id, caption=caption, parse_mode="HTML")
        elif message.video:
            caption = f"💬 <b>Ответ от администрации:</b>\n\n{message.caption}" if message.caption else "💬 <b>Ответ от администрации</b>"
            await bot.send_video(target_user_id, message.video.file_id, caption=caption, parse_mode="HTML")
        elif message.document:
            caption = f"💬 <b>Ответ от администрации:</b>\n\n{message.caption}" if message.caption else "💬 <b>Ответ от администрации</b>"
            await bot.send_document(target_user_id, message.document.file_id, caption=caption, parse_mode="HTML")
        elif message.audio:
            caption = f"💬 <b>Ответ от администрации:</b>\n\n{message.caption}" if message.caption else "💬 <b>Ответ от администрации</b>"
            await bot.send_audio(target_user_id, message.audio.file_id, caption=caption, parse_mode="HTML")
        elif message.voice:
            caption = f"💬 <b>Ответ от администрации:</b>\n\n{message.caption}" if message.caption else "💬 <b>Ответ от администрации</b>"
            await bot.send_voice(target_user_id, message.voice.file_id, caption=caption, parse_mode="HTML")
        elif message.sticker:
            await bot.send_message(target_user_id, "💬 <b>Ответ от администрации:</b>", parse_mode="HTML")
            await bot.send_sticker(target_user_id, message.sticker.file_id)
        elif message.animation:
            caption = f"💬 <b>Ответ от администрации:</b>\n\n{message.caption}" if message.caption else "💬 <b>Ответ от администрации</b>"
            await bot.send_animation(target_user_id, message.animation.file_id, caption=caption, parse_mode="HTML")
        elif message.video_note:
            await bot.send_message(target_user_id, "💬 <b>Ответ от администрации:</b>", parse_mode="HTML")
            await bot.send_video_note(target_user_id, message.video_note.file_id)
        else:
            await message.answer("⚠️ Неподдерживаемый тип сообщения")
            return

        await message.answer(f"✅ <b>Ответ отправлен пользователю <code>{target_user_id}</code></b>", parse_mode="HTML")
        await log_admin_action(
            session, message.from_user.id, "reply", target_user_id=target_user_id
        )
    except Exception as e:
        logger.error(f"Failed to send reply to user {target_user_id}: {e}")
        await message.answer(f"❌ Ошибка отправки пользователю {target_user_id}: {e}")

    await state.clear()