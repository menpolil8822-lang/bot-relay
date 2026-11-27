from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import select, func, delete
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import User, Message, BlockedUser, AdminLog


async def get_or_create_user(
    session: AsyncSession,
    user_id: int,
    username: Optional[str] = None,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
) -> User:
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        user = User(
            id=user_id,
            username=username,
            first_name=first_name,
            last_name=last_name,
        )
        session.add(user)
        try:
            await session.flush()
        except IntegrityError:
            # Race condition: another request created the user
            await session.rollback()
            result = await session.execute(select(User).where(User.id == user_id))
            user = result.scalar_one()
    else:
        updated = False
        if username is not None and user.username != username:
            user.username = username
            updated = True
        if first_name is not None and user.first_name != first_name:
            user.first_name = first_name
            updated = True
        if last_name is not None and user.last_name != last_name:
            user.last_name = last_name
            updated = True
        if updated:
            await session.flush()
    return user


async def get_user(session: AsyncSession, user_id: int) -> Optional[User]:
    result = await session.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()


async def is_user_blocked(session: AsyncSession, user_id: int) -> bool:
    # First check the dedicated blocked_users table
    result_blocked = await session.execute(
        select(BlockedUser).where(BlockedUser.user_id == user_id)
    )
    if result_blocked.scalar_one_or_none() is not None:
        return True

    # Fallback to User.is_blocked flag
    result_user = await session.execute(
        select(User.is_blocked).where(User.id == user_id)
    )
    return result_user.scalar_one_or_none() or False


async def set_user_blocked(session: AsyncSession, user_id: int, blocked: bool) -> None:
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user:
        user.is_blocked = blocked
        await session.flush()


async def create_message(
    session: AsyncSession,
    user_id: int,
    admin_message_id: int,
    content_type: str,
    file_id: Optional[str] = None,
    text: Optional[str] = None,
) -> Message:
    message = Message(
        user_id=user_id,
        admin_message_id=admin_message_id,
        content_type=content_type,
        file_id=file_id,
        text=text,
    )
    session.add(message)
    await session.flush()
    return message


async def get_message_by_admin_id(
    session: AsyncSession, admin_message_id: int
) -> Optional[Message]:
    result = await session.execute(
        select(Message).where(Message.admin_message_id == admin_message_id)
    )
    return result.scalar_one_or_none()


async def block_user(
    session: AsyncSession,
    user_id: int,
    blocked_by: int,
    reason: Optional[str] = None,
) -> Optional[BlockedUser]:
    # Check if already blocked
    result = await session.execute(
        select(BlockedUser).where(BlockedUser.user_id == user_id)
    )
    if result.scalar_one_or_none():
        return None  # Already blocked

    # Ensure user exists in users table
    user_res = await session.execute(select(User).where(User.id == user_id))
    if user_res.scalar_one_or_none() is None:
        session.add(User(id=user_id, is_blocked=True))
    else:
        await set_user_blocked(session, user_id, True)

    blocked = BlockedUser(user_id=user_id, blocked_by=blocked_by, reason=reason)
    session.add(blocked)
    await session.flush()
    return blocked


async def unblock_user(session: AsyncSession, user_id: int) -> bool:
    result = await session.execute(
        select(BlockedUser).where(BlockedUser.user_id == user_id)
    )
    blocked = result.scalar_one_or_none()
    if blocked:
        await session.delete(blocked)
        await set_user_blocked(session, user_id, False)
        return True
    return False


async def is_blocked_user(session: AsyncSession, user_id: int) -> Optional[BlockedUser]:
    result = await session.execute(
        select(BlockedUser).where(BlockedUser.user_id == user_id)
    )
    return result.scalar_one_or_none()


async def log_admin_action(
    session: AsyncSession,
    admin_id: int,
    action: str,
    target_user_id: Optional[int] = None,
    details: Optional[str] = None,
) -> AdminLog:
    log = AdminLog(
        admin_id=admin_id,
        action=action,
        target_user_id=target_user_id,
        details=details,
    )
    session.add(log)
    await session.flush()
    return log


async def get_admin_logs(session: AsyncSession, limit: int = 20) -> list[AdminLog]:
    result = await session.execute(
        select(AdminLog)
        .order_by(AdminLog.created_at.desc())
        .limit(limit)
    )
    return list(result.scalars().all())


async def get_stats(session: AsyncSession) -> dict:
    total_users = await session.execute(select(func.count(User.id)))
    blocked_users = await session.execute(
        select(func.count(User.id)).where(User.is_blocked == True)
    )
    total_messages = await session.execute(select(func.count(Message.id)))
    messages_24h = await session.execute(
        select(func.count(Message.id)).where(
            Message.created_at >= datetime.utcnow() - timedelta(hours=24)
        )
    )
    return {
        "total_users": total_users.scalar_one(),
        "blocked_users": blocked_users.scalar_one(),
        "total_messages": total_messages.scalar_one(),
        "messages_24h": messages_24h.scalar_one(),
    }


async def get_all_unblocked_users(session: AsyncSession) -> list[int]:
    result = await session.execute(
        select(User.id).where(User.is_blocked == False)
    )
    return list(result.scalars().all())