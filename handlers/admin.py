import asyncio
import logging
from aiogram import Router, F
from aiogram.types import Message
from aiogram.filters import Command
from sqlalchemy.ext.asyncio import AsyncSession

from db.crud import (
    get_stats,
    get_all_unblocked_users,
    unblock_user,
    get_admin_logs,
    log_admin_action,
)
from middlewares.admin_check import AdminCheckMiddleware

router = Router()
router.message.middleware(AdminCheckMiddleware())
logger = logging.getLogger(__name__)


@router.message(Command("stats"))
async def cmd_stats(message: Message, session: AsyncSession, is_admin: bool):
    if not is_admin:
        return
    stats = await get_stats(session)
    await message.answer(
        f"📊 <b>Статистика бота</b>\n\n"
        f"👥 Пользователей всего: <b>{stats['total_users']}</b>\n"
        f"🚫 Заблокировано: <b>{stats['blocked_users']}</b>\n"
        f"📨 Сообщений за 24ч: <b>{stats['messages_24h']}</b>\n"
        f"📨 Сообщений за всё время: <b>{stats['total_messages']}</b>",
        parse_mode="HTML",
    )
    await log_admin_action(session, message.from_user.id, "stats")


@router.message(Command("broadcast"))
async def cmd_broadcast(message: Message, session: AsyncSession, is_admin: bool, bot, config):
    if not is_admin:
        return

    text = message.text.split(maxsplit=1)
    if len(text) < 2:
        await message.answer("Использование: <code>/broadcast <текст></code>", parse_mode="HTML")
        return

    broadcast_text = text[1]
    users = await get_all_unblocked_users(session)

    sent = 0
    failed = 0
    for user_id in users:
        try:
            await bot.send_message(user_id, broadcast_text, parse_mode="HTML")
            sent += 1
        except Exception as e:
            failed += 1
            logger.error(f"Broadcast failed for user {user_id}: {e}")
        await asyncio.sleep(config.BROADCAST_DELAY)

    await message.answer(
        f"📢 <b>Рассылка завершена</b>\n\n"
        f"✅ Успешно: <b>{sent}</b>\n"
        f"❌ Ошибок: <b>{failed}</b>",
        parse_mode="HTML",
    )
    await log_admin_action(
        session, message.from_user.id, "broadcast", details=f"sent={sent}, failed={failed}"
    )


@router.message(Command("unblock"))
async def cmd_unblock(message: Message, session: AsyncSession, is_admin: bool, bot):
    if not is_admin:
        return

    args = message.text.split()
    if len(args) < 2:
        await message.answer("Использование: <code>/unblock <user_id></code>", parse_mode="HTML")
        return

    try:
        user_id = int(args[1])
    except ValueError:
        await message.answer("Неверный user_id")
        return

    success = await unblock_user(session, user_id)
    if success:
        await message.answer(f"✅ Пользователь <code>{user_id}</code> разблокирован", parse_mode="HTML")
        await log_admin_action(session, message.from_user.id, "unblock", target_user_id=user_id)
    else:
        await message.answer(f"⚠️ Пользователь <code>{user_id}</code> не был заблокирован", parse_mode="HTML")


@router.message(Command("logs"))
async def cmd_logs(message: Message, session: AsyncSession, is_admin: bool):
    if not is_admin:
        return

    args = message.text.split()
    limit = 20
    if len(args) >= 2:
        try:
            limit = min(int(args[1]), 100)
        except ValueError:
            pass

    logs = await get_admin_logs(session, limit)
    if not logs:
        await message.answer("Логи пусты")
        return

    lines = ["📋 <b>Последние действия админов:</b>\n"]
    for log in logs:
        target = f" → <code>{log.target_user_id}</code>" if log.target_user_id else ""
        details = f" | {log.details}" if log.details else ""
        lines.append(
            f"<code>{log.created_at.strftime('%H:%M:%S')}</code> "
            f"{log.action}{target}{details}"
        )

    await message.answer("\n".join(lines), parse_mode="HTML")
    await log_admin_action(session, message.from_user.id, "logs", details=f"limit={limit}")


@router.message(Command("admin_add"))
async def cmd_admin_add(message: Message, session: AsyncSession, is_admin: bool):
    if not is_admin:
        return

    args = message.text.split()
    if len(args) < 2:
        await message.answer("Использование: <code>/admin_add <user_id></code>", parse_mode="HTML")
        return

    try:
        new_admin_id = int(args[1])
    except ValueError:
        await message.answer("Неверный user_id")
        return

    from config import settings
    if new_admin_id in settings.ADMIN_IDS:
        await message.answer("Пользователь уже является админом")
        return

    settings.ADMIN_IDS.append(new_admin_id)

    # Update .env file
    try:
        with open(".env", "r") as f:
            lines = f.readlines()
        with open(".env", "w") as f:
            for line in lines:
                if line.startswith("ADMIN_IDS="):
                    f.write(f"ADMIN_IDS={','.join(map(str, settings.ADMIN_IDS))}\n")
                else:
                    f.write(line)
    except Exception as e:
        logger.error(f"Failed to update .env: {e}")

    await message.answer(f"✅ Админ <code>{new_admin_id}</code> добавлен", parse_mode="HTML")
    await log_admin_action(
        session, message.from_user.id, "admin_add", target_user_id=new_admin_id
    )


@router.message(Command("admin_del"))
async def cmd_admin_del(message: Message, session: AsyncSession, is_admin: bool):
    if not is_admin:
        return

    args = message.text.split()
    if len(args) < 2:
        await message.answer("Использование: <code>/admin_del <user_id></code>", parse_mode="HTML")
        return

    try:
        del_admin_id = int(args[1])
    except ValueError:
        await message.answer("Неверный user_id")
        return

    from config import settings
    if del_admin_id not in settings.ADMIN_IDS:
        await message.answer("Пользователь не является админом")
        return

    if del_admin_id == message.from_user.id:
        await message.answer("Нельзя удалить самого себя")
        return

    settings.ADMIN_IDS.remove(del_admin_id)

    try:
        with open(".env", "r") as f:
            lines = f.readlines()
        with open(".env", "w") as f:
            for line in lines:
                if line.startswith("ADMIN_IDS="):
                    f.write(f"ADMIN_IDS={','.join(map(str, settings.ADMIN_IDS))}\n")
                else:
                    f.write(line)
    except Exception as e:
        logger.error(f"Failed to update .env: {e}")

    await message.answer(f"✅ Админ <code>{del_admin_id}</code> удалён", parse_mode="HTML")
    await log_admin_action(
        session, message.from_user.id, "admin_del", target_user_id=del_admin_id
    )


@router.message(Command("admin_list"))
async def cmd_admin_list(message: Message, session: AsyncSession, is_admin: bool):
    if not is_admin:
        return

    from config import settings
    admins = "\n".join(f"<code>{aid}</code>" for aid in settings.ADMIN_IDS)
    await message.answer(
        f"👮 <b>Список админов:</b>\n{admins}",
        parse_mode="HTML",
    )
    await log_admin_action(session, message.from_user.id, "admin_list")